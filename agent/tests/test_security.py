"""crypto (SPEC 14), url_policy (SPEC 6.6) and redact (SPEC 11.5, 14)."""

import io
import logging
import os
import tempfile
from pathlib import Path
from unittest import mock

from cryptography.fernet import Fernet
from django.test import SimpleTestCase, override_settings

from agent.security import crypto, redact, url_policy
from agent.security.url_policy import UrlPolicyError, check_connection_url


def _environ_without_key():
    environ = {k: v for k, v in os.environ.items() if k != crypto.KEY_ENV}
    return mock.patch.dict(os.environ, environ, clear=True)


class CryptoTests(SimpleTestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode()
        patcher = mock.patch.dict(os.environ, {crypto.KEY_ENV: self.key})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_round_trip(self):
        token = crypto.encrypt("sk-secret")
        self.assertNotIn("sk-secret", token)
        self.assertEqual(crypto.decrypt(token), "sk-secret")

    def test_empty_means_no_secret(self):
        self.assertEqual(crypto.encrypt(""), "")
        self.assertEqual(crypto.decrypt(""), "")

    def test_json_round_trip(self):
        token = crypto.encrypt_json({"TOKEN": "abc"})
        self.assertEqual(crypto.decrypt_json(token), {"TOKEN": "abc"})
        self.assertEqual(crypto.encrypt_json({}), "")
        self.assertEqual(crypto.decrypt_json(""), {})

    def test_a_value_that_fails_to_decrypt_is_a_distinct_error(self):
        token = crypto.encrypt("value")
        for bad in ("not-a-token", token[:-4] + "AAAA"):
            with self.subTest(bad=bad), self.assertRaises(crypto.DecryptionError) as caught:
                crypto.decrypt(bad)
            self.assertIn("re-enter", str(caught.exception))
        with mock.patch.dict(os.environ, {crypto.KEY_ENV: Fernet.generate_key().decode()}):
            with self.assertRaises(crypto.DecryptionError):
                crypto.decrypt(token)

    def test_malformed_key_is_a_configuration_error(self):
        with mock.patch.dict(os.environ, {crypto.KEY_ENV: "short"}):
            with self.assertRaises(crypto.EncryptionKeyError):
                crypto.encrypt("x")

    def test_setting_overrides_environment(self):
        other = Fernet.generate_key().decode()
        with override_settings(AGENT={"ENCRYPTION_KEY": other}):
            token = crypto.encrypt("x")
        self.assertEqual(Fernet(other.encode()).decrypt(token.encode()), b"x")

    def test_hint_shows_four_characters_at_most(self):
        self.assertEqual(crypto.secret_hint("sk-abcdef1234"), "1234")
        self.assertEqual(crypto.secret_hint("abc"), "")
        self.assertEqual(crypto.secret_hint(""), "")


class KeyGenerationTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env_file = self.tmp / ".env"

    def test_missing_key_is_generated_and_appended_to_the_env_file(self):
        self.env_file.write_text("SECRET_KEY=abc", encoding="utf-8")
        with _environ_without_key(), override_settings(AGENT={"ENV_FILE": str(self.env_file)}):
            token = crypto.encrypt("x")
            self.assertEqual(crypto.decrypt(token), "x")
            crypto.encrypt("y")
        lines = self.env_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "SECRET_KEY=abc")
        self.assertEqual(len(lines), 2)
        generated = lines[1].removeprefix(f"{crypto.KEY_ENV}=")
        self.assertEqual(Fernet(generated.encode()).decrypt(token.encode()), b"x")

    def test_a_generated_key_is_not_put_in_the_process_environment(self):
        # Child processes (stdio MCP servers) must never inherit the key.
        with _environ_without_key(), override_settings(AGENT={"ENV_FILE": str(self.env_file)}):
            crypto.encrypt("x")
            self.assertFalse(crypto.KEY_ENV in os.environ, "the key leaked into os.environ")
            self.assertEqual(crypto.decrypt(crypto.encrypt("y")), "y")

    def test_creates_the_env_file_when_missing(self):
        with _environ_without_key(), override_settings(AGENT={"ENV_FILE": str(self.env_file)}):
            crypto.encrypt("x")
        self.assertTrue(self.env_file.read_text().startswith(f"{crypto.KEY_ENV}="))

    def test_a_key_already_in_the_env_file_is_reused(self):
        key = Fernet.generate_key().decode()
        self.env_file.write_text(f"{crypto.KEY_ENV}={key}\n", encoding="utf-8")
        with _environ_without_key(), override_settings(AGENT={"ENV_FILE": str(self.env_file)}):
            token = crypto.encrypt("x")
        self.assertEqual(Fernet(key.encode()).decrypt(token.encode()), b"x")
        self.assertEqual(self.env_file.read_text().count(crypto.KEY_ENV), 1)

    def test_default_env_file_is_beside_the_database(self):
        with override_settings(BASE_DIR=self.tmp, AGENT={}):
            self.assertEqual(crypto.env_file_path(), self.tmp / ".env")


