"""Render the chart with Helm and check the API migration boundary."""
import os
import subprocess
import unittest
from pathlib import Path

import yaml


def render(version, strategy="auto"):
    chart = Path(__file__).resolve().parents[1] / "charts/terrakube"
    output = subprocess.check_output([
        os.getenv("HELM", "helm"), "template", "test", str(chart),
        "--set-string", "api.version=" + version,
        "--set", "api.deploymentStrategy=" + strategy,
        "--set-string", "api.replicaCount=3",
    ])
    return {(doc["kind"], doc["metadata"]["name"]): doc["spec"] if "spec" in doc else None
            for doc in yaml.safe_load_all(output) if doc}


API = ("Deployment", "terrakube-api")


class RolloutTest(unittest.TestCase):
    def test_legacy_deployment_keeps_kubernetes_default(self):
        self.assertNotIn("strategy", render("2.34.3")[API])

    def test_default_drains_old_api_even_when_skipping_a_release(self):
        for version in ["2.35.0", "v2.35.0-rc.1", "2.36.0", "custom", "2.35.0-01", "2.34.3-01"]:
            with self.subTest(version=version):
                api = render(version)[API]
                self.assertEqual(api["strategy"], {"type": "Recreate", "rollingUpdate": None})
                self.assertEqual(api["replicas"], 3)

    def test_explicit_strategy_accepts_non_semver_image_tags(self):
        for strategy in ["RollingUpdate", "Recreate"]:
            with self.subTest(strategy=strategy):
                self.assertEqual(render("2.35.0-01", strategy)[API]["strategy"]["type"], strategy)

    def test_operator_can_select_strategy(self):
        self.assertEqual(render("2.34.0", "Recreate")[API]["strategy"]["type"], "Recreate")
        self.assertEqual(render("2.35.0", "RollingUpdate")[API]["strategy"],
                         {"type": "RollingUpdate"})

    def test_no_verifier_or_changes_to_other_deployment_strategies(self):
        before = render("2.34.3")
        after = render("2.35.0")
        self.assertEqual(before.keys(), after.keys())
        self.assertFalse(any(name.startswith("terrakube-vcs-") for _, name in after))
        for key, spec in after.items():
            if key[0] == "Deployment" and key != API:
                self.assertEqual(spec.get("strategy"), before[key].get("strategy"))
        pod = after[API]["template"]["spec"]
        self.assertEqual([c["name"] for c in pod["containers"]], ["terrakube-api"])
        self.assertNotIn("vcs-rollout", str(pod))
        self.assertNotIn("IO_TERRAKUBE_VCS_RECOVERY_", str(pod))


if __name__ == "__main__":
    unittest.main()
