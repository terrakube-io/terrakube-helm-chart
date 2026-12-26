import copy
import os
import subprocess
import unittest
from pathlib import Path

import yaml


def render(version, mode="auto"):
    chart = Path(__file__).resolve().parents[1] / "charts/terrakube"
    output = subprocess.check_output([
        os.getenv("HELM", "helm"), "template", "test", str(chart),
        "--set-string", "api.version=" + version, "--set", "api.oauthMigration.mode=" + mode,
    ])
    return {doc["kind"]: doc for doc in yaml.safe_load_all(output)
            if doc and (doc["metadata"]["name"].startswith("terrakube-vcs-") or
                        (doc["kind"] == "Deployment" and doc["metadata"]["name"] == "terrakube-api"))}


class RolloutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = render("2.35.0")

    def setUp(self):
        container = self.resources["Job"]["spec"]["template"]["spec"]["containers"][0]
        env = {entry["name"]: entry["value"] for entry in container["env"]}
        self.image, self.revision = env["IMAGE"], env["REVISION"]
        scope = {"__name__": "test"}
        exec(container["args"][0], scope)
        self.verify = scope["verify"]
        self.deployment = copy.deepcopy(self.resources["Deployment"])
        self.deployment["metadata"].update(generation=3, uid="deployment")
        self.deployment["status"] = dict(observedGeneration=3, replicas=1, readyReplicas=1,
                                         updatedReplicas=1, availableReplicas=1)
        self.latest = copy.deepcopy(self.deployment)
        pod = copy.deepcopy(self.deployment["spec"]["template"])
        pod["metadata"]["uid"] = "pod"
        pod["status"] = {"conditions": [{"type": "Ready", "status": "True"}]}
        self.pods = [pod]
        self.patches = []
        self.reads = 0

    def request(self, path, patch=None):
        if patch:
            self.patches.append((path, patch))
        elif "/pods?" in path:
            return {"metadata": {}, "items": self.pods}
        else:
            self.reads += 1
            return self.deployment if self.reads == 1 else self.latest

    def check(self, expected=False):
        self.reads = 0
        self.assertEqual(self.verify(self.request, "ns", self.revision, self.image), expected)
        self.assertEqual(len(self.patches), int(expected))

    def test_mode(self):
        self.assertNotIn("Job", render("2.34.3"))
        self.assertNotIn("Job", render("2.35.0", "disabled"))
        self.assertIn("Job", render("custom", "enabled"))

    def test_approved(self):
        self.check(True)
        name = self.resources["ConfigMap"]["metadata"]["name"]
        self.assertEqual(self.patches, [("/api/v1/namespaces/ns/configmaps/" + name,
                                         {"data": {"approved": self.revision + "\npod"}})])
        self.assertEqual(self.resources["Role"]["rules"][-1]["resourceNames"], [name])

    def test_terminating_or_extra_pod(self):
        self.pods.append(copy.deepcopy(self.pods[0]))
        self.pods[-1]["metadata"]["deletionTimestamp"] = "now"
        self.check()
        self.pods.pop(0)
        self.check()

    def test_changed_during_check(self):
        self.latest["metadata"]["generation"] += 1
        self.latest["status"]["observedGeneration"] += 1
        self.check()

    def test_old_or_unready(self):
        self.deployment["status"]["availableReplicas"] = 0
        self.check()
        self.deployment["status"]["availableReplicas"] = 1
        self.pods[0]["status"]["conditions"][0]["status"] = "False"
        self.check()
        self.pods[0]["status"]["conditions"][0]["status"] = "True"
        self.pods[0]["spec"]["containers"][0]["image"] = "api:2.34.3"
        self.check()


if __name__ == "__main__":
    unittest.main()