class UrlPolicyTests(SimpleTestCase):
    def resolver(self, mapping):
        def resolve(host):
            if host not in mapping:
                raise OSError("unknown host")
            return mapping[host]
        return resolve

    def test_https_is_accepted_for_any_host(self):
        for url in ("https://api.openai.com/v1", "https://openrouter.ai/api/v1",
                    "https://192.168.1.4:8443/v1"):
            with self.subTest(url=url):
                self.assertEqual(check_connection_url(url, resolver=self.resolver({})), url)

    def test_http_is_accepted_for_loopback_and_private_hosts(self):
        resolver = self.resolver({"ollama.lan": ["192.168.1.20"], "box": ["10.0.0.3", "::1"]})
        for url in ("http://localhost:11434/v1", "http://127.0.0.1:1234/v1",
                    "http://[::1]:8080/v1", "http://192.168.0.5/v1", "http://10.1.2.3/v1",
                    "http://172.16.0.1/v1", "http://ollama.lan:11434/v1", "http://box/v1",
                    "http://api.localhost/v1", " http://localhost/v1 "):
            with self.subTest(url=url):
                self.assertEqual(check_connection_url(url, resolver=resolver), url.strip())

    def test_http_is_refused_for_public_hosts(self):
        resolver = self.resolver({"example.com": ["93.184.216.34"],
                                  "mixed.lan": ["192.168.1.2", "8.8.8.8"]})
        for url in ("http://example.com/v1", "http://8.8.8.8/v1", "http://mixed.lan/v1"):
            with self.subTest(url=url), self.assertRaisesMessage(UrlPolicyError, "https"):
                check_connection_url(url, resolver=resolver)

    def test_unresolvable_http_host_is_refused(self):
        with self.assertRaisesMessage(UrlPolicyError, "resolve"):
            check_connection_url("http://nowhere.invalid/v1", resolver=self.resolver({}))

    def test_malformed_urls_are_validation_errors(self):
        for url in ("", "   ", "ftp://host/v1", "file:///etc/passwd", "localhost:11434",
                    "http://", "https://user:pass@api.example.com/v1",
                    "https://token@api.example.com/v1", "http://localhost:99999/v1",
                    "http://localhost:abc/v1", "https://exa mple.com/v1"):
            with self.subTest(url=url), self.assertRaises(UrlPolicyError):
                check_connection_url(url, resolver=self.resolver({}))

    def test_address_classification(self):
        self.assertTrue(url_policy.is_local_address("127.0.0.1"))
        self.assertTrue(url_policy.is_local_address("fd00::1"))
        self.assertFalse(url_policy.is_local_address("1.1.1.1"))
        self.assertTrue(url_policy.is_public_address("1.1.1.1"))
        for address in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "0.0.0.0", "::1",
                        "224.0.0.1", "fe80::1"):
            with self.subTest(address=address):
                self.assertFalse(url_policy.is_public_address(address))

    def test_embedded_ipv4_addresses_are_judged_by_the_inner_address(self):
        # IPv4-compatible (::a.b.c.d), IPv4-mapped (::ffff:a.b.c.d) and NAT64 (64:ff9b::/96).
        for address in ("::127.0.0.1", "::ffff:127.0.0.1", "64:ff9b::7f00:1",
                        "::10.0.0.1", "::ffff:169.254.169.254", "64:ff9b::a9fe:a9fe",
                        "64:ff9b::192.168.1.1"):
            with self.subTest(address=address):
                self.assertFalse(url_policy.is_public_address(address))
        for address in ("::127.0.0.1", "::ffff:127.0.0.1", "64:ff9b::7f00:1",
                        "::ffff:192.168.1.1"):
            with self.subTest(local=address):
                self.assertTrue(url_policy.is_local_address(address))
        for address in ("::8.8.8.8", "::ffff:8.8.8.8", "64:ff9b::808:808"):
            with self.subTest(public=address):
                self.assertTrue(url_policy.is_public_address(address))
                self.assertFalse(url_policy.is_local_address(address))
        self.assertTrue(url_policy.is_local_address("::1"))
        self.assertFalse(url_policy.is_public_address("::"))


