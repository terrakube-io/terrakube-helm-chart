"""Exercise the generated Secret with live-lookup fixtures and no cluster."""
import base64
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_valkey_security import CHART


GENERATED = "Secret/test-valkey-credentials"
LEGACY = "Secret/test-valkey-auth"
CONFIG = "ConfigMap/terrakube-api-config"
APP_KEY = "TerrakubeRedisPassword"
REPLICA_KEY = "TerrakubeValkeyReplicationPassword"


def owned(data, release="test", replicated=False):
    annotations = {"meta.helm.sh/release-name": release,
                   "meta.helm.sh/release-namespace": "terrakube"}
    if replicated:
        annotations["terrakube.io/valkey-replication"] = "true"
    return {"metadata": {"annotations": annotations,
                         "labels": {"app.kubernetes.io/instance": release}},
            "data": data}


class ValkeyUpgradeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Only the temporary copy substitutes lookup. The shipped chart has
        # no fixture values or switches for bypassing ownership checks.
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.chart = Path(tmp.name) / "fixture"
        templates = cls.chart / "templates"
        templates.mkdir(parents=True)
        (cls.chart / "Chart.yaml").write_text("apiVersion: v2\nname: fixture\nversion: 1.0.0\n")
        (cls.chart / "values.yaml").write_bytes((CHART / "values.yaml").read_bytes())
        (templates / "_helper.tpl").write_bytes((CHART / "templates/_helper.tpl").read_bytes())
        source = (CHART / "templates/secret-valkey.yaml").read_text()
        source = re.sub(r'lookup "[\w/]+" "(\w+)" \.Release\.Namespace (\$\w+|"[^"]+")',
                        r'(get .Values.fixtures (printf "\1/%s" \2))', source)
        (templates / "secret-valkey.yaml").write_text(source)

    def upgrade(self, fixtures, initialize=False, replica=False, rejected=False):
        overrides = {"fixtures": fixtures, "valkey": {
            "auth": {"initializeOnUpgrade": initialize}, "replica": {"enabled": replica}}}
        result = subprocess.run([os.getenv("HELM", "helm"), "template", "test", str(self.chart),
                                 "--namespace", "terrakube", "--is-upgrade", "--values", "-"],
                                input=yaml.safe_dump(overrides), capture_output=True, text=True)
        if rejected:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Valkey", result.stderr)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        return yaml.safe_load(result.stdout)["stringData"]

    def test_first_enablement_requires_live_external_redis_and_explicit_opt_in(self):
        config = owned({"TerrakubeRedisHostname": "external.internal"})
        self.upgrade({CONFIG: config}, rejected=True)
        for name in (CONFIG, "ConfigMap/terrakube-executor-config"):
            password = self.upgrade({name: config}, initialize=True)
            self.assertEqual(list(password), [APP_KEY])
            self.assertEqual(len(password[APP_KEY]), 64)
        for resources in [
            {}, {CONFIG: owned({})},
            {CONFIG: owned({"TerrakubeRedisHostname": "test-valkey"})},
            {CONFIG: owned(config["data"], release="other")},
            {CONFIG: config, LEGACY: owned({})},
            {CONFIG: config, GENERATED: owned({})},
            {CONFIG: owned({"TerrakubeRedisHostname": "old-name"}),
             "Service/old-name": owned({})},
            {CONFIG: config, "Service/test-valkey": owned({})},
            {CONFIG: config, "Deployment/test-valkey": owned({})},
            {CONFIG: config, "StatefulSet/test-valkey": owned({})},
        ]:
            with self.subTest(resources=list(resources)):
                self.upgrade(resources, initialize=True, rejected=True)

    def test_legacy_upgrade_still_requires_a_valid_owned_secret(self):
        legacy = {"default-password": base64.b64encode(b"old-credential").decode()}
        self.upgrade({LEGACY: owned(legacy, release="other")}, initialize=True, rejected=True)
        self.assertEqual(len(self.upgrade({LEGACY: owned(legacy)})[APP_KEY]), 64)

    def test_replication_has_its_own_stable_credential(self):
        initial = {APP_KEY: base64.b64encode(b"existing-app-key").decode()}
        passwords = self.upgrade({GENERATED: owned(initial)}, replica=True)
        self.assertEqual(passwords[APP_KEY], "existing-app-key")
        self.assertEqual(len(passwords[REPLICA_KEY]), 64)
        self.assertNotEqual(passwords[APP_KEY], passwords[REPLICA_KEY])
        existing = {key: base64.b64encode(value.encode()).decode()
                    for key, value in passwords.items()}
        live = {GENERATED: owned(existing, replicated=True)}
        self.assertEqual(self.upgrade(live, initialize=True, replica=True), passwords)
        self.assertEqual(self.upgrade(live), {APP_KEY: "existing-app-key"})
        self.upgrade({GENERATED: owned(initial, replicated=True)}, replica=True, rejected=True)


if __name__ == "__main__":
    unittest.main()
