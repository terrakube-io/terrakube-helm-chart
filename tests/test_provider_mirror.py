"""Render the settings the API passes to jobs and the persistent worker consumes."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "charts/terrakube"
FIXTURES = ROOT / ".github/ci-values"
MIRROR = "terrakube-executor-mirror"
CONFIG = "terrakube-executor-config"
VERSIONS = "api.version=2.35.0,registry.version=2.35.0,executor.version=2.35.0"
ENABLE = "executor.properties.providerMirror.enabled=true"
# Legacy ephemeral jobs lack the release labels required by bundled Valkey.
LEGACY_EPHEMERAL = (
    "api.ephemeralExecution.enabled=true,api.serviceAccountName=jobs,"
    "api.defaultRedis=false,api.properties.redisHostname=cache.example.test"
)


def render(*options, chart=CHART):
    return subprocess.run(
        [os.getenv("HELM", "helm"), "template", "test", str(chart), *options],
        capture_output=True, text=True, check=True,
    ).stdout


def objects(*options, chart=CHART):
    return {doc["metadata"]["name"]: doc for doc in yaml.safe_load_all(render(*options, chart=chart))
            if doc and doc["kind"] in ("ConfigMap", "Deployment")}


def pod(resources, name):
    return resources["terrakube-" + name]["spec"]["template"]


def env(resources, name):
    return {v["name"]: v.get("value") for v in pod(resources, name)["spec"]["containers"][0]["env"]}


def maps(resources):
    return [v["configMapRef"]["name"] for v in pod(resources, "executor")["spec"]["containers"][0]["envFrom"]
            if "configMapRef" in v]


class ProviderMirrorTest(unittest.TestCase):
    def test_upgrade_with_missing_disabled_and_enabled_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "chart"
            shutil.copytree(CHART, chart)
            # --reuse-values replaces new defaults with the old chart's defaults.
            values = chart / "values.yaml"
            old = yaml.safe_load(values.read_text())
            old["executor"]["properties"].pop("providerMirror")
            values.write_text(yaml.safe_dump(old))
            options = ["--is-upgrade", "--set", LEGACY_EPHEMERAL]
            missing = objects(*options, chart=chart)
            disabled = objects(*options, "--set", "executor.properties.providerMirror.enabled=false")
            for rendered in [missing, disabled]:
                self.assertNotIn(MIRROR, rendered)
                self.assertEqual(maps(rendered), [CONFIG])
                self.assertNotIn("ExecutorEphemeralConfigMap", env(rendered, "api"))
            enabled = objects(*options, "--set", VERSIONS, "--set", ENABLE, chart=chart)
            self.assertEqual(maps(enabled), [CONFIG, MIRROR])
            for config in ("terrakube-api-config", CONFIG):
                self.assertEqual(enabled[config]["data"]["TerrakubeRedisHostname"], "cache.example.test")
            self.assertEqual(env(enabled, "api")["ExecutorEphemeralConfigMap"], CONFIG + "," + MIRROR)
            self.assertEqual(enabled[MIRROR]["data"], {
                "TerrakubeProviderMirrorEnabled": "true", "TerrakubeProviderMirrorOnly": "false"
            })
            self.assertEqual(enabled[CONFIG]["data"]["TerrakubeRegistryDomain"], old["ingress"]["registry"]["domain"])

    def test_only_mode_with_ephemeral_zero_secret_workers(self):
        resources = objects("-f", FIXTURES / "provider-mirror.yaml", "-f", FIXTURES / "single-domain.yaml")
        self.assertNotIn("terrakube-executor", resources)
        self.assertNotIn("ExecutorEphemeralSecret", env(resources, "api"))
        self.assertEqual(env(resources, "api")["ExecutorEphemeralConfigMap"], CONFIG + "," + MIRROR)
        self.assertEqual(resources[CONFIG]["data"]["TerrakubePublicUrl"], "https://terrakube.example.com")
        self.assertNotIn("TerrakubeRegistryDomain", resources[CONFIG]["data"])
        self.assertEqual(resources[MIRROR]["data"], {
            "TerrakubeProviderMirrorEnabled": "true", "TerrakubeProviderMirrorOnly": "true"
        })

    def test_disabled_leaves_operator_settings_alone(self):
        resources = objects("--set", LEGACY_EPHEMERAL, "--set", "api.ephemeralExecution.configMapName=jobs",
                            "--set", "executor.configMaps={platform,external-mirror}",
                            "--set", "executor.properties.providerMirror.enabled=false")
        self.assertNotIn(MIRROR, resources)
        self.assertEqual(maps(resources), ["platform", "external-mirror"])
        self.assertEqual(env(resources, "api")["ExecutorEphemeralConfigMap"], "jobs")

    def test_legacy_ephemeral_only_uses_existing_secret(self):
        resources = objects("--set", VERSIONS, "--set", ENABLE, "--set", LEGACY_EPHEMERAL,
                            "--set", "executor.enabled=false,api.ephemeralExecution.secretName={platform-secret}")
        self.assertNotIn("terrakube-executor", resources)
        self.assertIn(CONFIG, resources)
        self.assertIn(MIRROR, resources)
        api_env = env(resources, "api")
        self.assertEqual(api_env["ExecutorEphemeralSecret"], "platform-secret")
        self.assertEqual(api_env["ExecutorEphemeralConfigMap"], CONFIG + "," + MIRROR)

    def test_custom_maps_and_registry_path_are_preserved(self):
        options = ["-f", FIXTURES / "zero-secret.yaml", "-f", FIXTURES / "single-domain.yaml",
                   "--set", ENABLE, "--set", "executor.configMaps={platform,common}",
                   "--set", "ingress.singleDomain.port=8443,dex.config.issuer=https://terrakube.example.com:8443/dex"]
        url = "https://terrakube.example.com:8443/custom"
        before = objects(*options, "--set", "api.ephemeralExecution.configMapName=jobs")
        after = objects(*options, "--set", "api.ephemeralExecution.configMapName={jobs,other}",
                        "--set-string", "executor.properties.providerMirror.registryUrl=" + url)
        self.assertEqual(env(before, "api")["ExecutorEphemeralConfigMap"], "jobs," + MIRROR)
        self.assertEqual(env(after, "api")["ExecutorEphemeralConfigMap"], "jobs,other," + MIRROR)
        self.assertEqual(maps(after), ["platform", "common", MIRROR])
        self.assertEqual(after[MIRROR]["data"]["TerrakubeProviderMirrorRegistryUrl"], url)
        key = "checksum/provider-mirror"
        self.assertNotEqual(pod(before, "executor")["metadata"]["annotations"][key],
                            pod(after, "executor")["metadata"]["annotations"][key])

    def test_ephemeral_only_uses_the_same_normalized_names_for_creation_and_injection(self):
        options = ["--set", VERSIONS, "--set", ENABLE, "--set", LEGACY_EPHEMERAL,
                   "--set", "executor.enabled=false,api.ephemeralExecution.secretName={platform-secret}"]
        for names, expected in (("", CONFIG), ([], CONFIG), ([""], CONFIG), (["  ", ""], CONFIG),
                                (" , ", CONFIG), ([" jobs ", "", "shared"], "jobs,shared"),
                                (" jobs, , shared ", "jobs,shared")):
            with self.subTest(names=names):
                resources = objects(*options, "--set-json",
                                    "api.ephemeralExecution.configMapName=" + json.dumps(names))
                self.assertEqual(CONFIG in resources, expected == CONFIG)
                self.assertIn(MIRROR, resources)
                self.assertEqual(env(resources, "api")["ExecutorEphemeralConfigMap"], expected + "," + MIRROR)

    def test_base_path_accepts_only_literal_segments(self):
        options = ["--set", VERSIONS, "--set", ENABLE, "--set", "ingress.registry.domain=reg.example.com"]
        setting = "executor.properties.providerMirror.registryUrl=https://reg.example.com"
        path = "/team-A_1/~providers/v1.2/"
        rendered = objects(*options, "--set-string", setting + path)
        self.assertEqual(rendered[MIRROR]["data"]["TerrakubeProviderMirrorRegistryUrl"],
                         "https://reg.example.com" + path)
        for path in ("/team%20a", "/team//a", "/./team", "/team/..", "/team/a#fragment", "/équipe"):
            with self.subTest(path=path), self.assertRaises(subprocess.CalledProcessError) as failed:
                render(*options, "--set-string", setting + path)
            self.assertIn("providerMirror.registryUrl", failed.exception.stderr)
            self.assertIn("percent encoding", failed.exception.stderr)

    def test_mirror_rejects_registry_and_executor_images_before_the_installation_fix(self):
        versions = [f"2.35.0-beta.{beta}" for beta in range(1, 8)]
        versions.extend(["2.35.0-beta.7-alpaquita", "2.35.0-beta.7-arm"])
        for component in ("registry", "executor"):
            for version in versions:
                with self.subTest(component=component, version=version):
                    with self.assertRaises(subprocess.CalledProcessError) as failed:
                        render("--set", VERSIONS, "--set", ENABLE, "--set-string", f"{component}.version={version}")
                    self.assertIn(f"providerMirror requires {component}.version", failed.exception.stderr)

        # The persistent executor is off, but these jobs use the same image setting.
        for version in ("v2.35.0-beta.7", "2.35.0-beta.7-alpaquita"):
            with self.subTest(ephemeral=version):
                with self.assertRaises(subprocess.CalledProcessError) as failed:
                    render("-f", FIXTURES / "provider-mirror.yaml", "--set-string", f"executor.version={version}")
                self.assertIn("providerMirror requires executor.version", failed.exception.stderr)

    def test_mirror_image_check_does_not_restrict_other_installations(self):
        for version in ("2.35.0", "2.35.0-alpaquita", "2.35.0-beta.10",
                        "2.35.0-beta.10-alpaquita", "custom-54919f9"):
            with self.subTest(version=version):
                self.assertIn(MIRROR, objects("--set", VERSIONS, "--set", ENABLE, "--set-string",
                                              f"registry.version={version},executor.version={version}"))

        beta = "registry.version=2.35.0-beta.7,executor.version=2.35.0-beta.7"
        for mode in ("true", "false"):
            with self.subTest(zero_secret=mode):
                resources = objects("--set", VERSIONS, "--set-string", beta,
                                    "--set", f"executor.zeroSecret.enabled={mode}")
                self.assertNotIn(MIRROR, resources)

    def test_reject_incompatible_images_and_urls_without_credentials(self):
        for component in ("api", "registry", "executor"):
            with self.subTest(component=component), self.assertRaises(subprocess.CalledProcessError) as failed:
                render("--set", VERSIONS, "--set", ENABLE, "--set-string", component + ".version=2.34.4")
            self.assertIn("providerMirror requires " + component + ".version", failed.exception.stderr)
        for url in ("http://reg.example.com", "https://reg.example.com:8443",
                    "https://reg.example.com.other", "https://user@reg.example.com", "https://reg.example.com/query?x"):
            with self.subTest(url=url), self.assertRaises(subprocess.CalledProcessError) as failed:
                render("--set", VERSIONS, "--set", ENABLE, "--set", "ingress.registry.domain=reg.example.com",
                       "--set-string", "executor.properties.providerMirror.registryUrl=" + url)
            self.assertIn("providerMirror.registryUrl", failed.exception.stderr)
