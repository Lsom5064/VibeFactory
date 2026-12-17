package kr.ac.kangwon.hai.vibefactory

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.IOException
import java.net.ServerSocket
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

class HostRequestFailureTest {
    @get:Rule val temporary = TemporaryFolder()

    private fun record() = JsonObject().apply {
        addProperty("request_id", UUID.randomUUID().toString())
        addProperty("request_body", "사용자 전체 명세".repeat(20000))
    }

    @Test
    fun fullUnicodeAndImagesSurviveRestartAndOnlyAcknowledgedFilesAreRemoved() {
        val directory = temporary.newFolder()
        val journal = HostRequestFailureJournal(directory)
        val first = record().apply { addProperty("image", "YWJj".repeat(50000)) }
        val second = record()
        journal.save(first)
        journal.save(second)
        val restarted = HostRequestFailureJournal(directory)
        assertEquals(setOf(first, second), restarted.pending().toSet())
        restarted.acknowledge(listOf(first["request_id"].asString))
        assertEquals(listOf(second), restarted.pending())
    }

    @Test
    fun oversizedRecordsAreBatchedWithoutTruncatingOrDroppingAny() {
        val journal = HostRequestFailureJournal(temporary.newFolder())
        val first = record()
        val second = record()
        journal.save(first)
        journal.save(second)
        val batch = journal.pending(targetBytes = 32)
        assertEquals(1, batch.size)
        assertEquals(first["request_body"], batch.single()["request_body"])
        journal.acknowledge(batch.map { it["request_id"].asString })
        assertEquals(1, journal.pending().size)
    }

    @Test
    fun unreachableGenerationSavesFullBodyWithoutResendingBusinessRequest() {
        val journal = HostRequestFailureJournal(temporary.newFolder())
        val port = ServerSocket(0).use { it.localPort }
        val server = "http://127.0.0.1:$port".toHttpUrl()
        val body = JsonObject().apply {
            addProperty("prompt", "요청".repeat(20000))
            addProperty("annotation_xml", "<annotations version=\"3\"/>")
            addProperty("api_key", "synthetic-secret")
            add("attachments", JsonArray().apply { add(JsonObject().apply { addProperty("base64", "YWJj".repeat(10000)) }) })
        }
        val client = OkHttpClient.Builder().retryOnConnectionFailure(false)
            .addInterceptor(HostRequestFailureInterceptor(server, journal)).build()
        val request = Request.Builder().url("${server.toString().trimEnd('/')}/generate?access_token=synthetic-secret")
            .header("Authorization", "Bearer synthetic-secret")
            .post(body.toString().toRequestBody("application/json".toMediaType())).build()
        assertThrows(IOException::class.java) { client.newCall(request).execute() }
        val logged = journal.pending().single()
        val saved = JsonParser().parse(logged["request_body"].asString).asJsonObject
        assertEquals(body["prompt"], saved["prompt"])
        assertEquals(body["attachments"], saved["attachments"])
        assertEquals(body["annotation_xml"], saved["annotation_xml"])
        assertEquals("[REDACTED]", saved["api_key"].asString)
        assertFalse(logged.toString().contains("synthetic-secret"))
        assertEquals("unknown", logged["delivery_state"].asString)
        assertEquals("POST", logged["method"].asString)
        assertEquals("/generate", logged["path"].asString)
        assertFalse(logged["cancelled"].asBoolean)
    }

    private fun withResponse(response: String, test: (String) -> Unit): String {
        ServerSocket(0).use { server ->
            server.soTimeout = 5000
            val executor = Executors.newSingleThreadExecutor()
            try {
                val received = executor.submit<String> {
                    server.accept().use { socket ->
                        socket.soTimeout = 5000
                        val reader = socket.getInputStream().bufferedReader()
                        val line = reader.readLine()
                        var contentLength = 0
                        while (true) {
                            val header = reader.readLine() ?: break
                            if (header.isEmpty()) break
                            if (header.startsWith("Content-Length:", ignoreCase = true)) {
                                contentLength = header.substringAfter(':').trim().toInt()
                            }
                        }
                        // These synchronization fixtures use ASCII-only audit records.
                        var remaining = contentLength
                        val buffer = CharArray(1024)
                        while (remaining > 0) {
                            val count = reader.read(buffer, 0, minOf(buffer.size, remaining))
                            if (count < 0) break
                            remaining -= count
                        }
                        socket.getOutputStream().write(response.toByteArray())
                        socket.getOutputStream().flush()
                        line
                    }
                }
                test("http://127.0.0.1:${server.localPort}")
                return received.get(5, TimeUnit.SECONDS)
            } finally { executor.shutdownNow() }
        }
    }

