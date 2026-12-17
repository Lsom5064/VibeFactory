package kr.ac.kangwon.hai.vibefactory.ui_editor

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kr.ac.kangwon.hai.vibefactory.UiResourceFileDto
import java.io.File
import java.security.MessageDigest
import java.util.UUID
import kotlinx.coroutines.CancellationException

/** Call on Dispatchers.IO. Shared source images are keyed by resource reference and verified by hash. */
internal object UiPreviewRasterLoader {
    suspend fun load(files: List<UiResourceFileDto>, cacheDir: File,
                     fetch: suspend (String) -> ByteArray): Map<String, Bitmap> {
        val result = linkedMapOf<String, Bitmap>()
        var used = 0L
        for (file in files.filter { it.kind == "binary" && it.media_type.startsWith("image/") }.take(64)) {
            if (!file.sha256.matches(Regex("[a-fA-F0-9]{64}")) || file.size_bytes !in 1..8L * 1024 * 1024) continue
            if (used >= 24L * 1024 * 1024) break
            try {
                val directory = File(cacheDir, "ui_preview_resources").apply { mkdirs() }
                val target = File(directory, file.sha256.lowercase())
                fun valid(bytes: ByteArray): Boolean = bytes.size.toLong() == file.size_bytes &&
                    MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }.equals(file.sha256, true)
                val cached = target.takeIf(File::isFile)?.readBytes()?.takeIf(::valid)
                val bytes = cached ?: fetch(file.resource_path)
                require(valid(bytes))
                if (cached == null) {
                    val temporary = File(directory, ".${file.sha256}.${UUID.randomUUID()}")
                    temporary.writeBytes(bytes)
                    if (!temporary.renameTo(target)) temporary.delete()
                }
                val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
                if (bounds.outWidth <= 0 || bounds.outHeight <= 0) continue
                var sample = 1
                while (maxOf(bounds.outWidth, bounds.outHeight) / sample > 1024) sample *= 2
                val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = sample }) ?: continue
                used += bitmap.allocationByteCount
                val directoryName = file.resource_path.substringAfter("res/").substringBefore('/').substringBefore('-')
                val name = file.resource_path.substringAfterLast('/').substringBeforeLast('.').removeSuffix(".9")
                if (directoryName in setOf("drawable", "mipmap")) result["@$directoryName/$name"] = bitmap
            } catch (cancel: CancellationException) { throw cancel }
            catch (_: Exception) { /* Keep the XML preview usable if one source image is unavailable. */ }
        }
        return result
    }
}