class RedactTests(SimpleTestCase):
    SECRETS = (
        "sk-proj-AbCdEf1234567890XyZ",
        "sk-ant-api03-abcdefghijklmnop",
        "ghp_" + "a" * 36,
        "github_pat_" + "B" * 30,
        "xoxb-1234567890-abcdefghij",
        "AKIAABCDEFGHIJKLMNOP",
        "AIza" + "c" * 35,
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N",
        "-----BEGIN RSA PRIVATE KEY-----",
        "Authorization: Bearer abcdefghijklmnop1234",
        "password: hunter2hunter2",
        "api_key=abcd1234efgh",
        'client_secret: "s3cr3t-value"',
    )

    def test_secrets_are_detected_and_redacted(self):
        for text in self.SECRETS:
            with self.subTest(text=text):
                self.assertTrue(redact.contains_secret(text))
                self.assertIn(redact.MASK, redact.redact(text))

    def test_values_after_a_label_are_masked_but_the_label_stays(self):
        self.assertEqual(redact.redact("api_key=abcd1234efgh"), f"api_key={redact.MASK}")
        self.assertEqual(redact.redact("password: hunter2hunter2"), f"password: {redact.MASK}")

    def test_ordinary_text_is_left_alone(self):
        for text in ("Customer prefers invoices in PDF.", "Tax rate is 0.15",
                     "The password policy needs 8 characters.", "Use the token bucket."):
            with self.subTest(text=text):
                self.assertFalse(redact.contains_secret(text))
                self.assertEqual(redact.redact(text), text)

    def test_mapping_redaction(self):
        data = {"Authorization": "Bearer x", "api_key": "abc", "nested": {"password": "p"},
                "note": "key sk-proj-AbCdEf1234567890XyZ", "count": 3, "items": ["ok"]}
        self.assertEqual(redact.redact_mapping(data), {
            "Authorization": redact.MASK, "api_key": redact.MASK,
            "nested": {"password": redact.MASK}, "note": f"key {redact.MASK}", "count": 3,
            "items": ["ok"]})
        self.assertEqual(redact.mask_values({"A": "1", "B": "2"}),
                         {"A": redact.MASK, "B": redact.MASK})

    def test_agent_loggers_redact_messages_and_arguments(self):
        logger = redact.get_logger("tests")
        self.assertEqual(logger.name, "agent.tests")
        with self.assertLogs("agent.tests", level="WARNING") as logs:
            logger.warning("calling with %s", "Bearer abcdefghijklmnop1234")
            logger.warning("key sk-proj-AbCdEf1234567890XyZ")
        self.assertNotIn("abcdefghijklmnop1234", "\n".join(logs.output))
        self.assertNotIn("AbCdEf1234567890XyZ", "\n".join(logs.output))
        self.assertIs(redact.get_logger("tests"), logger)
        self.assertEqual(len([f for f in logger.filters if isinstance(f, redact.RedactFilter)]), 1)
        self.assertIsInstance(logging.getLogger("agent.tests"), logging.Logger)


class LogRedactionTests(SimpleTestCase):
    """Every record of the ``agent`` logger tree reaches handlers redacted (SPEC 14)."""

    TOKEN = "sk-proj-AbCdEf1234567890XyZ"

    def capture(self):
        """A handler on the root logger, as a deployment would configure it."""
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.Formatter("%(name)s %(message)s"))
        root = logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        return stream

    def test_non_string_arguments_are_redacted(self):
        stream = self.capture()
        logger = redact.get_logger("tests.args")
        logger.warning("headers %s", {"Authorization": "Bearer abcdefghijklmnop1234"})
        logger.warning("keys %r and %s", [self.TOKEN], ValueError(f"api_key={self.TOKEN}"))
        output = stream.getvalue()
        self.assertNotIn("abcdefghijklmnop1234", output)
        self.assertNotIn(self.TOKEN, output)
        self.assertEqual(output.count(redact.MASK), 3)

    def test_mapping_style_arguments_are_formatted_and_redacted(self):
        stream = self.capture()
        redact.get_logger("tests.mapping").warning("using %(key)s for %(user)s",
                                                   {"key": self.TOKEN, "user": "ann"})
        self.assertEqual(stream.getvalue().strip(),
                         f"agent.tests.mapping using {redact.MASK} for ann")

    def test_exception_text_and_traceback_are_redacted(self):
        stream = self.capture()
        logger = redact.get_logger("tests.exc")
        try:
            raise RuntimeError(f"upstream said password: {self.TOKEN}")
        except RuntimeError:
            logger.exception("call failed")
        output = stream.getvalue()
        self.assertIn("Traceback", output)
        self.assertIn("RuntimeError", output)
        self.assertNotIn(self.TOKEN, output)

    def test_stack_info_is_redacted(self):
        stream = self.capture()
        token = self.TOKEN  # a local in the frame; the source line shows the name only
        redact.get_logger("tests.stack").warning(f"note {token}", stack_info=True)
        self.assertNotIn(self.TOKEN, stream.getvalue())
        self.assertIn("Stack (most recent call last)", stream.getvalue())

    def test_child_loggers_not_made_by_get_logger_are_redacted(self):
        stream = self.capture()
        logging.getLogger("agent").warning("key %s", self.TOKEN)
        logging.getLogger("agent.runtime.loop").warning("key %s", self.TOKEN)
        logging.getLogger("agent.x.y.z").error("Bearer abcdefghijklmnop1234")
        output = stream.getvalue()
        self.assertNotIn(self.TOKEN, output)
        self.assertNotIn("abcdefghijklmnop1234", output)
        self.assertEqual(output.count(redact.MASK), 3)

    def test_other_loggers_are_left_alone(self):
        stream = self.capture()
        logging.getLogger("agentur").warning("key %s", self.TOKEN)
        logging.getLogger("backend").warning("key %s", self.TOKEN)
        self.assertEqual(stream.getvalue().count(self.TOKEN), 2)

    def test_install_is_idempotent(self):
        factory = logging.getLogRecordFactory()
        redact.install()
        redact.install()
        self.assertIs(logging.getLogRecordFactory(), factory)