    @Test
    fun truncatedResponseBodyIsSavedWithKnownResponseStatusAndTask() {
        val journal = HostRequestFailureJournal(temporary.newFolder())
        withResponse("HTTP/1.1 200 OK\r\nContent-Length: 100\r\nConnection: close\r\n\r\nshort") { url ->
            val client = OkHttpClient.Builder().addInterceptor(HostRequestFailureInterceptor(url.toHttpUrl(), journal)).build()
            client.newCall(Request.Builder().url("$url/status/synthetic-task").build()).execute().use {
                assertThrows(IOException::class.java) { it.body!!.string() }
            }
        }
        val logged = journal.pending().single()
        assertEquals("response_body", logged["failure_phase"].asString)
        assertEquals("response_headers_received", logged["delivery_state"].asString)
        assertEquals("synthetic-task", logged["task_id"].asString)
        assertEquals(200, logged["response_status"].asInt)
    }

    @Test
    fun successfulAndHttpErrorResponsesAreNotMisclassifiedAsUnreachable() {
        val journal = HostRequestFailureJournal(temporary.newFolder())
        for (code in listOf(200, 409, 500)) {
            withResponse("HTTP/1.1 $code Response\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}") { url ->
                val client = OkHttpClient.Builder().addInterceptor(HostRequestFailureInterceptor(url.toHttpUrl(), journal)).build()
                client.newCall(Request.Builder().url("$url/generate").build()).execute().use {
                    assertEquals("{}", it.body!!.string())
                }
            }
        }
        assertTrue(journal.pending().isEmpty())
    }

    @Test
    fun cancelledCallIsDistinguishableAndOriginalExceptionIsPreserved() {
        val journal = HostRequestFailureJournal(temporary.newFolder())
        val client = OkHttpClient.Builder().addInterceptor(HostRequestFailureInterceptor("http://127.0.0.1".toHttpUrl(), journal)).build()
        val call = client.newCall(Request.Builder().url("http://127.0.0.1/generate").build())
        call.cancel()
        assertThrows(IOException::class.java) { call.execute() }
        assertTrue(journal.pending().single()["cancelled"].asBoolean)
    }

    @Test
    fun uploadUsesOnlyAuditEndpointAndDoesNotAcknowledgeAnIncompleteResponse() {
        val journal = HostRequestFailureJournal(temporary.newFolder())
        val pending = JsonObject().apply { addProperty("request_id", UUID.randomUUID().toString()) }
        journal.save(pending)
        val incomplete = "{\"accepted_request_ids\":[]}"
        val line = withResponse("HTTP/1.1 200 OK\r\nContent-Length: ${incomplete.length}\r\nConnection: close\r\n\r\n$incomplete") { url ->
            assertThrows(IllegalStateException::class.java) {
                HostRequestFailureSync.uploadBatch(journal, listOf(pending), "synthetic-device", url, OkHttpClient())
            }
        }
        assertEquals("POST /client/request-failures HTTP/1.1", line)
        assertEquals(listOf(pending), HostRequestFailureJournal(temporary.root.listFiles()!!.first()).pending())
        val accepted = "{\"accepted_request_ids\":[\"${pending["request_id"].asString}\"]}"
        withResponse("HTTP/1.1 200 OK\r\nContent-Length: ${accepted.length}\r\nConnection: close\r\n\r\n$accepted") { url ->
            HostRequestFailureSync.uploadBatch(journal, listOf(pending), "synthetic-device", url, OkHttpClient())
        }
        assertTrue(journal.pending().isEmpty())
    }

    @Test
    fun structuredSecretsAreRedactedWithoutRedactingPromptOrTokenCounts() {
        val value = JsonParser().parse("""{"nested":{"clientSecret":"secret"},"prompt":"user input","total_tokens":34}""")
        val result = RequestLogCredentials.redact(value).asJsonObject
        assertEquals("[REDACTED]", result["nested"].asJsonObject["clientSecret"].asString)
        assertEquals("user input", result["prompt"].asString)
        assertEquals(34, result["total_tokens"].asInt)
    }
}
