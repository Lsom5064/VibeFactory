package kr.ac.kangwon.hai.vibefactory

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import retrofit2.HttpException

internal data class ApkPreparationFeedback(val message: String, val elapsedSeconds: Long = 0L)

/** Poll only while HTTP headers are pending; progress errors never fail the APK transfer. */
internal suspend fun <T> withApkPreparationFeedback(
    taskId: String,
    requestId: String,
    waitingMessage: String,
    fetchStatus: suspend () -> ApkDownloadStatusResponse,
    onFeedback: suspend (ApkPreparationFeedback) -> Unit,
    pollIntervalMs: Long = 2_000L,
    download: suspend () -> T
): T = coroutineScope {
    onFeedback(ApkPreparationFeedback(waitingMessage))
    val monitor = launch {
        delay(350L)
        while (isActive) {
            val status = try {
                fetchStatus()
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                // Older servers keep working with the initial waiting message.
                if (error is HttpException && error.code() in setOf(404, 405)) break
                null
            }
            if (status != null && status.task_id == taskId && status.request_id == requestId &&
                status.state != "unknown" && status.message.isNotBlank()) {
                onFeedback(ApkPreparationFeedback(status.message, status.elapsed_seconds.toLong().coerceAtLeast(0L)))
                if (status.state in setOf("ready", "failed")) break
            }
            delay(pollIntervalMs)
        }
    }
    try {
        download()
    } finally {
        monitor.cancelAndJoin()
    }
}
