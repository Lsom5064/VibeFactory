package kr.ac.kangwon.hai.vibefactory

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.*
import org.junit.Test
import retrofit2.HttpException
import retrofit2.Response
import java.io.IOException

class ApkPreparationFeedbackTest {
    @Test
    fun showsWaitingAndServerStageBeforeHeadersAndStopsPollingAfterwards() = runBlocking {
        withTimeout(3_000) {
            val prepared = CompletableDeferred<Unit>()
            val headers = CompletableDeferred<String>()
            val messages = mutableListOf<ApkPreparationFeedback>()
            var requests = 0
            val download = async {
                withApkPreparationFeedback("task", "request", "waiting", fetchStatus = {
                    requests++
                    ApkDownloadStatusResponse("task", "request", "preparing", "startup", "checking startup", 15.0)
                }, onFeedback = {
                    messages += it
                    if (it.elapsedSeconds == 15L) prepared.complete(Unit)
                }, pollIntervalMs = 1) { headers.await() }
            }
            prepared.await()
            assertFalse(download.isCompleted)
            assertEquals("waiting", messages.first().message)
            assertTrue(messages.any { it.message == "checking startup" })
            headers.complete("APK response")
            assertEquals("APK response", download.await())
            val count = requests
            delay(10)
            assertEquals(count, requests)
        }
    }

    @Test
    fun staleOrOtherTaskFeedbackIsIgnored() = runBlocking {
        val messages = mutableListOf<String>()
        withApkPreparationFeedback("task", "request", "waiting", fetchStatus = {
            ApkDownloadStatusResponse("other-task", "request", "preparing", "build", "wrong task")
        }, onFeedback = { messages += it.message }, pollIntervalMs = 1) {
            delay(380)
        }
        assertEquals(listOf("waiting"), messages)
    }

    @Test
    fun olderServerWithoutStatusRouteDoesNotBreakDownload() = runBlocking {
        var requests = 0
        val result = withApkPreparationFeedback("task", "request", "waiting", fetchStatus = {
            requests++
            throw HttpException(Response.error<ApkDownloadStatusResponse>(404, "not found".toResponseBody()))
        }, onFeedback = {}, pollIntervalMs = 1) { delay(380); "APK" }
        assertEquals("APK", result)
        assertEquals(1, requests)
    }

    @Test
    fun stalledStatusCallIsCancelledWhenHeadersArrive() = runBlocking {
        withTimeout(3_000) {
            val entered = CompletableDeferred<Unit>()
            val never = CompletableDeferred<ApkDownloadStatusResponse>()
            var cancelled = false
            val result = withApkPreparationFeedback("task", "request", "waiting", fetchStatus = {
                entered.complete(Unit)
                try { never.await() } finally { cancelled = true }
            }, onFeedback = {}) { entered.await(); "APK" }
            assertEquals("APK", result)
            assertTrue(cancelled)
        }
    }

    @Test
    fun progressCannotHideDownloadFailure() = runBlocking {
        try {
            withApkPreparationFeedback("task", "request", "waiting", fetchStatus = {
                error("not reached")
            }, onFeedback = {}) { throw IOException("download disconnected") }
            fail("Expected download error")
        } catch (expected: IOException) {
            assertEquals("download disconnected", expected.message)
        }
    }
}
