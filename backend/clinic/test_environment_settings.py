"""Regression tests for environment-driven Django security settings.

Each scenario runs in a fresh Python subprocess that imports the real
``config.settings`` module with a controlled environment, so settings
initialisation is exercised exactly as Django performs it.
"""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

BACKEND_DIR = Path(__file__).resolve().parent.parent
EXPECTED_CONFIG_ERROR_EXIT_CODE = 3

CHILD_SCRIPT = textwrap.dedent(
    """
    import json
    import re
    import sys

    ALLOWED_KEYS = [
        "DEBUG",
        "SESSION_COOKIE_SECURE",
        "CSRF_COOKIE_SECURE",
        "SESSION_COOKIE_HTTPONLY",
        "CSRF_COOKIE_HTTPONLY",
        "SESSION_COOKIE_SAMESITE",
        "CSRF_COOKIE_SAMESITE",
        "SESSION_COOKIE_PATH",
        "CSRF_COOKIE_PATH",
        "SESSION_COOKIE_AGE",
        "SESSION_SAVE_EVERY_REQUEST",
        "SESSION_EXPIRE_AT_BROWSER_CLOSE",
    ]

    try:
        from config import settings
    except Exception as exc:
        if type(exc).__name__ == "ImproperlyConfigured":
            message = str(exc)
            match = re.search(
                r"Environment variable ([A-Z][A-Z0-9_]*)", message
            ) or re.search(
                r"Missing required environment variable: ([A-Z][A-Z0-9_]*)",
                message,
            )
            print(
                json.dumps(
                    {
                        "error": type(exc).__name__,
                        "variable": match.group(1) if match else None,
                    }
                )
            )
            sys.exit(3)
        raise

    print(json.dumps({key: getattr(settings, key) for key in ALLOWED_KEYS}))
    """
)


def _pass_through_env():
    env = {}
    for name in ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "LANG", "LC_ALL"):
        value = os.environ.get(name)
        if value:
            env[name] = value
    return env


class EnvironmentSettingsTests(SimpleTestCase):
    @staticmethod
    def base_environment():
        env = _pass_through_env()
        env.update(
            {
                "DJANGO_SECRET_KEY": "test-only-secret-key",
                "POSTGRES_DB": "test_db",
                "POSTGRES_USER": "test_user",
                "POSTGRES_PASSWORD": "test-password",
                "POSTGRES_HOST": "localhost",
                "POSTGRES_PORT": "5432",
            }
        )
        return env

    def load_settings(self, debug_value=None):
        """Import config.settings in a subprocess.

        ``debug_value=None`` omits DJANGO_DEBUG entirely; any string,
        including empty values, is passed through verbatim.
        """
        env = self.base_environment()
        if debug_value is not None:
            env["DJANGO_DEBUG"] = debug_value

        result = subprocess.run(
            [sys.executable, "-c", CHILD_SCRIPT],
            env=env,
            cwd=str(BACKEND_DIR),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

        self.assertIn(
            result.returncode,
            (0, EXPECTED_CONFIG_ERROR_EXIT_CODE),
            msg=(
                "Unexpected subprocess failure:\n"
                f"exit={result.returncode}\n"
                f"stderr={result.stderr.strip()}"
            ),
        )
        self.assertTrue(
            result.stdout.strip(),
            msg=f"Subprocess produced no output:\n{result.stderr.strip()}",
        )
        return result.returncode, json.loads(result.stdout)

    def assert_secure_defaults(self, loaded, expected_debug):
        self.assertIs(loaded["DEBUG"], expected_debug)
        self.assertIs(
            loaded["SESSION_COOKIE_SECURE"], not expected_debug
        )
        self.assertIs(loaded["CSRF_COOKIE_SECURE"], not expected_debug)

    def assert_cookie_security_policy(self, loaded):
        self.assertIs(loaded["SESSION_COOKIE_HTTPONLY"], True)
        self.assertIs(loaded["CSRF_COOKIE_HTTPONLY"], True)
        self.assertEqual(loaded["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertEqual(loaded["CSRF_COOKIE_SAMESITE"], "Lax")
        self.assertEqual(loaded["SESSION_COOKIE_PATH"], "/")
        self.assertEqual(loaded["CSRF_COOKIE_PATH"], "/")
        self.assertEqual(loaded["SESSION_COOKIE_AGE"], 1800)
        self.assertIs(loaded["SESSION_SAVE_EVERY_REQUEST"], True)
        self.assertIs(loaded["SESSION_EXPIRE_AT_BROWSER_CLOSE"], True)

    def test_true_debug_values_enable_development_mode(self):
        for value in ("true", "1", "yes", "on", "TRUE", "Yes", "  true  "):
            with self.subTest(value=value):
                returncode, loaded = self.load_settings(value)
                self.assertEqual(returncode, 0)
                self.assert_secure_defaults(loaded, True)

    def test_false_debug_values_enable_production_mode(self):
        for value in ("false", "0", "no", "off", "FALSE", "No", "  false  "):
            with self.subTest(value=value):
                returncode, loaded = self.load_settings(value)
                self.assertEqual(returncode, 0)
                self.assert_secure_defaults(loaded, False)

    def test_missing_debug_defaults_to_secure_production_mode(self):
        returncode, loaded = self.load_settings()

        self.assertEqual(returncode, 0)
        self.assert_secure_defaults(loaded, False)

    def test_empty_debug_values_default_to_secure_production_mode(self):
        for value in ("", "   "):
            with self.subTest(value=repr(value)):
                returncode, loaded = self.load_settings(value)
                self.assertEqual(returncode, 0)
                self.assert_secure_defaults(loaded, False)

    def test_invalid_debug_values_are_rejected(self):
        for value in ("invalid", "2", "enabled", "disabled", "none"):
            with self.subTest(value=value):
                returncode, loaded = self.load_settings(value)

                self.assertEqual(
                    returncode, EXPECTED_CONFIG_ERROR_EXIT_CODE
                )
                self.assertEqual(loaded["error"], "ImproperlyConfigured")
                self.assertEqual(loaded["variable"], "DJANGO_DEBUG")

    def test_development_security_policy_with_debug_true(self):
        returncode, loaded = self.load_settings("true")

        self.assertEqual(returncode, 0)
        self.assert_cookie_security_policy(loaded)

    def test_production_security_policy_with_debug_false(self):
        returncode, loaded = self.load_settings("false")

        self.assertEqual(returncode, 0)
        self.assert_cookie_security_policy(loaded)
        self.assertIs(loaded["SESSION_COOKIE_SECURE"], True)
        self.assertIs(loaded["CSRF_COOKIE_SECURE"], True)

    def test_subprocess_loading_does_not_affect_parent_process(self):
        parent_debug_env = os.environ.get("DJANGO_DEBUG")
        parent_debug = settings.DEBUG
        parent_session_secure = settings.SESSION_COOKIE_SECURE
        parent_csrf_secure = settings.CSRF_COOKIE_SECURE

        self.load_settings("true")
        self.load_settings("false")
        self.load_settings()

        self.assertEqual(os.environ.get("DJANGO_DEBUG"), parent_debug_env)
        self.assertIs(settings.DEBUG, parent_debug)
        self.assertIs(
            settings.SESSION_COOKIE_SECURE, parent_session_secure
        )
        self.assertIs(settings.CSRF_COOKIE_SECURE, parent_csrf_secure)
