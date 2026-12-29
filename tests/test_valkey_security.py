"""Render the chart and check the bundled Valkey security boundary."""
import os
import subprocess
import unittest
from pathlib import Path

import yaml


CHART = Path(__file__).resolve().parents[1] / "charts/terrakube"
ACL = ("~* &* +@read +@write +@connection +@transaction +@scripting "
       "+@pubsub -@admin -@dangerous")


def helm(*arguments, release="test", namespace="terrakube", check=True):
    return subprocess.run([
        os.getenv("HELM", "helm"), "template", release, str(CHART),
        "--namespace", namespace, *arguments,
    ], check=check, capture_output=True, text=True)


def render(*arguments, release="test", namespace="terrakube"):
    output = helm(*arguments, release=release, namespace=namespace).stdout
    return {(document["kind"], document["metadata"]["name"]): document
            for document in yaml.safe_load_all(output) if document}


def env_from_names(deployment):
    sources = deployment["spec"]["template"]["spec"]["containers"][0]["envFrom"]
    return [source["secretRef"]["name"] for source in sources if "secretRef" in source]


class ValkeySecurityTest(unittest.TestCase):
    def test_fresh_install_uses_owned_random_secret_and_fixed_acl(self):
        resources = render()
        secret = resources[("Secret", "test-valkey-credentials")]
        password = secret["stringData"]["TerrakubeRedisPassword"]
        self.assertEqual(len(password), 64)
        self.assertTrue(password.isalnum())
        self.assertNotEqual(password, "7p9iWVeRV4S944")
        self.assertEqual(secret["metadata"]["annotations"], {
            "helm.sh/resource-policy": "keep",
            "meta.helm.sh/release-name": "test",
            "meta.helm.sh/release-namespace": "terrakube",
        })

        init = resources[("ConfigMap", "test-valkey-init-scripts")]["data"]["init.sh"]
        self.assertIn(f'user default on #$PASSHASH {ACL}', init)
        self.assertNotIn("+@all", init)
        self.assertLess(init.index("+@pubsub"), init.index("-@admin -@dangerous"))

    def test_consumers_share_only_the_release_secret(self):
        resources = render()
        api = resources[("Deployment", "terrakube-api")]
        executor = resources[("Deployment", "terrakube-executor")]
        valkey = resources[("Deployment", "test-valkey")]
        self.assertIn("test-valkey-credentials", env_from_names(api))

        raw_secret = next(volume for volume in executor["spec"]["template"]["spec"]["volumes"]
                          if volume["name"] == "raw-secret")
        projected = [source["secret"]["name"]
                     for source in raw_secret["projected"]["sources"]]
        self.assertIn("test-valkey-credentials", projected)

        users_secret = next(volume for volume in valkey["spec"]["template"]["spec"]["volumes"]
                            if volume["name"] == "valkey-users-secret")
        self.assertEqual(users_secret["secret"]["secretName"], "test-valkey-credentials")

    def test_network_policy_selects_dependency_labels_and_port(self):
        resources = render(
            "--set", "valkey.nameOverride=cache",
            "--set", "valkey.service.port=6380",
        )
        policy = resources[("NetworkPolicy", "test-valkey-access")]["spec"]
        self.assertEqual(policy["podSelector"]["matchLabels"], {
            "app.kubernetes.io/name": "cache",
            "app.kubernetes.io/instance": "test",
        })
        allowed = [rule["from"][0]["podSelector"]["matchLabels"]
                   for rule in policy["ingress"]]
        self.assertEqual(len(allowed), 3)
        self.assertIn({
            "app.kubernetes.io/name": "terrakube",
            "app.kubernetes.io/instance": "test",
            "app.kubernetes.io/component": "terrakube-api",
        }, allowed)
        self.assertIn({
            "app.kubernetes.io/name": "terrakube",
            "app.kubernetes.io/instance": "test",
            "app.kubernetes.io/component": "terrakube-executor",
        }, allowed)
        self.assertIn({
            "app.kubernetes.io/name": "cache",
            "app.kubernetes.io/instance": "test",
        }, allowed)
        self.assertNotIn({}, allowed)
        self.assertTrue(all(rule["ports"] == [{"protocol": "TCP", "port": 6380}]
                            for rule in policy["ingress"]))

        valkey = resources[("Deployment", "test-cache")]
        container_port = valkey["spec"]["template"]["spec"]["containers"][0]["ports"][0]
        self.assertEqual(container_port, {
            "name": "tcp", "containerPort": 6380, "protocol": "TCP",
        })
        service = resources[("Service", "test-cache")]
        self.assertEqual(service["spec"]["ports"][0]["targetPort"], "tcp")

    def test_releases_have_distinct_secrets_and_policy_selectors(self):
        alpha = render(release="alpha")
        beta = render(release="beta")
        self.assertIn(("Secret", "alpha-valkey-credentials"), alpha)
        self.assertIn(("Secret", "beta-valkey-credentials"), beta)
        self.assertNotIn(("Secret", "beta-valkey-credentials"), alpha)

        alpha_policy = alpha[("NetworkPolicy", "alpha-valkey-access")]["spec"]
        beta_policy = beta[("NetworkPolicy", "beta-valkey-access")]["spec"]
        self.assertEqual(alpha_policy["podSelector"]["matchLabels"]
                         ["app.kubernetes.io/instance"], "alpha")
        self.assertEqual(beta_policy["podSelector"]["matchLabels"]
                         ["app.kubernetes.io/instance"], "beta")
        self.assertTrue(all(rule["from"][0]["podSelector"]["matchLabels"]
                            ["app.kubernetes.io/instance"] == "alpha"
                            for rule in alpha_policy["ingress"]))

    def test_operator_managed_secret_renders_offline_and_is_not_created(self):
        resources = render(
            "--is-upgrade",
            "--set", "valkey.auth.createSecret=false",
            "--set", "valkey.auth.usersExistingSecret=managed-valkey",
        )
        self.assertNotIn(("Secret", "managed-valkey"), resources)
        self.assertIn("managed-valkey", env_from_names(resources[("Deployment", "terrakube-api")]))

        valkey = resources[("Deployment", "test-valkey")]
        users_secret = next(volume for volume in valkey["spec"]["template"]["spec"]["volumes"]
                            if volume["name"] == "valkey-users-secret")
        self.assertEqual(users_secret["secret"]["secretName"], "managed-valkey")
        init = resources[("ConfigMap", "test-valkey-init-scripts")]["data"]["init.sh"]
        self.assertIn('get_user_password "default" "TerrakubeRedisPassword"', init)
        self.assertIn('if [ -z "$password" ]', init)
        self.assertIn('ERROR: Empty password for user $username', init)

    def test_offline_upgrade_cannot_replace_generated_password(self):
        result = helm("--is-upgrade", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Generated Valkey Secret test-valkey-credentials is unavailable",
                      result.stderr)

    def test_external_redis_omits_bundled_controls(self):
        resources = render("--set", "api.defaultRedis=false")
        self.assertNotIn(("Secret", "test-valkey-credentials"), resources)
        self.assertNotIn(("NetworkPolicy", "test-valkey-access"), resources)
        self.assertNotIn("test-valkey-credentials",
                         env_from_names(resources[("Deployment", "terrakube-api")]))

    def test_zero_secret_ephemeral_mode_does_not_open_valkey(self):
        resources = render(
            "--set", "api.ephemeralExecution.enabled=true",
            "--set", "executor.zeroSecret.enabled=true",
            "--set", "api.version=2.35.0",
            "--set", "executor.version=2.35.0",
            "--set", "registry.version=2.35.0",
        )
        policy = resources[("NetworkPolicy", "test-valkey-access")]["spec"]
        allowed = [rule["from"][0]["podSelector"]["matchLabels"]
                   for rule in policy["ingress"]]
        self.assertEqual(len(allowed), 2)
        self.assertNotIn({}, allowed)
        self.assertNotIn("test-valkey-credentials",
                         env_from_names(resources[("Deployment", "terrakube-executor")]))
        api_env = resources[("Deployment", "terrakube-api")]["spec"]["template"]["spec"] \
            ["containers"][0]["env"]
        self.assertNotIn("ExecutorEphemeralSecret", [item["name"] for item in api_env])

    def test_legacy_ephemeral_mode_fails_closed(self):
        result = helm("--set", "api.ephemeralExecution.enabled=true", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Legacy ephemeral execution cannot use bundled Valkey", result.stderr)

    def test_unsafe_acl_overrides_are_rejected(self):
        overrides = [
            ("valkey.auth.aclUsers.default.password=known-password", None),
            ("valkey.auth.aclUsers.default.permissions="
             "~* &* -@admin -@dangerous +@read +@write", None),
            ("valkey.auth.aclConfig=user backdoor on >known ~* &* +@all", None),
            ("valkey.auth.aclUsers.backdoor.permissions=~* &* +@all",
             "valkey.auth.aclUsers.backdoor.passwordKey=backdoor"),
        ]
        for first, second in overrides:
            arguments = ["--set-string", first]
            if second:
                arguments.extend(["--set-string", second])
            with self.subTest(override=first):
                self.assertNotEqual(helm(*arguments, check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
