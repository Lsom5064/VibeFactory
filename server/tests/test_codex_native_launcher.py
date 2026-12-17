import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dataclasses import replace
from server.server_settings import build_subprocess_environment, detect_codex_binary, load_settings

class CodexNativeLauncherTests(unittest.TestCase):
    def binary(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(0o755)
        return path

    def test_arm_mac_uses_current_platform_package_without_node(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            root = home / ".npm-global/lib/node_modules/@openai/codex"
            expected = self.binary(root / "node_modules/@openai/codex-darwin-arm64/vendor/aarch64-apple-darwin/bin/codex")
            with patch("server.server_settings.Path.home", return_value=home), patch("server.server_settings.shutil.which", return_value=None), patch("server.server_settings.platform.system", return_value="Darwin"), patch("server.server_settings.platform.machine", return_value="arm64"):
                self.assertEqual(expected.resolve(), Path(detect_codex_binary()).resolve())

    def test_intel_mac_does_not_select_arm_vendor_binary(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            root = home / ".npm-global/lib/node_modules/@openai/codex"
            self.binary(root / "vendor/aarch64-apple-darwin/codex/codex")
            expected = self.binary(root / "vendor/x86_64-apple-darwin/codex/codex")
            with patch("server.server_settings.Path.home", return_value=home), patch("server.server_settings.shutil.which", return_value=None), patch("server.server_settings.platform.system", return_value="Darwin"), patch("server.server_settings.platform.machine", return_value="x86_64"):
                self.assertEqual(expected.resolve(), Path(detect_codex_binary()).resolve())

    def test_linux_path_install_resolves_its_own_native_package(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "global/lib/node_modules/@openai/codex"
            launcher = self.binary(root / "bin/codex.js")
            expected = self.binary(root / "node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/bin/codex")
            with patch("server.server_settings.shutil.which", return_value=str(launcher)), patch("server.server_settings.platform.system", return_value="Linux"), patch("server.server_settings.platform.machine", return_value="x86_64"):
                self.assertEqual(expected.resolve(), Path(detect_codex_binary()).resolve())

    def test_no_native_package_preserves_existing_launcher_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            launcher = self.binary(home / ".npm-global/bin/codex")
            with patch("server.server_settings.Path.home", return_value=home), patch("server.server_settings.shutil.which", return_value=None):
                self.assertEqual(str(launcher), detect_codex_binary())

    def test_analysis_and_runtime_keys_are_not_passed_to_coding_process(self):
        source = {"PATH": "/usr/bin", "OPENAI_API_KEY": "analysis-test-secret", "APP_RUNTIME_OPENAI_API_KEY": "runtime-test-secret"}
        self.assertEqual({"PATH": "/usr/bin"}, build_subprocess_environment(source))

    def test_settings_repr_never_discloses_keys_or_signing_passwords(self):
        settings = replace(load_settings(), app_runtime_api_key="runtime-test-secret",
                           generated_app_key_password="key-test-secret", generated_app_keystore_password="store-test-secret",
                           admin_api_token="admin-test-secret")
        rendered = repr(settings)
        for secret in ("runtime-test-secret", "key-test-secret", "store-test-secret", "admin-test-secret"):
            self.assertNotIn(secret, rendered)

if __name__ == "__main__":
    unittest.main()
