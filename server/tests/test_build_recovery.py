import json
import os
import time
import xml.etree.ElementTree as ET
from dataclasses import replace
from unittest.mock import patch

from server.build_recovery import diagnose_build_failure
from server.server import build_task_timeline_events, derive_current_build_stage, load_settings
from server.tests.test_lint_recovery import RecoveryPipelineFixture, ERROR_A, ERROR_B


class BuildRecoveryPipelineTests(RecoveryPipelineFixture):
    def setUp(self):
        super().setUp()
        self.release_results = []

    def command(self, args, *, cwd, env, log_path, task_id, timeout_seconds=None):
        if args[1] == ":app:assembleRelease" and self.release_results:
            self.commands.append((args[1], timeout_seconds))
            code, timed_out, output = self.release_results.pop(0)
            with log_path.open("a") as log:
                log.write(output)
            return code, timed_out, .1
        return super().command(args, cwd=cwd, env=env, log_path=log_path,
                               task_id=task_id, timeout_seconds=timeout_seconds)

    def followups(self):
        return [event for event in build_task_timeline_events(self.db, self.task["task_id"])
                if event["event_type"] == "build_recovery_followup"]

    def write_diagnosis(self, outcome):
        directory = next((self.workspace / "logs/build_recovery").iterdir())
        (directory / "diagnosis.json").write_text(json.dumps({"outcome": outcome, "cause": "확인한 원인"}))

    def test_missing_runtime_permission_is_restored_before_build_and_announced(self):
        manifest = self.project / "app/src/main/AndroidManifest.xml"
        manifest.write_text(manifest.read_text().replace('<uses-permission android:name="android.permission.INTERNET" />',
            '<uses-permission android:name="android.permission.CAMERA" />'))
        result = self.build([(0, False, "ok")])
        self.assertEqual("success", result["status"])
        self.assertIn("android.permission.INTERNET", manifest.read_text())
        self.assertIn("android.permission.CAMERA", manifest.read_text())
        self.assertIn("app/src/main/AndroidManifest.xml", result["build_recovery"]["restored_files"])
        self.mock_repair.assert_not_called()
        self.assertEqual(2, len(self.followups()))
        self.assertTrue(all(event["kind"] == "assistant" for event in self.followups()))

    def test_missing_gradle_scaffolding_is_restored_without_losing_app_sources(self):
        wrapper = self.project / "gradlew"
        wrapper.unlink()  # Only this disposable fixture is changed.
        source = self.project / "app/src/main/kotlin/ParticipantFeature.kt"
        source.write_text("class ParticipantFeature")
        result = self.build([(0, False, "ok")])
        self.assertEqual("success", result["status"])
        self.assertTrue(wrapper.exists())
        self.assertEqual("class ParticipantFeature", source.read_text())

    def test_manifest_parse_error_goes_through_source_repair_then_all_checks(self):
        manifest = self.project / "app/src/main/AndroidManifest.xml"
        valid = manifest.read_text()
        manifest.write_text("<manifest><broken")
        self.repair_action = lambda: manifest.write_text(valid)
        result = self.build([(0, False, "ok")])
        self.assertEqual("success", result["status"])
        self.assertEqual("identity", result["build_recovery"]["attempts"][0]["stage"])
        self.assertEqual([":app:lintDebug", ":app:testReleaseUnitTest", ":app:assembleRelease"], [c[0] for c in self.commands])

    def test_post_generation_normalization_failure_reaches_recovery_boundary(self):
        manifest = self.project / "app/src/main/AndroidManifest.xml"
        valid = manifest.read_text()
        manifest.write_text("<manifest><broken")
        self.repair_action = lambda: manifest.write_text(valid)
        self.lint_results = [(0, False, "ok")]
        self.runner.complete_generation_stage_and_build(task_id=self.task["task_id"], workspace_path=self.workspace,
            result_path=self.result_path, exit_code=0, timed_out=False, started_at=time.monotonic())
        self.assertEqual("success", json.loads(self.result_path.read_text())["status"])

    def test_agent_reported_build_failure_is_checked_by_server_and_can_recover(self):
        self.result_path.write_text(json.dumps({"status": "failed", "error_stage": "build", "message": "worker could not run Gradle"}))
        self.lint_results = [(0, False, "ok")]
        self.runner.complete_generation_stage_and_build(task_id=self.task["task_id"], workspace_path=self.workspace,
            result_path=self.result_path, exit_code=0, timed_out=False, started_at=time.monotonic())
        self.assertEqual("success", json.loads(self.result_path.read_text())["status"])

    def test_ui_catalog_error_is_repaired_before_lint(self):
        with patch("server.server.ensure_project_ui_catalog", side_effect=[ValueError("invalid screen catalog XML"), {"catalog": {}}]):
            result = self.build([(0, False, "ok")])
        self.assertEqual("success", result["status"])
        self.assertEqual("ui_catalog", result["build_recovery"]["attempts"][0]["stage"])

    def test_release_source_error_restarts_validation_from_lint(self):
        self.release_results = [(1, False, ERROR_B)]
        result = self.build([(0, False, "lint ok"), (0, False, "lint ok")])
        self.assertEqual("success", result["status"])
        self.assertEqual([":app:lintDebug", ":app:testReleaseUnitTest", ":app:assembleRelease"] * 2, [c[0] for c in self.commands])
        self.assertEqual("build", result["build_recovery"]["attempts"][0]["stage"])

    def test_lint_and_release_share_one_repair_budget(self):
        self.release_results = [(1, False, ERROR_B)]
        result = self.build([(1, False, ERROR_A), (0, False, "lint ok"), (0, False, "lint ok")])
        self.assertEqual("success", result["status"])
        self.assertEqual(2, self.mock_repair.call_count)
        self.assertEqual(["lint", "build"], [r["stage"] for r in result["build_recovery"]["attempts"]])

    def test_artifact_identity_failure_forces_full_rebuild_and_revalidation(self):
        with patch("server.server.validate_built_apk_install_contract", side_effect=[RuntimeError("APK applicationId mismatch"), None]) as validator:
            result = self.build([(0, False, "ok"), (0, False, "ok")])
        self.assertEqual("success", result["status"])
        self.assertEqual(2, validator.call_count)
        self.assertEqual("retry", result["build_recovery"]["attempts"][0]["action"])
        self.mock_repair.assert_not_called()

    def test_signature_failure_remains_failed_without_disabling_verification(self):
        with patch("server.server.validate_built_apk_install_contract", side_effect=RuntimeError("APK signature verification failed")):
            result = self.build([(0, False, "ok")])
        self.assertEqual("failed", result["status"])
        self.assertEqual("signing", result["build_recovery"]["stop_reason"])
        self.assertIn("서명", self.followups()[-1]["body"])
        self.mock_repair.assert_not_called()

    def test_transient_download_failure_retries_without_source_mutation(self):
        result = self.build([(1, False, "Could not GET https://example.org/file: Connection reset"), (0, False, "ok")])
        self.assertEqual("success", result["status"])
        self.assertEqual("transient", result["build_recovery"]["diagnoses"][0]["category"])
        self.mock_repair.assert_not_called()

    def test_unknown_failure_uses_agent_diagnosis_then_rechecks(self):
        self.repair_action = lambda: self.write_diagnosis("repaired")
        result = self.build([(1, False, "unclassified new compiler failure"), (0, False, "ok")])
        self.assertEqual("success", result["status"])
        self.assertEqual("diagnose", result["build_recovery"]["attempts"][0]["action"])

    def test_agent_environment_diagnosis_is_not_retried_as_source_error(self):
        self.repair_action = lambda: self.write_diagnosis("needs_environment")
        result = self.build([(1, False, "unclassified external failure")])
        self.assertEqual("environment", result["build_recovery"]["stop_reason"])
        self.assertEqual(1, len(self.commands))
        self.assertIn("서버", self.followups()[-1]["body"])

    def test_recovery_progress_is_chat_visible_and_stable_after_polling(self):
        def verify_progress():
            events = build_task_timeline_events(self.db, self.task["task_id"])
            task = self.db.get_task(self.task["task_id"])
            self.assertEqual("Running", task["status"])
            self.assertIn("자동으로 수정", derive_current_build_stage(task, events)[0])
            self.assertTrue(any(e["kind"] == "assistant" and "(1/2)" in e["body"] for e in events))
        self.repair_action = verify_progress
        self.build([(1, False, ERROR_A), (0, False, "ok")])
        events = self.followups()
        self.assertEqual(4, len(events))
        self.assertEqual(events, self.followups())
        self.assertFalse(any("confirmation_action" in event for event in events))

    def test_release_recheck_uses_remaining_shared_time_budget(self):
        clock = [100.0]
        self.repair_action = lambda: clock.__setitem__(0, 250.0)
        with patch("server.server.time.monotonic", side_effect=lambda: clock[0]):
            self.build([(1, False, ERROR_A), (0, False, "ok")])
        self.assertEqual(450, self.commands[-1][1])

    def test_final_download_uses_artifact_already_checked_by_recovery_pipeline(self):
        self.build([(0, False, "ok")])
        apk = self.project / "app/build/outputs/apk/release/app-release.apk"
        selected = self.runner.ensure_download_apk(self.task["task_id"], self.workspace, self.project, apk)
        self.assertEqual(apk, selected)
        self.assertEqual(3, len(self.commands))

    def test_cancellation_prevents_recovered_followup(self):
        self.repair_action = lambda: self.db.update_task(self.task["task_id"], status="Cancelled")
        result = self.build([(1, False, ERROR_A)])
        self.assertEqual("cancelled", result["build_recovery"]["stop_reason"])
        self.assertFalse(any("모두 통과" in e["body"] for e in self.followups()))

    def test_new_settings_override_legacy_names_with_same_bounds(self):
        with patch.dict(os.environ, {"BUILD_RECOVERY_MAX_ATTEMPTS": "1", "LINT_RECOVERY_MAX_ATTEMPTS": "2",
                                    "BUILD_RECOVERY_TIMEOUT_SECONDS": "9999"}):
            settings = load_settings()
        self.assertEqual(1, settings.build_recovery_max_attempts)
        self.assertEqual(600, settings.build_recovery_timeout_seconds)

    def test_disabled_recovery_still_restores_deterministic_contracts(self):
        self.runner.settings = replace(self.settings, lint_recovery_max_attempts=0)
        manifest = self.project / "app/src/main/AndroidManifest.xml"
        manifest.write_text(manifest.read_text().replace('<uses-permission android:name="android.permission.INTERNET" />', ""))
        self.assertEqual("success", self.build([(0, False, "ok")])["status"])

    def test_permanent_environment_takes_precedence_over_source_diagnostics(self):
        for text in ("No space left on device", "SDK location not found", "Permission denied", "OutOfMemoryError"):
            self.assertEqual("stop", diagnose_build_failure("build", ERROR_A + text).action)

    def test_manifest_validation_accepts_namespace_alias_and_full_component_names(self):
        from server.project_builder import native_android_project_builder
        manifest = self.project / "app/src/main/AndroidManifest.xml"
        text = manifest.read_text().replace('xmlns:android=', 'xmlns:a=').replace('android:', 'a:')
        text = text.replace('".GeneratedApplication"', '"kr.ac.kangwon.hai.generated.GeneratedApplication"')
        text = text.replace('".MainActivity"', '"kr.ac.kangwon.hai.generated.MainActivity"')
        manifest.write_text(text)
        issues = native_android_project_builder.identity_issues(self.project, task_id=self.task["task_id"], application_id=self.task["package_name"])
        self.assertEqual([], issues)
