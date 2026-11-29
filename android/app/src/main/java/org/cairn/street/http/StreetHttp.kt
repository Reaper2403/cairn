package org.cairn.street.http

import android.content.Context
import fi.iki.elonen.NanoHTTPD
import org.cairn.street.L
import java.io.File

/** HTTP :8000 exactly as WATCH §8.4 (PHONE §4.5). */
class StreetHttp(
    private val ctx: Context,
    private val onClip: (id4: String, clipId: String, file: File) -> Unit,
    private val onHistory: (id4: String, lines: List<String>) -> Unit,
) : NanoHTTPD(8000) {
    val clipsDir = File(ctx.filesDir, "clips").apply { mkdirs() }
    val historyDir = File(ctx.filesDir, "history").apply { mkdirs() }
    private val clipRx = Regex("^/api/watch/([0-9A-Fa-f]{2,8})/clip$")
    private val histRx = Regex("^/api/watch/([0-9A-Fa-f]{2,8})/history$")
    private val getClipRx = Regex("^/api/clips/([A-Za-z0-9_-]+)\\.wav$")
    private val phraseRx = Regex("^/api/phrases/([a-z]{2})/([A-Z_]+)\\.wav$")

    private fun body(s: IHTTPSession): ByteArray {
        val len = s.headers["content-length"]?.toIntOrNull() ?: 0
        val out = ByteArray(len); var off = 0
        while (off < len) { val n = s.inputStream.read(out, off, len - off); if (n < 0) break; off += n }
        return out.copyOf(off)
    }
    private fun json(s: String) = newFixedLengthResponse(Response.Status.OK, "application/json", s)

    /** The watch fetched a rescuer clip (= PLAYURL delivered). */
    var onClipFetched: (String) -> Unit = {}

    override fun serve(s: IHTTPSession): Response = try {
        val uri = s.uri
        L.i("http ${s.method} $uri")
        when {
            s.method == Method.POST && clipRx.matches(uri) -> {
                val id4 = clipRx.find(uri)!!.groupValues[1].uppercase()
                val clipId = "$id4-${System.currentTimeMillis() / 1000}"
                val f = File(clipsDir, "$clipId.wav"); f.writeBytes(body(s))
                onClip(id4, clipId, f)
                json("{\"clip_id\":\"$clipId\"}")
            }
            s.method == Method.POST && histRx.matches(uri) -> {
                val id4 = histRx.find(uri)!!.groupValues[1].uppercase()
                val text = String(body(s))
                val lines = text.lines().filter { it.isNotBlank() }
                File(historyDir, "$id4-${System.currentTimeMillis() / 1000}.ndjson").writeText(text)
                onHistory(id4, lines)
                json("{\"n\":${lines.size}}")
            }
            s.method == Method.GET && getClipRx.matches(uri) -> {
                val f = File(clipsDir, getClipRx.find(uri)!!.groupValues[1] + ".wav")
                onClipFetched(getClipRx.find(uri)!!.groupValues[1])
                if (f.exists()) newFixedLengthResponse(Response.Status.OK, "audio/wav", f.inputStream(), f.length())
                else newFixedLengthResponse(Response.Status.NOT_FOUND, "text/plain", "no clip")
            }
            s.method == Method.GET && phraseRx.matches(uri) -> {
                val (lang, id) = phraseRx.find(uri)!!.destructured
                try {
                    val bytes = ctx.assets.open("phrases/$lang/$id.wav").use { it.readBytes() }
                    newFixedLengthResponse(Response.Status.OK, "audio/wav", bytes.inputStream(), bytes.size.toLong())
                } catch (e: Exception) { newFixedLengthResponse(Response.Status.NOT_FOUND, "text/plain", "no phrase") }
            }
            s.method == Method.GET && uri == "/" -> newFixedLengthResponse("CAIRN street node P1")
            else -> newFixedLengthResponse(Response.Status.NOT_FOUND, "text/plain", "not found")
        }
    } catch (e: Exception) {
        L.w("http", e); newFixedLengthResponse(Response.Status.INTERNAL_ERROR, "text/plain", e.message ?: "error")
    }

    fun phraseLangs(): List<String> = runCatching { ctx.assets.list("phrases")!!.filter { (ctx.assets.list("phrases/$it")?.size ?: 0) > 0 } }.getOrDefault(emptyList())
}
