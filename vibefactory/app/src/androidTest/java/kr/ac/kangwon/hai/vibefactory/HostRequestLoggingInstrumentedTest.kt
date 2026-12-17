package kr.ac.kangwon.hai.vibefactory

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.io.IOException
import java.net.ServerSocket
import java.util.UUID

/** Uses synthetic identities and isolated storage; never changes participant preferences. */
@RunWith(AndroidJUnit4::class)
class HostRequestLoggingInstrumentedTest {
    private fun server(): String {
        val configured = InstrumentationRegistry.getArguments().getString("requestLoggingServerUrl")
        assumeTrue(configured == "http://127.0.0.1:18093")
        return configured!!
    }

    @Test
    fun failedRequestSurvivesJournalReopenThenUploadsExactlyOnce() {
        val uploadServer = server()
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val directory = File(context.filesDir, "request_logging_test_${UUID.randomUUID()}")
        val journal = HostRequestFailureJournal(directory)
        val port = ServerSocket(0).use { it.localPort }
        val unavailable = "http://127.0.0.1:$port"
        val client = OkHttpClient.Builder().retryOnConnectionFailure(false)
            .addInterceptor(HostRequestFailureInterceptor(unavailable.toHttpUrl(), journal)).build()
        val body = JsonObject().apply {
            addProperty("prompt", "네트워크 실패 명세를 보존합니다".repeat(1000))
            addProperty("annotation_xml", "<annotations version=\"3\"><addition/></annotations>")
            addProperty("reference_image_base64", "YWJj".repeat(1000))
        }
        try {
            client.newCall(Request.Builder().url("$unavailable/generate")
                .post(body.toString().toRequestBody("application/json".toMediaType())).build()).execute().close()
            fail("The isolated port should be unreachable")
        } catch (_: IOException) { }
        val reopened = HostRequestFailureJournal(directory)
        val pending = reopened.pending()
        assertEquals(1, pending.size)
        assertEquals(body, JsonParser().parse(pending.single()["request_body"].asString))
        val requestId = pending.single()["request_id"].asString
        HostRequestFailureSync.uploadBatch(reopened, pending, "logging-synthetic-device", uploadServer, OkHttpClient())
        assertTrue(reopened.pending().isEmpty())
        // Simulate an acknowledgement lost after the server commit: reupload cannot add another DB row.
        journal.save(pending.single())
        HostRequestFailureSync.uploadBatch(journal, pending, "logging-synthetic-device", uploadServer, OkHttpClient())
        assertTrue(journal.pending().isEmpty())
        println("FAILED_REQUEST_AUDIT_ACKNOWLEDGED=$requestId")
    }

    @Test
    fun sharedDataCreateUpdateDeleteKeepExistingApiContract() {
        val url = server() + "/apps/logging-history-task/data/entries"
        val client = OkHttpClient()
        fun perform(method: String, path: String, json: String? = null): JsonObject {
            val body = json?.toRequestBody("application/json".toMediaType())
            return client.newCall(Request.Builder().url(path).method(method, body).build()).execute().use {
                assertEquals(200, it.code)
                JsonParser().parse(it.body!!.string()).asJsonObject
            }
        }
        val created = perform("POST", url,
            """{"package_name":"test.logging.generated","owner_id":"synthetic-owner","data":{"text":"before","keep":1}}""")
        val record = created.getAsJsonObject("record")
        val id = record["record_id"].asString
        val updated = perform("PATCH", "$url/$id",
            """{"package_name":"test.logging.generated","data":{"text":"after"}}""")
        assertEquals("after", updated.getAsJsonObject("record").getAsJsonObject("data")["text"].asString)
        assertEquals(1, updated.getAsJsonObject("record").getAsJsonObject("data")["keep"].asInt)
        val deleted = perform("DELETE", "$url/$id?package_name=test.logging.generated")
        assertTrue(deleted["deleted"].asBoolean)
        println("SHARED_DATA_RECORD_WITH_HISTORY=$id")
    }
}
