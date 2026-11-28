package org.cairn.street.net

import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.serialization.json.*
import okhttp3.*
import org.cairn.street.L
import org.cairn.street.db.OutboxDao
import org.cairn.street.db.OutboxRow
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit

data class CmdState(val connected: Boolean = false, val peer: String? = null, val queued: Int = 0,
                    val lastError: String? = null, val syncedAt: Long = 0, val syncedN: Int = 0)

/**
 * cairn.street.v1 client (PHONE §5): envelope, per-connection seq, ack both ways, Room outbox with
 * exponential backoff, latest-only beacon/snapshot, receive-side reorder + dedup.
 */
class CmdLink(private val scope: CoroutineScope, private val dao: OutboxDao, private val onMessage: (Envelope) -> Unit) {
    val state = MutableStateFlow(CmdState())
    private val client = OkHttpClient.Builder().pingInterval(10, TimeUnit.SECONDS).connectTimeout(5, TimeUnit.SECONDS).build()
    @Volatile private var ws: WebSocket? = null
    @Volatile private var open = false
    private var seq = 0L
    private val reorder = SeqReorder()
    private val latest = ConcurrentHashMap<String, Envelope>()           // "beacon|4DD0" → newest
    private val inflight = ConcurrentHashMap<String, Pair<Long, Int>>()  // id → (nextRetryMs, attempts)
    private var host: String? = null
    private var loop: Job? = null
    private val sendLock = Any()

    fun start(ccHost: String?) {
        host = ccHost?.takeIf { it.isNotBlank() }
        loop?.cancel()
        loop = scope.launch(Dispatchers.IO) {
            var attempt = 0
            while (isActive) {
                val h = host
                if (h == null) { state.value = state.value.copy(connected = false, peer = null, lastError = "no host set"); refreshCount(); delay(2000); continue }
                if (!open) {
                    connect(h)
                    delay(OutboxPolicy.backoffMs(attempt))
                    if (!open) { attempt++; refreshCount(); continue }
                }
                attempt = 0
                pump()
                reorder.drain(System.currentTimeMillis()).forEach(::dispatch)
                delay(500)
            }
        }
    }

    private fun connect(h: String) {
        ws?.cancel()   // never keep two sockets: the CC binds P1 to the newest one
        val hostPort = if (':' in h) h else "$h:8001"
        val req = Request.Builder().url("ws://$hostPort/ws/street/P1").build()
        ws = client.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(w: WebSocket, response: Response) {
                if (w !== ws) { w.cancel(); return }
                L.i("cmd ws open $hostPort")
                synchronized(sendLock) { seq = 0 }
                reorder.reset(); inflight.clear(); open = true
                scope.launch(Dispatchers.IO) {
                    val n = dao.count()
                    sendRaw(Envelope.new("hello", buildJsonObject { put("app", "cairn-street"); put("version", "0.1.0"); put("outbox", n) }))
                    latest.values.forEach { sendRaw(it) }
                    state.value = state.value.copy(connected = true, peer = hostPort, lastError = null, syncedAt = System.currentTimeMillis(), syncedN = n)
                }
            }
            override fun onMessage(w: WebSocket, text: String) {
                if (w !== ws) { L.w("cmd frame on stale socket dropped (no ack) ${text.take(60)}"); return }
                val e = Envelope.parse(text) ?: return L.w("cmd bad msg ${text.take(80)}")
                if (e.type != "ack") L.i("cmd wire < ${e.type} seq=${e.seq} id=${e.id.take(8)}")
                if (e.type == "ack") {
                    val id = e.payload["id"]?.jsonPrimitive?.contentOrNull ?: return
                    inflight.remove(id); scope.launch(Dispatchers.IO) { dao.delete(id); refreshCount() }
                    // the CC numbers its acks too: let them fill their seq slot so later frames don't wait for the gap timeout
                    if (e.seq != null) reorder.offer(e, System.currentTimeMillis()).forEach(::dispatch)
                    return
                }
                sendRaw(Envelope.ack(e.id))
                reorder.offer(e, System.currentTimeMillis()).forEach(::dispatch)
            }
            override fun onClosed(w: WebSocket, code: Int, reason: String) { if (w === ws) down("closed $code") }
            override fun onFailure(w: WebSocket, t: Throwable, response: Response?) { if (w === ws) down(t.message ?: "failure") }
        })
    }

    private fun down(why: String) {
        if (open) L.i("cmd ws down: $why")
        open = false; ws = null
        state.value = state.value.copy(connected = false, lastError = why)
    }

    private fun dispatch(e: Envelope) = if (e.type == "ack") Unit else runCatching { onMessage(e) }.onFailure { L.w("cmd dispatch ${e.type}", it) }

    private fun sendRaw(e: Envelope): Boolean = synchronized(sendLock) {
        val w = ws ?: return false
        if (!open) return false
        if (e.type == "ack") return w.send(e.toJson())   // acks carry no seq: they are not processed in order
        seq++
        w.send(e.copy(seq = seq).toJson())
    }

    /** Send outbox rows that are not in flight or whose retry time has passed (oldest first). */
    private suspend fun pump() {
        val now = System.currentTimeMillis()
        for (r in dao.all()) {
            val f = inflight[r.id]
            if (f != null && now < f.first) continue
            val e = Envelope.parse(r.json) ?: run { dao.delete(r.id); null } ?: continue
            if (!sendRaw(e)) return
            val attempts = (f?.second ?: 0) + 1
            inflight[r.id] = (now + OutboxPolicy.backoffMs(attempts - 1)) to attempts
        }
    }

    private suspend fun refreshCount() { state.value = state.value.copy(queued = dao.count()) }

    /** Queue a message (PHONE §5 outbox rules). beacon/snapshot are latest-only and never stored. */
    fun send(type: String, payload: JsonObject, latestKey: String? = null): String {
        val e = Envelope.new(type, payload)
        if (type in OutboxPolicy.LATEST_ONLY) {
            latest["$type|${latestKey ?: ""}"] = e
            sendRaw(e)
            return e.id
        }
        scope.launch(Dispatchers.IO) {
            val rows = dao.all()
            val ev = OutboxPolicy.evictions(rows.map { OutboxPolicy.Item(it.id, it.type, it.createdMs, it.evtName) })
            if (ev.isNotEmpty()) dao.deleteAll(ev)
            val evtName = if (type == "watch_event") payload["name"]?.jsonPrimitive?.contentOrNull else null
            dao.put(OutboxRow(e.id, type, e.toJson(), e.ts, evtName))
            refreshCount()
            if (open && sendRaw(e)) inflight[e.id] = (System.currentTimeMillis() + 1000) to 1
        }
        return e.id
    }
}
