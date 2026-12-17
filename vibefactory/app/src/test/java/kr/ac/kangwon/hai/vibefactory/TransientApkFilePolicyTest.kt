package kr.ac.kangwon.hai.vibefactory

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class TransientApkFilePolicyTest {
    @Test
    fun `open action launches an installed artifact without downloading it again`() {
        assertTrue(ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = true, installedArtifactMatches = true
        ))
        assertFalse(ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = false, installedArtifactMatches = true
        ))
        assertFalse(ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = true, installedArtifactMatches = false
        ))
    }

    @Test
    fun `branch sharing the parent package must download its own APK`() {
        val parent = ApkArtifactActionHandler.artifactIdentity("parent-A", "/download/parent-A", "rev_0001/app-release.apk")
        val branch = ApkArtifactActionHandler.artifactIdentity("branch-B", "/download/branch-B", "rev_0001/app-release.apk")
        assertFalse(ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = true, installedArtifactMatches = parent == branch
        ))
        assertTrue(ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = true, installedArtifactMatches = branch == branch
        ))
        // Installing B replaces A, so returning to A requires its APK too.
        assertFalse(ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = true, installedArtifactMatches = branch == parent
        ))
    }

    @Test
    fun `another revision in the same task must download even with a shared URL`() {
        val installed = ApkArtifactActionHandler.artifactIdentity("task-A", "/download/task-A", "rev_0001/app-release.apk")
        val requested = ApkArtifactActionHandler.artifactIdentity("task-A", "/download/task-A", "rev_0002/app-release.apk")
        assertFalse(ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = true, installedArtifactMatches = installed == requested
        ))
    }

    @Test
    fun `unknown installation identity must not launch by package alone`() {
        assertFalse(ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = true, installedArtifactMatches = false
        ))
    }

    @Test
    fun `one stable file name is used for a task artifact`() {
        assertEquals(
            "generated_app_abc123.apk",
            ApkArtifactActionHandler.transientApkFileName("abc123")
        )
    }

    @Test
    fun `different revisions cannot reuse a stale cached APK`() {
        val firstRevision = ApkArtifactActionHandler.transientApkFileName(
            "abc123",
            "/download/abc123",
            "revisions/rev_0001/project/build/app/outputs/flutter-apk/app-release.apk"
        )
        val secondRevision = ApkArtifactActionHandler.transientApkFileName(
            "abc123",
            "/download/abc123",
            "revisions/rev_0002/project/build/app/outputs/flutter-apk/app-release.apk"
        )

        assertTrue(firstRevision.startsWith("generated_app_abc123-"))
        assertTrue(firstRevision.endsWith(".apk"))
        assertFalse(firstRevision == secondRevision)
    }

    @Test
    fun `installed artifact identity includes task and revision`() {
        assertEquals(
            "task-1|revisions/rev_0002/app-release.apk",
            ApkArtifactActionHandler.artifactIdentity(
                "task-1",
                "/download/task-1",
                "revisions/rev_0002/app-release.apk"
            )
        )
        assertFalse(
            ApkArtifactActionHandler.artifactIdentity(
                "task-1",
                "/download/task-1",
                "revisions/rev_0001/app-release.apk"
            ) ==
                ApkArtifactActionHandler.artifactIdentity(
                    "task-1",
                    "/download/task-1",
                    "revisions/rev_0002/app-release.apk"
                )
        )
    }

    @Test
    fun `artifact path takes precedence over a shared download URL`() {
        assertFalse(
            ApkArtifactActionHandler.artifactsMatch(
                targetTaskId = "task-1",
                targetUrl = "/download/task-1",
                targetArtifactPath = "revisions/rev_0001/app-release.apk",
                candidateTaskId = "task-1",
                candidateUrl = "/download/task-1",
                candidateArtifactPath = "revisions/rev_0002/app-release.apk"
            )
        )
        assertTrue(
            ApkArtifactActionHandler.artifactsMatch(
                targetTaskId = "task-1",
                targetUrl = "/download/task-1",
                targetArtifactPath = "revisions/rev_0001/app-release.apk",
                candidateTaskId = "task-1",
                candidateUrl = "/download/task-1",
                candidateArtifactPath = "revisions/rev_0001/app-release.apk"
            )
        )
    }

    @Test
    fun `unsafe task id characters are removed from file name`() {
        assertEquals(
            "generated_app_task_with_spaces.apk",
            ApkArtifactActionHandler.transientApkFileName("task with spaces")
        )
    }

    @Test
    fun `only generated APK and partial files are managed`() {
        assertTrue(ApkArtifactActionHandler.isManagedApkFileName("generated_app_task.apk"))
        assertTrue(ApkArtifactActionHandler.isManagedApkFileName("generated_app_task.apk.tmp"))
        assertFalse(ApkArtifactActionHandler.isManagedApkFileName("reference.jpg"))
        assertFalse(ApkArtifactActionHandler.isManagedApkFileName("app-release.apk"))
    }
}
