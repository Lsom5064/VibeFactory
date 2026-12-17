"""Server-owned Android startup test configuration and execution evidence."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import xml.etree.ElementTree as ET
import uuid

STARTUP_TEST_CLASS = "kr.ac.kangwon.hai.generated.verification.VfStartupSmokeTest"
STARTUP_TEST_ROOT = Path("app/src/test/java/kr/ac/kangwon/hai/generated/verification")
STARTUP_TEST_FILES = ("VfStartupSmokeTest.java", "VfStartupTestRunner.java")
STARTUP_STAMP = Path("app/build/outputs/apk/release/vf-startup-verification.json")
STARTUP_GRADLE_BLOCK = '''// BEGIN VIBEFACTORY STARTUP VERIFICATION (server-owned)
android { testOptions { unitTests { isIncludeAndroidResources = true } } }
tasks.withType<org.gradle.api.tasks.testing.Test>().configureEach { forkEvery = 1 }
dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.16.1")
}
// END VIBEFACTORY STARTUP VERIFICATION
'''


def ensure_startup_validation(template: Path, project: Path) -> tuple[str, ...]:
    changed = []
    for name in STARTUP_TEST_FILES:
        relative = STARTUP_TEST_ROOT / name
        source, destination = template / relative, project / relative
        if not source.is_file():
            raise RuntimeError(f"BaseProject: startup verification contract missing: {relative}")
        if destination.is_file() and source.read_bytes() == destination.read_bytes():
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        changed.append(str(relative))
    gradle = project / "app/build.gradle.kts"
    text = gradle.read_text(encoding="utf-8")
    text = re.sub(r"// BEGIN VIBEFACTORY STARTUP VERIFICATION \(server-owned\).*?// END VIBEFACTORY STARTUP VERIFICATION\s*",
                  "", text, flags=re.S)
    updated = text.rstrip() + "\n\n" + STARTUP_GRADLE_BLOCK
    if gradle.read_text(encoding="utf-8") != updated:
        gradle.write_text(updated, encoding="utf-8")
        changed.append("app/build.gradle.kts")
    return tuple(changed)


def validate_startup_test_report(project: Path, *, not_before_ns: int = 0) -> dict:
    report = project / f"app/build/test-results/testReleaseUnitTest/TEST-{STARTUP_TEST_CLASS}.xml"
    if not report.is_file():
        raise RuntimeError("Startup verification did not produce its required test report; cannot publish APK")
    if report.stat().st_mtime_ns < not_before_ns:
        raise RuntimeError("Startup verification report is stale; cannot publish APK")
    root = ET.parse(report).getroot()
    cases = {case.get("name", "").split("[")[0]: case for case in root.findall("testcase")}
    required = {"launcherInitializesAndDisplays", "launcherRestoresAfterRecreation"}
    if (not required.issubset(cases)
            or int(root.get("tests", str(len(cases)))) < len(required)
            or any(int(root.get(field, "0")) for field in ("failures", "errors", "skipped"))
            or any(cases[name].find(tag) is not None for name in required for tag in ("failure", "error", "skipped"))):
        raise RuntimeError("Startup verification failed or was skipped; cannot publish APK")
    return {"framework": "Robolectric", "sdk": 34, "tests": sorted(required), "status": "passed"}


def startup_test_failure_detail(project: Path) -> str:
    report = project / f"app/build/test-results/testReleaseUnitTest/TEST-{STARTUP_TEST_CLASS}.xml"
    if not report.is_file():
        return ""
    try:
        root = ET.parse(report).getroot()
    except (OSError, ET.ParseError):
        return ""
    return "\n\n".join(
        f"{case.get('name', '')}: {failure.get('message', '')}\n{failure.text or ''}"
        for case in root.findall("testcase") for tag in ("failure", "error")
        for failure in case.findall(tag)
    )


def startup_source_fingerprint(project: Path) -> str:
    paths = [path for path in (project / "app/src").rglob("*") if path.is_file()]
    paths += [project / relative for relative in (
        "app/build.gradle.kts", "build.gradle.kts", "settings.gradle.kts", "gradle.properties",
        "gradle/libs.versions.toml",
    ) if (project / relative).is_file()]
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(project)).encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def write_startup_stamp(project: Path, apk: Path, *, expected_source_hash: str) -> dict:
    evidence = validate_startup_test_report(project)
    if startup_source_fingerprint(project) != expected_source_hash:
        raise RuntimeError("App source changed after startup verification; cannot publish APK")
    stamp = {**evidence, "source_sha256": expected_source_hash,
             "apk_sha256": hashlib.sha256(apk.read_bytes()).hexdigest()}
    path = project / STARTUP_STAMP
    temporary = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(stamp, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)
    return stamp


def has_valid_startup_stamp(project: Path, apk: Path) -> bool:
    try:
        stamp = json.loads((project / STARTUP_STAMP).read_text(encoding="utf-8"))
        return (stamp.get("status") == "passed" and stamp.get("sdk") == 34
                and stamp.get("source_sha256") == startup_source_fingerprint(project)
                and stamp.get("apk_sha256") == hashlib.sha256(apk.read_bytes()).hexdigest())
    except (OSError, ValueError, AttributeError):
        return False
