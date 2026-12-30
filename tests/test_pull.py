"""Render from the chart repository root with python3 -m unittest discover tests."""
import subprocess
import unittest
import yaml


class PullChart(unittest.TestCase):
    def render(self, *args):
        return subprocess.run(["helm", "template", "remote", "charts/terrakube",
                               "-f", "examples/pull-executor.yaml", *args],
                              capture_output=True, text=True, check=False)

    def test_mount_boundaries(self):
        result = self.render()
        self.assertEqual(0, result.returncode, result.stderr)
        docs = [d for d in yaml.safe_load_all(result.stdout) if d]
        self.assertFalse({"Service", "Ingress", "HTTPRoute", "Secret"} & {d["kind"] for d in docs})
        deployments = [d for d in docs if d["kind"] == "Deployment"]
        self.assertEqual(len(deployments), 1)
        spec = deployments[0]["spec"]["template"]["spec"]
        self.assertFalse(spec["automountServiceAccountToken"])
        mounts = {c["name"]: {m["name"] for m in c["volumeMounts"]}
                  for c in spec["containers"] + spec["initContainers"]}
        self.assertEqual({"pull-id", "pull-enroll"}, mounts["pull-register"])
        self.assertEqual({"pull-id", "pull-work"}, mounts["pull-supervisor"])
        self.assertEqual({"pull-work"}, mounts["terrakube-executor"])

    def test_invalid_combinations(self):
        for override in ["executor.zeroSecret.enabled=false", "executor.apiServiceUrl=http://api",
                         "executor.pull.registration.existingSecret=", "ingress.executor.enabled=true",
                         "api.enabled=true", "api.defaultRedis=true", "executor.version=2.34.0"]:
            with self.subTest(override=override):
                self.assertNotEqual(0, self.render("--set", override).returncode)
