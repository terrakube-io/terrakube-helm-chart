"""Check OAuth discovery routing for shared and dedicated API hosts."""
import os
from pathlib import Path
import subprocess
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = [
    "/.well-known/oauth-protected-resource/api/mcp",
    "/.well-known/oauth-authorization-server/api/mcp",
]


def routes(shared, gateway):
    fixture = "ingress-gatewayapi" if gateway else "ingress-generic"
    args = [os.getenv("HELM", "helm"), "template", "test", "charts/terrakube",
            "-f", f".github/ci-values/{fixture}.yaml",
            "--set", "api.mcp.enabled=true,api.mcp.existingSecret=mcp-key"]
    if shared:
        args.extend(["-f", ".github/ci-values/single-domain.yaml"])
    for doc in yaml.safe_load_all(subprocess.check_output(args, cwd=ROOT)):
        if not doc:
            continue
        spec = doc.get("spec", {})
        if gateway and doc["kind"] == "HTTPRoute":
            for host in spec["hostnames"]:
                for rule in spec["rules"]:
                    for match in rule["matches"]:
                        path = match["path"]
                        yield host, path["type"], path["value"], rule["backendRefs"][0]["name"]
        if not gateway and doc["kind"] == "Ingress":
            for rule in spec["rules"]:
                for path in rule["http"]["paths"]:
                    yield (rule["host"], path["pathType"], path["path"],
                           path["backend"]["service"]["name"])


class DiscoveryTest(unittest.TestCase):
    def test_discovery_reaches_api(self):
        for shared in (False, True):
            for gateway in (False, True):
                with self.subTest(shared=shared, gateway=gateway):
                    rendered = list(routes(shared, gateway))
                    host = "terrakube.example.com" if shared else "terrakube-api.example.com"
                    for url in DISCOVERY:
                        matches = [(len(path), kind, service)
                                   for domain, kind, path, service in rendered
                                   if domain == host and (path == url or
                                       (kind != "Exact" and url.startswith(path)))]
                        expected = "Exact" if shared else ("PathPrefix" if gateway else "Prefix")
                        self.assertEqual(max(matches)[1:], (expected, "terrakube-api-service"))
