package kr.ac.kangwon.hai.generated

import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.After
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class VibeHttpClientTest {
    private val clients = mutableListOf<OkHttpClient>()

    private fun http(body: ResponseBody, code: Int = 200): VibeHttpClient {
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            assertEquals("GET", chain.request().method)
            assertTrue(chain.request().header("Accept")!!.contains("text/html"))
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(code).message("fixture").body(body).build()
        }.build()
        clients += client
        return VibeHttpClient(client)
    }

    @After fun closeClients() {
        clients.forEach {
            it.dispatcher.cancelAll()
            it.dispatcher.executorService.shutdownNow()
            it.connectionPool.evictAll()
        }
    }

    @Test fun `HTML stays text and Korean charset is preserved`() = runBlocking {
        val html = "<html><table><tr><td>자료</td><td>42</td></tr></table></html>"
        assertEquals(html, http(html.toResponseBody("text/html; charset=utf-8".toMediaType()))
            .getText("https://example.org/catalog"))
    }

    @Test fun `declared charset is used instead of assuming UTF8`() = runBlocking {
        val text = "café"
        val body = text.toByteArray(Charsets.ISO_8859_1)
            .toResponseBody("text/html; charset=iso-8859-1".toMediaType())
        assertEquals(text, http(body).getText("https://example.org/catalog"))
    }

    @Test fun `empty text response is accepted`() = runBlocking {
        assertEquals("", http("".toResponseBody()).getText("https://example.org/empty"))
    }

    @Test fun `HTTP failure keeps status and response body`() = runBlocking {
        try {
            http("unavailable".toResponseBody(), 503).getText("https://example.org/catalog")
            fail("Expected HTTP failure")
        } catch (error: VibeHttpException) {
            assertEquals(503, error.statusCode)
            assertEquals("unavailable", error.responseBody)
        }
    }

    @Test fun `oversized known-length body is rejected`() = runBlocking {
        try {
            http("123456".toResponseBody()).getText("https://example.org/catalog", maxBytes = 5)
            fail("Expected bounded-response failure")
        } catch (error: IOException) {
            assertTrue(error.message!!.contains("size"))
        }
    }

    @Test fun `unknown-length body is bounded and closed`() = runBlocking {
        var closed = false
        val body = object : ResponseBody() {
            val buffer = Buffer().writeUtf8("123456")
            override fun contentType() = "text/html".toMediaType()
            override fun contentLength() = -1L
            override fun source() = buffer
            override fun close() { closed = true; super.close() }
        }
        try {
            http(body).getText("https://example.org/catalog", maxBytes = 5)
            fail("Expected bounded-response failure")
        } catch (_: IOException) {
            assertTrue(closed)
        }
    }

    @Test fun `error responses also respect the size limit`() = runBlocking {
        try {
            http("123456".toResponseBody(), 403).getText("https://example.org/catalog", maxBytes = 5)
            fail("Expected bounded-response failure")
        } catch (error: IOException) {
            assertTrue(error.message!!.contains("size"))
        }
    }

    @Test fun `cancellation cancels the underlying call`() = runBlocking {
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        lateinit var call: okhttp3.Call
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            call = chain.call()
            entered.countDown()
            release.await(5, TimeUnit.SECONDS)
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(200).message("ok").body("late".toResponseBody()).build()
        }.build()
        clients += client
        val job = launch(kotlinx.coroutines.Dispatchers.Default) {
            VibeHttpClient(client).getText("https://example.org/slow")
        }
        try {
            assertTrue(entered.await(5, TimeUnit.SECONDS))
            job.cancelAndJoin()
            assertTrue(call.isCanceled())
        } finally {
            release.countDown()
        }
    }
}
