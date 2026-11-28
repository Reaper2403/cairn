package org.cairn.street

import kotlinx.serialization.json.JsonObject
import org.cairn.street.net.Envelope
import org.cairn.street.net.OutboxPolicy
import org.cairn.street.net.SeqReorder
import org.junit.Assert.*
import org.junit.Test

class StreetProtocolTest {
    private fun env(seq: Long, id: String = "id$seq") = Envelope("task", id, 0, "cc", seq, JsonObject(emptyMap()))

    @Test fun envelopeRoundTrip() {
        val e = Envelope.new("hello", JsonObject(emptyMap())).copy(seq = 1)
        val p = Envelope.parse(e.toJson())!!
        assertEquals(e, p)
        assertNull(Envelope.parse("""{"schema":"other","type":"x","id":"1"}"""))
    }

    @Test fun reorderBuffersGaps() {
        val r = SeqReorder()
        assertEquals(listOf(1L), r.offer(env(1), 0).map { it.seq })
        assertTrue(r.offer(env(3), 100).isEmpty())
        assertEquals(listOf(2L, 3L), r.offer(env(2), 200).map { it.seq })
        assertTrue(r.offer(env(2), 300).isEmpty()) // dup id
        assertTrue(r.offer(env(5), 400).isEmpty())
        assertTrue(r.drain(4000).isEmpty())
        assertEquals(listOf(5L), r.drain(5500).map { it.seq }) // gap skipped after 5 s
    }

    @Test fun outboxEviction() {
        val items = (0 until 1000).map { OutboxPolicy.Item("r$it", if (it < 3) "report" else if (it < 5) "watch_event" else "clip", it.toLong(), if (it < 5) "prox" else null) }
        val ev = OutboxPolicy.evictions(items)
        assertEquals(listOf("r3"), ev) // oldest prox watch_event, never a report
        assertEquals(emptyList<String>(), OutboxPolicy.evictions(items.take(10)))
        assertEquals(1000L, OutboxPolicy.backoffMs(0)); assertEquals(30_000L, OutboxPolicy.backoffMs(10))
    }
}
