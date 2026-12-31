"""Check upgrades from manually configured MCP environment variables."""
import os
from pathlib import Path
import subprocess
import unittest

import yaml


CHART = Path(__file__).resolve().parents[1] / "charts/terrakube"
MCP_NAMES = ("McpEnabled", "McpSecret", "McpMetadataUrls")


def render(enabled, env, metadata_urls=""):
    return subprocess.run(
        [os.getenv("HELM", "helm"), "template", "test", str(CHART),
         "--show-only", "templates/deployment-api.yaml", "-f", "-"],
        input=yaml.safe_dump({"api": {
            "mcp": {"enabled": enabled, "existingSecret": "mcp-key",
                    "metadataUrls": metadata_urls},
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

    def test_enabled_renders_managed_values_and_keeps_unrelated_entries(self):
        other = {"name": "OTHER", "value": "keep"}
        urls = "https://one.example.com/client.json,https://two.example.com/client.json"
        env = api_env(render(True, [other], metadata_urls=urls))
        self.assertIn(other, env)
        self.assertCountEqual([e for e in env if e["name"] in MCP_NAMES], [
            {"name": "McpEnabled", "value": "true"},
            {"name": "McpSecret", "valueFrom": {
                "secretKeyRef": {"name": "mcp-key", "key": "McpSecret"}}},
            {"name": "McpMetadataUrls", "value": urls},
        ])
