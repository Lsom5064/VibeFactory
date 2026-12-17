package kr.ac.kangwon.hai.vibefactory

import android.app.Activity
import android.app.Instrumentation
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import retrofit2.Response
import java.io.File
import java.lang.reflect.Proxy
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

@RunWith(AndroidJUnit4::class)
class BranchedApkInstallInstrumentedTest {
    @Test
    fun installedPackageMustMatchTheRequestedTaskAndRevision() {
        val base = InstrumentationRegistry.getInstrumentation().targetContext
        val prefix = "branch_artifact_test_${UUID.randomUUID()}_"
        val context = object : ContextWrapper(base) {
            override fun getSharedPreferences(name: String, mode: Int) =
                base.getSharedPreferences(prefix + name, mode)
        }
        val packageName = base.packageName
        assertNotNull(ApkArtifactActionHandler.installedPackageSnapshot(base, packageName))
        val parent = ApkArtifactActionHandler.artifactIdentity("parent-A", "/download/A", "rev_0001/app-release.apk")
        val branch = ApkArtifactActionHandler.artifactIdentity("branch-B", "/download/B", "rev_0001/app-release.apk")
        val nextRevision = ApkArtifactActionHandler.artifactIdentity("branch-B", "/download/B", "rev_0002/app-release.apk")
        fun canOpen(identity: String) = ApkArtifactActionHandler.shouldLaunchInstalledArtifact(
            packageInstalled = ApkArtifactActionHandler.installedPackageSnapshot(base, packageName) != null,
            installedArtifactMatches = ApkArtifactActionHandler.installedArtifactMatches(context, packageName, identity)
        )
        ApkArtifactActionHandler.recordInstalledArtifact(context, packageName, parent)
        assertTrue(canOpen(parent))
        assertFalse(canOpen(branch))
        ApkArtifactActionHandler.recordInstalledArtifact(context, packageName, branch)
        assertTrue(canOpen(branch))
        assertFalse(canOpen(parent))
        assertFalse(canOpen(nextRevision))
    }

    @Test
    fun actualChatActionDownloadsBranchAndRequestsInstallerInsteadOfOpeningParent() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        // Do not disturb an install already in progress or existing cached APKs.
        val hostPrefs = context.getSharedPreferences(HostAppConfig.PREFS_NAME, Context.MODE_PRIVATE)
        assumeTrue(hostPrefs.getString(HostAppConfig.PREF_PENDING_INSTALL_APK_PATH, null).isNullOrBlank())
        assumeTrue(context.externalCacheDir?.listFiles().orEmpty().none {
            ApkArtifactActionHandler.isManagedApkFileName(it.name)
        })
        val installedPrefs = context.getSharedPreferences("generated_app_installed_artifacts", Context.MODE_PRIVATE)
        val previousIdentity = installedPrefs.getString(context.packageName, null)
        val branchTaskId = UUID.randomUUID().toString().replace("-", "")
        val branchPath = "revisions/rev_0001/project/app/build/outputs/apk/release/app-release.apk"
        val parentIdentity = ApkArtifactActionHandler.artifactIdentity("synthetic-parent-A", null, branchPath)
        val requestedIdentity = ApkArtifactActionHandler.artifactIdentity(branchTaskId, null, branchPath)
        // Use this installed host package as the shared package fixture. The
        // installer is intercepted; no generated or participant app is replaced.
        ApkArtifactActionHandler.recordInstalledArtifact(context, context.packageName, parentIdentity)
        val downloads = AtomicInteger()
        val opens = AtomicInteger()
        val installerRequested = CountDownLatch(1)
        val apkBytes = File(context.packageCodePath).readBytes()
        val api = Proxy.newProxyInstance(VibeApiService::class.java.classLoader,
            arrayOf(VibeApiService::class.java)) { _, method, args ->
            check(method.name == "downloadApk")
            assertEquals(branchTaskId, args!![0])
            assertEquals(branchPath, args[4])
            downloads.incrementAndGet()
            Response.success(apkBytes.toResponseBody("application/vnd.android.package-archive".toMediaType()))
        } as VibeApiService
        val monitor = object : Instrumentation.ActivityMonitor() {
            override fun onStartActivity(intent: Intent): Instrumentation.ActivityResult? {
                if (intent.action == Intent.ACTION_INSTALL_PACKAGE ||
                    intent.action == Intent.ACTION_VIEW && intent.type == "application/vnd.android.package-archive") {
                    installerRequested.countDown()
                    return Instrumentation.ActivityResult(Activity.RESULT_CANCELED, null)
                }
                if (intent.component?.className == MainActivity::class.java.name) {
                    opens.incrementAndGet()
                    return Instrumentation.ActivityResult(Activity.RESULT_CANCELED, null)
                }
                return null
            }
        }
        try {
            ActivityScenario.launch<MainActivity>(Intent(context, MainActivity::class.java)).use { scenario ->
                instrumentation.addMonitor(monitor)
                try {
                    scenario.onActivity { activity ->
                        activity.javaClass.getDeclaredField("downloadApiService").apply {
                            isAccessible = true
                            set(activity, api)
                        }
                        val message = ChatMessage(
                            id = "synthetic-branch-artifact", kind = MessageKind.STATUS, title = null, body = "",
                            artifactTaskId = branchTaskId,
                            artifactApkUrl = "http://127.0.0.1/download/$branchTaskId",
                            artifactApkPath = branchPath, artifactPackageName = context.packageName,
                            // A stale render flag must not override the real install identity.
                            artifactInstalled = true, artifactCanDownload = true
                        )
                        activity.javaClass.getDeclaredMethod("handleArtifactDownloadRequested", ChatMessage::class.java).apply {
                            isAccessible = true
                            invoke(activity, message)
                        }
                    }
                    assertTrue("The branch never reached the installer", installerRequested.await(20, TimeUnit.SECONDS))
                    assertEquals(1, downloads.get())
                    assertEquals("The installed parent was opened", 0, opens.get())
                    scenario.onActivity { activity ->
                        val identity = activity.javaClass.getDeclaredField("pendingInstallArtifactIdentity").apply { isAccessible = true }.get(activity)
                        assertEquals(requestedIdentity, identity)
                        assertTrue(ApkArtifactActionHandler.installedArtifactMatches(context, context.packageName, parentIdentity))
                    }
                    println("BRANCH_DOWNLOAD_AND_INSTALLER_ROUTING_VERIFIED=true")
                } finally {
                    instrumentation.removeMonitor(monitor)
                    scenario.onActivity { activity ->
                        activity.javaClass.getDeclaredMethod("clearPendingInstallState").apply {
                            isAccessible = true
                            invoke(activity)
                        }
                    }
                }
            }
        } finally {
            installedPrefs.edit().apply {
                if (previousIdentity == null) remove(context.packageName)
                else putString(context.packageName, previousIdentity)
            }.commit()
        }
    }
}
