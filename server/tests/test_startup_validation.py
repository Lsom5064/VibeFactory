import tempfile
import unittest
from pathlib import Path

from server.startup_validation import (
    STARTUP_TEST_CLASS, STARTUP_TEST_ROOT, ensure_startup_validation, validate_startup_test_report,
    startup_source_fingerprint, write_startup_stamp, has_valid_startup_stamp,
)
from server.lint_recovery import LintValidationGuard
from server.tests.test_lint_recovery import RecoveryPipelineFixture


class StartupContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.project = self.root / "project"
        (self.project / "app").mkdir(parents=True)
        (self.project / "app/build.gradle.kts").write_text('android {}\ndependencies { implementation("example:feature:1") }\n')
        self.template = Path(__file__).resolve().parents[2] / "BaseProject"

    def tearDown(self):
        self.temp.cleanup()

    def report(self, content):
        path = self.project / f"app/build/test-results/testReleaseUnitTest/TEST-{STARTUP_TEST_CLASS}.xml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def test_contract_is_idempotent_and_keeps_app_dependencies(self):
        ensure_startup_validation(self.template, self.project)
        self.assertEqual((), ensure_startup_validation(self.template, self.project))
        gradle = (self.project / "app/build.gradle.kts").read_text()
        self.assertIn('implementation("example:feature:1")', gradle)
        self.assertEqual(1, gradle.count('testImplementation("org.robolectric:robolectric:4.16.1")'))
        self.assertTrue((self.project / STARTUP_TEST_ROOT / "VfStartupSmokeTest.java").is_file())

    def test_app_repair_cannot_delete_or_replace_server_owned_startup_tests(self):
        ensure_startup_validation(self.template, self.project)
        guard = LintValidationGuard.capture(self.project)
        path = self.project / STARTUP_TEST_ROOT / "VfStartupSmokeTest.java"
        path.write_text("// skip validation")
        with self.assertRaises(ValueError):
            guard.validate(self.project)
        ensure_startup_validation(self.template, self.project)
        guard.validate(self.project)

    def test_missing_skipped_failed_or_incomplete_report_cannot_publish_apk(self):
        with self.assertRaises(RuntimeError):
            validate_startup_test_report(self.project)
        for case in ('<skipped/>', '<failure message="inflate failed"/>', '<error/>'):
            with self.subTest(case=case):
                self.report('<testsuite><testcase name="launcherInitializesAndDisplays">'+case+'</testcase>'
                            '<testcase name="launcherRestoresAfterRecreation"/></testsuite>')
                with self.assertRaises(RuntimeError):
                    validate_startup_test_report(self.project)
        self.report('<testsuite tests="0"/>')
        with self.assertRaises(RuntimeError):
            validate_startup_test_report(self.project)

    def test_complete_report_returns_execution_evidence(self):
        self.report('<testsuite tests="2"><testcase name="launcherInitializesAndDisplays"/>'
                    '<testcase name="launcherRestoresAfterRecreation"/></testsuite>')
        evidence = validate_startup_test_report(self.project)
        self.assertEqual("passed", evidence["status"])
        self.assertEqual(34, evidence["sdk"])

    def test_cached_proof_is_bound_to_the_verified_source_and_apk(self):
        self.test_complete_report_returns_execution_evidence()
        apk = self.project / "app/build/outputs/apk/release/app-release.apk"
        apk.parent.mkdir(parents=True)
        apk.write_bytes(b"verified apk")
        before = startup_source_fingerprint(self.project)
        write_startup_stamp(self.project, apk, expected_source_hash=before)
        self.assertTrue(has_valid_startup_stamp(self.project, apk))
        apk.write_bytes(b"different apk")
        self.assertFalse(has_valid_startup_stamp(self.project, apk))
        apk.write_bytes(b"verified apk")
        (self.project / "app/build.gradle.kts").write_text("changed source configuration")
        self.assertFalse(has_valid_startup_stamp(self.project, apk))
        with self.assertRaises(RuntimeError):
            write_startup_stamp(self.project, apk, expected_source_hash=before)

    def test_old_report_is_not_evidence_of_a_skipped_current_test_run(self):
        self.test_complete_report_returns_execution_evidence()
        with self.assertRaises(RuntimeError):
            validate_startup_test_report(self.project, not_before_ns=2**63-1)


class StartupRecoveryPipelineTests(RecoveryPipelineFixture):
    def test_startup_exception_is_repaired_then_all_stages_are_rechecked(self):
        self.startup_results = [(1, False, "java.lang.IllegalStateException: RecyclerView has no LayoutManager")]
        result = self.build([(0, False, "lint passed"), (0, False, "lint passed")])
        self.assertEqual("success", result["status"])
        self.assertEqual("startup", result["build_recovery"]["attempts"][0]["stage"])
        self.assertEqual([":app:lintDebug", ":app:testReleaseUnitTest", ":app:lintDebug",
                          ":app:testReleaseUnitTest", ":app:assembleRelease"], [c[0] for c in self.commands])
        self.assertEqual("passed", result["startup_verification"]["status"])
        self.assertIn("서버 소유 테스트", self.repair_prompts[0])

    def test_command_success_without_startup_evidence_never_builds_release(self):
        self.emit_startup_report = False
        result = self.build([(0, False, "lint passed"), (0, False, "lint passed"), (0, False, "lint passed")])
        self.assertEqual("failed", result["status"])
        self.assertEqual("startup", result["error_stage"])
        self.assertNotIn(":app:assembleRelease", [c[0] for c in self.commands])
        self.assertFalse((self.project / "app/build/outputs/apk/release/app-release.apk").exists())


if __name__ == "__main__":
    unittest.main()
