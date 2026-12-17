package kr.ac.kangwon.hai.vibefactory

import com.google.gson.JsonElement
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import com.google.gson.JsonPrimitive
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.UUID
import java.util.zip.GZIPInputStream
import java.util.zip.GZIPOutputStream

/** App-private, lossless outbox. Only an acknowledged audit record may be removed. */
internal class HostRequestFailureJournal(private val directory: File) {
    @Synchronized
    fun save(record: JsonObject) {
        val id = UUID.fromString(record["request_id"].asString).toString()
        check(directory.isDirectory || directory.mkdirs()) { "Cannot create request failure journal" }
        val temporary = File(directory, "$id.tmp")
        FileOutputStream(temporary).use { output ->
            GZIPOutputStream(output).use { compressed ->
                compressed.write(record.toString().toByteArray(Charsets.UTF_8))
                compressed.finish()
                compressed.flush()
                output.fd.sync()
            }
        }
        Files.move(temporary.toPath(), File(directory, "$id.json.gz").toPath(),
            StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
    }

    @Synchronized
    fun pending(maxRecords: Int = 20, targetBytes: Int = 2 * 1024 * 1024): List<JsonObject> {
        val result = mutableListOf<JsonObject>()
        var bytes = 0
        for (file in directory.listFiles().orEmpty().filter { it.name.endsWith(".json.gz") }
            .sortedBy { it.name }) {
            // A damaged file is retained and reported, never silently discarded.
            val record = GZIPInputStream(file.inputStream()).bufferedReader(Charsets.UTF_8).use {
                JsonParser().parse(it).asJsonObject
            }
            val size = record.toString().toByteArray(Charsets.UTF_8).size
            if (result.isNotEmpty() && bytes + size > targetBytes) break
            result.add(record)
            bytes += size
            if (result.size >= maxRecords) break
        }
        return result
    }

    @Synchronized
    fun acknowledge(ids: Collection<String>) {
        ids.forEach { rawId ->
            val id = UUID.fromString(rawId).toString()
            val file = File(directory, "$id.json.gz")
            check(!file.exists() || file.delete()) { "Cannot acknowledge request failure" }
        }
    }
}

internal object RequestLogCredentials {
    private val names = setOf("apikey", "password", "keystorepassword", "keypassword", "storepassword",
        "authorization", "cookie", "setcookie", "xadmintoken", "admintoken", "accesstoken",
        "refreshtoken", "clientsecret", "secretkey", "privatekey", "credentialvalue", "authtoken", "idtoken")

    fun isSecret(name: String): Boolean {
        val key = name.lowercase().filter { it in 'a'..'z' || it in '0'..'9' }
        return key in names || listOf("apikey", "password", "clientsecret").any { key.endsWith(it) }
    }

    fun redact(value: JsonElement): JsonElement = when {
        value.isJsonObject -> JsonObject().apply {
            value.asJsonObject.entrySet().forEach { (key, item) ->
                add(key, if (isSecret(key)) JsonPrimitive("[REDACTED]") else redact(item))
            }
        }
        value.isJsonArray -> com.google.gson.JsonArray().apply { value.asJsonArray.forEach { add(redact(it)) } }
        else -> value.deepCopy()
    }
}
