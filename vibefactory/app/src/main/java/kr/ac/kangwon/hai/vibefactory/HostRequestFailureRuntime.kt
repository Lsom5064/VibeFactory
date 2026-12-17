package kr.ac.kangwon.hai.vibefactory

import android.app.Application
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.util.Log
import com.google.gson.Gson
import com.google.gson.JsonArray
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.File
import java.util.concurrent.TimeUnit

internal object HostRequestFailureRuntime {
    private const val TAG = "RequestFailureLog"
    @Volatile private var delegate: HostRequestFailureInterceptor? = null
    val interceptor = Interceptor { chain -> delegate?.intercept(chain) ?: chain.proceed(chain.request()) }

    fun initialize(application: Application) {
        if (delegate != null) return
        val server = HostAppConfig.BASE_URL.toHttpUrl()
        val journal = HostRequestFailureJournal(File(application.filesDir, "request_failure_outbox"))
        val signals = Channel<Unit>(Channel.CONFLATED)
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        val signal = { signals.trySend(Unit); Unit }
        delegate = HostRequestFailureInterceptor(server, journal, onStored = signal, onResponse = signal,
            onStorageError = { Log.e(TAG, "Cannot persist request failure audit") })
        // A dedicated client has no failure interceptor: log synchronization cannot recursively log itself.
        val uploadClient = OkHttpClient.Builder().connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS).writeTimeout(120, TimeUnit.SECONDS)
            .callTimeout(150, TimeUnit.SECONDS).build()
        scope.launch {
            val preferences = HostPreferencesStore(application, Gson(), TAG)
            var retryMillis = 30_000L
            for (ignored in signals) {
                try {
                    while (true) {
                        val pending = journal.pending()
                        if (pending.isEmpty()) break
                        val deviceId = preferences.getOrCreateDeviceId()
                        HostRequestFailureSync.uploadBatch(journal, pending, deviceId, server.toString(), uploadClient)
                    }
                    retryMillis = 30_000L
                } catch (_: Exception) {
                    // Keep every unacknowledged file, including when an older server returns 404.
                    Log.w(TAG, "Request failure audit pending; retrying later")
                    delay(retryMillis)
                    retryMillis = (retryMillis * 2).coerceAtMost(300_000L)
                    signal()
                }
            }
        }
        val connectivity = application.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        connectivity.registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) { signal() }
        })
        signal()
    }
}

internal object HostRequestFailureSync {
    fun uploadBatch(journal: HostRequestFailureJournal, pending: List<JsonObject>, deviceId: String,
        serverBaseUrl: String, client: OkHttpClient) {
        val payload = JsonObject().apply {
            addProperty("device_id", deviceId)
            add("failures", JsonArray().apply { pending.forEach { add(it) } })
        }
        val server = serverBaseUrl.toHttpUrl()
        val request = Request.Builder().url(server.newBuilder().encodedPath("/client/request-failures")
            .query(null).build()).post(payload.toString().toRequestBody("application/json".toMediaType())).build()
        client.newCall(request).execute().use { response ->
            check(response.isSuccessful) { "Audit upload not acknowledged" }
            val accepted = JsonParser().parse(response.body!!.string()).asJsonObject
                .getAsJsonArray("accepted_request_ids").map { it.asString }.toSet()
            val sentIds = pending.map { it["request_id"].asString }.toSet()
            check(accepted.containsAll(sentIds)) { "Incomplete audit acknowledgement" }
            journal.acknowledge(sentIds)
        }
    }
}
