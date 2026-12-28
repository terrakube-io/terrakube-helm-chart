"""Check upgrades from manually configured MCP environment variables."""
import os
from pathlib import Path
import subprocess
import unittest

import yaml


CHART = Path(__file__).resolve().parents[1] / "charts/terrakube"
MCP_NAMES = ("McpEnabled", "McpSecret", "McpMetadataUrls")


def render(enabled, env):
    return subprocess.run(
        [os.getenv("HELM", "helm"), "template", "test", str(CHART),
         "--show-only", "templates/deployment-api.yaml", "-f", "-"],
        input=yaml.safe_dump({"api": {
            "mcp": {"enabled": enabled, "existingSecret": "mcp-key"},
            "env": env,
        }}),
        text=True, capture_output=True,
    )


def api_env(result):
    result.check_returncode()
    return yaml.safe_load(result.stdout)["spec"]["template"]["spec"]["containers"][0]["env"]


class McpEnvTest(unittest.TestCase):
    def test_enabled_rejects_each_managed_name(self):
        for name in MCP_NAMES:
            with self.subTest(name=name):
                result = render(True, [{"name": "OTHER", "value": "keep"},
                                       {"name": name, "value": "legacy"}])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"Remove {name} from api.env", result.stderr)

    def test_disabled_preserves_manual_entries(self):
        manual = [{"name": name, "value": "legacy"} for name in MCP_NAMES]
        env = api_env(render(False, manual))
        self.assertEqual([e for e in env if e["name"] in MCP_NAMES], manual)

    def test_enabled_keeps_unrelated_entries(self):
        other = {"name": "OTHER", "value": "keep"}
        env = api_env(render(True, [other]))
        self.assertIn(other, env)
        for name in MCP_NAMES:
            self.assertEqual(sum(e["name"] == name for e in env), 1)
