"""Render the chart with Helm and check the approval permission toggle."""
import os
import subprocess
import unittest
from pathlib import Path

import yaml


def render(flag=None):
    chart = Path(__file__).resolve().parents[1] / "charts/terrakube"
    command = [os.getenv("HELM", "helm"), "template", "test", str(chart)]
    if flag is not None:
        command += ["--set", "api.properties.approvalRequirePermissionWithoutTeam=" + flag]
    output = subprocess.check_output(command)
    return {(doc["kind"], doc["metadata"]["name"]): doc.get("data") or {}
            for doc in yaml.safe_load_all(output) if doc}


API_CONFIG = ("ConfigMap", "terrakube-api-config")
SETTING = "ApprovalRequirePermissionWithoutTeam"


class ApprovalPermissionTest(unittest.TestCase):
    def configmap(self, flag=None):
        docs = render(flag)
        self.assertIn(API_CONFIG, docs)
        return docs[API_CONFIG]

    def test_setting_is_absent_by_default_and_when_false(self):
        for flag in [None, "false"]:
            with self.subTest(flag=flag):
                self.assertNotIn(SETTING, self.configmap(flag))

    def test_setting_is_true_when_enabled(self):
        self.assertEqual(self.configmap("true")[SETTING], "true")

    def test_setting_is_the_only_configmap_difference(self):
        default = self.configmap()
        enabled = self.configmap("true")
        self.assertEqual({k: v for k, v in enabled.items() if k != SETTING}, default)


if __name__ == "__main__":
    unittest.main()
