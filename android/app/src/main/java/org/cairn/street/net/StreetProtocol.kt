package org.cairn.street.net

import kotlinx.serialization.json.*
import java.util.UUID

/** cairn.street.v1 envelope (PHONE §5). */
data class Envelope(val type: String, val id: String, val ts: Long, val node: String, val seq: Long?, val payload: JsonObject) {
    fun toJson(): String = buildJsonObject {
        put("schema", SCHEMA); put("type", type); put("id", id); put("ts", ts); put("node", node)
        seq?.let { put("seq", it) }; put("payload", payload)
    }.toString()

    companion object {
        const val SCHEMA = "cairn.street.v1"
        fun new(type: String, payload: JsonObject, node: String = "P1", nowMs: Long = System.currentTimeMillis()) =
            Envelope(type, UUID.randomUUID().toString(), nowMs, node, null, payload)
        fun parse(text: String): Envelope? = try {
            val o = Json.parseToJsonElement(text).jsonObject
            if ((o["schema"] as? JsonPrimitive)?.contentOrNull != SCHEMA) null else Envelope(
                o["type"]!!.jsonPrimitive.content, o["id"]!!.jsonPrimitive.content,
                o["ts"]?.jsonPrimitive?.longOrNull ?: 0, o["node"]?.jsonPrimitive?.contentOrNull ?: "",
                o["seq"]?.jsonPrimitive?.longOrNull, o["payload"] as? JsonObject ?: JsonObject(emptyMap()))
        } catch (e: Exception) { null }
        fun ack(id: String, node: String = "P1") = new("ack", buildJsonObject { put("id", id) }, node)
    }
}

/** Receiver side: process in seq order, buffer gaps ≤ 5 s, de-dup by id. */
class SeqReorder(private val gapMs: Long = 5_000) {
    private var next = 1L
    private val pending = sortedMapOf<Long, Envelope>()
    private var gapSince: Long? = null
    private val seen = LinkedHashSet<String>()

    @Synchronized fun reset() { next = -1; pending.clear(); gapSince = null }

    /** Returns messages ready to process, in order. Duplicates (by id) are dropped. */
    @Synchronized fun offer(e: Envelope, nowMs: Long): List<Envelope> {
        if (!seen.add(e.id)) return emptyList()
        if (seen.size > 2000) seen.remove(seen.first())
        val s = e.seq ?: return listOf(e)
        if (next < 0) next = s   // first frame on a connection sets the base (CC may not start at 1)
        if (e.type == "hello_ack" || e.type == "hello") { /* new connection numbering */ }
        if (s < next) return listOf(e) // late/duplicate seq with new id: still process (at-least-once)
        pending[s] = e
        return drain(nowMs)
    }

    @Synchronized fun drain(nowMs: Long): List<Envelope> {
        val out = mutableListOf<Envelope>()
        while (true) {
            val h = pending[next]
            if (h != null) { pending.remove(next); out += h; next++; gapSince = null; continue }
            if (pending.isEmpty()) { gapSince = null; break }
            if (gapSince == null) gapSince = nowMs
            if (nowMs - gapSince!! >= gapMs) { next = pending.firstKey(); gapSince = null; continue } // skip gap
            break
        }
        return out
    }
}

/** Outbox item policy (PHONE §5): latest-only types, cap with priority drop. Pure, Room stores the rows. */
object OutboxPolicy {
    const val CAP = 1000
    val LATEST_ONLY = setOf("beacon", "snapshot")
    val NEVER_DROP = setOf("report", "facts", "task_ack")

    data class Item(val id: String, val type: String, val createdMs: Long, val evtName: String?)

    /** Which ids to evict so that `items` fits under CAP after adding one more. */
    fun evictions(items: List<Item>): List<String> {
        val over = items.size + 1 - CAP
        if (over <= 0) return emptyList()
        val sorted = items.sortedBy { it.createdMs }
        val first = sorted.filter { it.type == "watch_event" && it.evtName in setOf("screen", "prox") }
        val rest = sorted.filter { it !in first && it.type !in NEVER_DROP }
        return (first + rest).take(over).map { it.id }
    }

    fun backoffMs(attempt: Int): Long = minOf(30_000L, 1000L shl minOf(attempt, 5))
}
