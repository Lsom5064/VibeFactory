package kr.ac.kangwon.hai.vibefactory

import com.google.gson.Gson
import okhttp3.ConnectionPool
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit

object HostAppConfig {
    val BASE_URL: String = BuildConfig.VIBE_SERVER_BASE_URL
    const val PREFS_NAME = "vibefactory_prefs"
    const val PREF_DEVICE_ID = "device_id"
    const val PREF_PHONE_NUMBER = "phone_number"
    const val PREF_LAST_TASK_ID = "last_task_id"
    const val PREF_TASK_TIMELINES = "task_timelines"
    const val PREF_TASK_STATUS_BUBBLES = "task_status_bubbles"
    const val PREF_PENDING_RUNTIME_ERRORS = "pending_runtime_errors"
    const val PREF_HIDDEN_TASK_IDS = "hidden_task_ids"
    const val PREF_NOTIFIED_BUILD_SUCCESS_TASK_IDS = "notified_build_success_task_ids"
    const val PREF_MONITORED_TASK_IDS = "foreground_monitored_task_ids"
    const val PREF_MONITORED_TASK_APP_NAMES = "foreground_monitored_task_app_names"
    const val PREF_NOTIFIED_TERMINAL_TASK_IDS = "foreground_notified_terminal_task_ids"
    const val PREF_TASK_ARTIFACT_STATES = "task_artifact_states"
    const val PREF_PENDING_INSTALL_APK_PATH = "pending_install_apk_path"
    const val PREF_PENDING_INSTALL_TASK_ID = "pending_install_task_id"
    const val PREF_PENDING_INSTALL_PACKAGE_NAME = "pending_install_package_name"
    const val PREF_PENDING_INSTALL_PACKAGE_WAS_INSTALLED = "pending_install_package_was_installed"
    const val PREF_TOKEN_LIMIT = "token_limit"
    const val PREF_DARK_MODE_ENABLED = "dark_mode_enabled"
}

private val hostConnectionPool = ConnectionPool()

internal fun createVibeHttpClient(
    connectTimeoutSeconds: Long = 15,
    readTimeoutSeconds: Long = 120,
    writeTimeoutSeconds: Long = 120,
    callTimeoutSeconds: Long? = 150
): OkHttpClient {
    val clientBuilder = OkHttpClient.Builder()
        // Reuse sockets across screens without sharing their request dispatchers.
        .connectionPool(hostConnectionPool)
        .addInterceptor(HostRequestFailureRuntime.interceptor)
        .connectTimeout(connectTimeoutSeconds, TimeUnit.SECONDS)
        .readTimeout(readTimeoutSeconds, TimeUnit.SECONDS)
        .writeTimeout(writeTimeoutSeconds, TimeUnit.SECONDS)

    if (callTimeoutSeconds != null) {
        clientBuilder.callTimeout(callTimeoutSeconds, TimeUnit.SECONDS)
    }

    return clientBuilder.build()
}

internal fun createGenerationVibeHttpClient(): OkHttpClient = createVibeHttpClient(
    // Code-aware request analysis can take 180 seconds, before build queuing.
    readTimeoutSeconds = 240,
    callTimeoutSeconds = 300
)

fun createVibeApiService(
    gson: Gson? = null,
    connectTimeoutSeconds: Long = 15,
    readTimeoutSeconds: Long = 120,
    writeTimeoutSeconds: Long = 120,
    callTimeoutSeconds: Long? = 150,
    httpClient: OkHttpClient? = null
): VibeApiService {
    val converterFactory = gson?.let { GsonConverterFactory.create(it) }
        ?: GsonConverterFactory.create()

    return Retrofit.Builder()
        .baseUrl(HostAppConfig.BASE_URL)
        .client(httpClient ?: createVibeHttpClient(
            connectTimeoutSeconds, readTimeoutSeconds, writeTimeoutSeconds, callTimeoutSeconds
        ))
        .addConverterFactory(converterFactory)
        .build()
        .create(VibeApiService::class.java)
}

fun createGenerationVibeApiService(gson: Gson? = null): VibeApiService =
    createVibeApiService(gson = gson, httpClient = createGenerationVibeHttpClient())

fun createDownloadVibeApiService(gson: Gson? = null): VibeApiService {
    return createVibeApiService(
        gson = gson,
        connectTimeoutSeconds = 20,
        readTimeoutSeconds = 600,
        writeTimeoutSeconds = 120,
        callTimeoutSeconds = null
    )
}
