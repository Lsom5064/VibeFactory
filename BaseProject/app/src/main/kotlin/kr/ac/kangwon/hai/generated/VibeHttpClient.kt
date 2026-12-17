package kr.ac.kangwon.hai.generated

import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

class VibeHttpException(
    val statusCode: Int,
    val responseBody: String,
) : IOException("Vibe server request failed: $statusCode $responseBody")

class VibeHttpClient(
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .build(),
) {
    suspend fun request(
        method: String,
        url: String,
        payload: JSONObject? = null,
    ): JSONObject {
        val requestBuilder = Request.Builder()
            .url(url)
            .header("Accept", "application/json")
        val requestBody = payload
            ?.toString()
            ?.toRequestBody(JSON_MEDIA_TYPE)
        requestBuilder.method(method, requestBody)

        return execute(requestBuilder.build()) { response ->
            val responseText = response.body?.string().orEmpty()
            if (responseText.isBlank()) JSONObject() else JSONObject(responseText)
        }
    }

    /** Reads public text asynchronously. Run subsequent HTML/XML parsing on a background dispatcher. */
    suspend fun getText(url: String, maxBytes: Long = 2L * 1024 * 1024): String {
        require(maxBytes in 1..8L * 1024 * 1024) { "Text response limit must be between 1 byte and 8 MiB" }
        val request = Request.Builder().url(url)
            .header("Accept", "text/html, application/xhtml+xml, text/plain, application/xml, text/csv, */*;q=0.5")
            .build()
        return execute(request, maxBytes = maxBytes) { response ->
            // ResponseBody handles Content-Type charset and BOM after the bounded read.
            response.body?.string().orEmpty()
        }
    }

    private suspend fun <T> execute(request: Request, maxBytes: Long? = null, decode: (Response) -> T): T =
        suspendCancellableCoroutine { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, error: IOException) {
                    if (continuation.isActive) continuation.resumeWithException(error)
                }

                override fun onResponse(call: Call, response: Response) {
                    val result = runCatching {
                        response.use {
                            if (!continuation.isActive) return
                            if (maxBytes != null) response.body?.let { body ->
                                if (body.contentLength() > maxBytes) throw IOException("Text response exceeds the allowed size")
                                val source = body.source()
                                source.request(maxBytes + 1)
                                if (source.buffer.size > maxBytes) throw IOException("Text response exceeds the allowed size")
                            }
                            if (!response.isSuccessful) {
                                throw VibeHttpException(response.code, response.body?.string().orEmpty())
                            }
                            decode(response)
                        }
                    }
                    result.onSuccess(continuation::resume)
                        .onFailure(continuation::resumeWithException)
                }
            })
        }

    companion object {
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()
    }
}

internal fun Map<String, Any?>.toJsonObject(): JSONObject = JSONObject().also { target ->
    forEach { (key, value) -> target.put(key, value.toJsonValue()) }
}

private fun Any?.toJsonValue(): Any = when (this) {
    null -> JSONObject.NULL
    is Map<*, *> -> JSONObject().also { target ->
        forEach { (key, value) ->
            if (key != null) target.put(key.toString(), value.toJsonValue())
        }
    }
    is Iterable<*> -> JSONArray().also { target -> forEach { target.put(it.toJsonValue()) } }
    is Array<*> -> JSONArray().also { target -> forEach { target.put(it.toJsonValue()) } }
    else -> this
}

internal fun JSONObject.toMap(): Map<String, Any?> = keys().asSequence().associateWith { key ->
    get(key).toKotlinValue()
}

private fun Any.toKotlinValue(): Any? = when (this) {
    JSONObject.NULL -> null
    is JSONObject -> toMap()
    is JSONArray -> (0 until length()).map { get(it).toKotlinValue() }
    else -> this
}
