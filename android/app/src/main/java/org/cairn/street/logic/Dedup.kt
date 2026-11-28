package org.cairn.street.logic

/** GATT + UDP both deliver: dedup snapshots by (id4, seq), events by (id4, line) within 1 s (PHONE §4.5). */
class LineDedup {
    private val snaps = HashMap<String, Int>()
    private val evts = HashMap<String, Long>()

    fun snapshotIsNew(id4: String, seq: Int?): Boolean {
        if (seq == null) return true
        if (snaps[id4] == seq) return false
        snaps[id4] = seq; return true
    }

    fun eventIsNew(id4: String, line: String, nowMs: Long): Boolean {
        val k = "$id4|$line"
        val t = evts[k]
        if (t != null && nowMs - t < 1000) return false
        evts[k] = nowMs
        if (evts.size > 500) evts.entries.removeIf { nowMs - it.value > 5000 }
        return true
    }
}
