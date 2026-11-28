package org.cairn.street.ble

/**
 * Phone-side RSSI → band + trend (WATCH §6.5 rules, PHONE §11b thresholds).
 * Feed one sample per beacon; time is passed in so it is testable.
 */
class ProximityTracker(var txPower1m: Int = -59) {
    private val window = ArrayDeque<Int>()              // last 7 raw samples
    private val smoothed = ArrayDeque<Pair<Long, Int>>() // (t_ms, median) for 10 s
    var band = "unknown"; private set
    var trend = 0; private set
    var smoothedRssi: Int? = null; private set
    var lastRaw: Int? = null; private set
    private var candidate: String? = null
    private var candidateSince = 0L
    private var lastSampleMs = 0L

    fun add(rssi: Int, nowMs: Long) {
        lastRaw = rssi; lastSampleMs = nowMs
        window.addLast(rssi); if (window.size > 7) window.removeFirst()
        val med = window.sorted()[window.size / 2]
        smoothedRssi = med
        smoothed.addLast(nowMs to med)
        while (smoothed.isNotEmpty() && nowMs - smoothed.first().first > 10_000) smoothed.removeFirst()
        // trend: mean(last 5 s) − mean(5 s before), dead-band 3 dB
        val recent = smoothed.filter { nowMs - it.first <= 5_000 }.map { it.second }
        val before = smoothed.filter { nowMs - it.first > 5_000 }.map { it.second }
        trend = if (recent.isEmpty() || before.isEmpty()) 0 else {
            val d = recent.average() - before.average()
            if (d > 3) 1 else if (d < -3) -1 else 0
        }
        val target = rawBand(med)
        // first reading: never jump straight to very_close (WATCH §6.5 safety: needs 5 s hold)
        if (band == "unknown") { band = if (target == "very_close") "near" else target; candidate = if (target == "very_close") target else null; candidateSince = nowMs; return }
        if (target == band) { candidate = null; return }
        if (candidate != target) { candidate = target; candidateSince = nowMs }
        if (nowMs - candidateSince >= 5_000) { band = target; candidate = null }
    }

    /** Call periodically; no reading for 10 s → unknown. */
    fun tick(nowMs: Long) {
        if (lastSampleMs != 0L && nowMs - lastSampleMs > 10_000) { band = "unknown"; trend = 0 }
    }

    fun rawBand(rssi: Int): String {
        val d = txPower1m - (-59)
        return when { rssi >= -60 + d -> "very_close"; rssi >= -75 + d -> "near"; else -> "in_range" }
    }

    /** 1–4 bars for the card. */
    fun bars(): Int = when (val r = smoothedRssi) { null -> 0; else -> when { r >= -60 -> 4; r >= -70 -> 3; r >= -80 -> 2; else -> 1 } }
}
