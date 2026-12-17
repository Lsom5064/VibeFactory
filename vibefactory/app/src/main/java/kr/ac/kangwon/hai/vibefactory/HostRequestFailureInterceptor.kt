package kr.ac.kangwon.hai.vibefactory

import com.google.gson.JsonArray
import com.google.gson.JsonNull
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import okhttp3.HttpUrl
import okhttp3.Interceptor
import okhttp3.Request
import okhttp3.Response
import okhttp3.ResponseBody
import okio.Buffer
import okio.BufferedSource
import okio.ForwardingSource
import okio.buffer
import java.io.IOException
import java.time.Instant
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean

internal class HostRequestFailureInterceptor(
    private val server: HttpUrl,
    private val journal: HostRequestFailureJournal,
    private val onStored: () -> Unit = {},
    private val onResponse: () -> Unit = {},
    private val onStorageError: () -> Unit = {}
) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        val url = request.url
        if (url.scheme != server.scheme || url.host != server.host || url.port != server.port ||
            url.encodedPath.startsWith("/admin/") || url.encodedPath == "/client/request-failures") {
            return chain.proceed(request)
        }
        val started = Instant.now().toString()
        val recorded = AtomicBoolean(false)
        fun failed(error: IOException, phase: String, status: Int? = null) {
            if (!recorded.compareAndSet(false, true)) return
            try {
                journal.save(failureRecord(request, started, error, phase, status, chain.call().isCanceled()))
                onStored()
            } catch (_: Exception) {
                // A logging problem must not hide or replace the original network exception.
                onStorageError()
            }
        }
        val response = try {
            chain.proceed(request)
        } catch (error: IOException) {
            failed(error, "request")
            throw error
        }
        onResponse()
        val body = response.body ?: return response
        val source = object : ForwardingSource(body.source()) {
            override fun read(sink: Buffer, byteCount: Long): Long = try {
                super.read(sink, byteCount)
            } catch (error: IOException) {
                failed(error, "response_body", response.code)
                throw error
            }
        }.buffer()
        return response.newBuilder().body(object : ResponseBody() {
            override fun contentType() = body.contentType()
            override fun contentLength() = body.contentLength()
            override fun source(): BufferedSource = source
        }).build()
    }

    private fun failureRecord(
        request: Request, started: String, error: IOException, phase: String, status: Int?, cancelled: Boolean
    ): JsonObject = JsonObject().apply {
        addProperty("request_id", UUID.randomUUID().toString())
        addProperty("started_at", started)
        addProperty("failed_at", Instant.now().toString())
        addProperty("method", request.method)
        addProperty("server_base_url", "${server.scheme}://${server.host}:${server.port}")
        addProperty("path", request.url.encodedPath)
        add("query", JsonArray().apply {
            (0 until request.url.querySize).forEach { index ->
                val key = request.url.queryParameterName(index)
                add(JsonArray().apply {
                    add(key)
                    add(if (RequestLogCredentials.isSecret(key)) "[REDACTED]" else request.url.queryParameterValue(index))
                })
            }
        })
        // Headers (Authorization, cookies, etc.) are deliberately never stored.
        val requestBody = request.body
        if (requestBody != null && !requestBody.isDuplex() && !requestBody.isOneShot()) {
            val buffer = Buffer()
            requestBody.writeTo(buffer)
            val body = try {
                RequestLogCredentials.redact(JsonParser().parse(buffer.readUtf8()))
            } catch (_: Exception) {
                null
            }
            addProperty("request_body", body?.toString() ?: "[NON_JSON_BODY_OMITTED]")
            if (body?.isJsonObject == true) {
                body.asJsonObject.get("task_id")?.takeIf { it.isJsonPrimitive }?.let { add("task_id", it) }
            }
        }
        if (!has("task_id")) {
            val segments = request.url.pathSegments
            if (segments.size >= 2 && segments[0] in setOf("tasks", "apps", "status", "download")) {
                addProperty("task_id", segments[1])
            }
        }
        addProperty("error_class", error.javaClass.name)
        addProperty("failure_phase", phase)
        addProperty("delivery_state", if (status == null) "unknown" else "response_headers_received")
        addProperty("cancelled", cancelled)
        if (status == null) add("response_status", JsonNull.INSTANCE) else addProperty("response_status", status)
    }
}
