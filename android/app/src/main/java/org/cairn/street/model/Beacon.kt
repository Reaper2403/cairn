package org.cairn.street.model

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Beacon v1 (PHONE §4.1 / WATCH §7). Bytes are Android's manufacturer data, i.e. AFTER the 0xFFFF company id. */
data class BeaconV1(
    val deviceId: Long,
    val id4: String,
    val seq: Int,
    val mode: String,
    val bodyState: String,
    val bodyConf: Int,
    val hrBpm: Int?,
    val hrTrend: Int,
    val stillMin: Int,
    val flags: Int,
    val motionLevel: Int,
    val sosCount: Int,
    val batteryPct: Int?,
    val lastAnswer: String,
    val missedCheckins: Int,
    val txPower1m: Int,
) {
    val vad get() = flags and 0x01 != 0
    val sosActive get() = flags and 0x02 != 0
    val fallRecent get() = flags and 0x04 != 0
    val answeredRecent get() = flags and 0x08 != 0
    val lowBattery get() = flags and 0x10 != 0
    val hrExternal get() = flags and 0x20 != 0
    val needsAttention get() = flags and 0x40 != 0

    /** The part of the payload whose change means "send immediately" (PHONE §5 beacon rate rule). */
    fun significantKey() = listOf(mode, bodyState, flags, lastAnswer)

    fun toJson(rssi: Int, seenTs: Long): JsonObject = buildJsonObject {
        put("device_id", "%08X".format(deviceId)); put("id4", id4); put("seq", seq); put("mode", mode)
        put("body_state", bodyState); put("body_conf", bodyConf / 100.0)
        put("hr_bpm", hrBpm); put("hr_trend", hrTrend); put("still_min", stillMin); put("flags", flags)
        put("vad", vad); put("sos_active", sosActive); put("fall_recent", fallRecent)
        put("answered_recent", answeredRecent); put("low_battery", lowBattery); put("hr_external", hrExternal)
        put("needs_attention", needsAttention); put("motion_level", motionLevel); put("sos_count", sosCount)
        put("battery_pct", batteryPct); put("last_answer", lastAnswer); put("missed_checkins", missedCheckins)
        put("tx_power_1m", txPower1m); put("rssi", rssi); put("seen_ts", seenTs)
    }

    companion object {
        val MODES = listOf("DORMANT", "RESCUE", "LINKED")
        val BODY = listOf("ok", "moving", "still_long", "fall", "impact", "shaking", "sos")
        val ANSWERS = listOf("none", "yes", "no", "unclear")

        /** Returns null for wrong magic/version/length (caller counts those in diagnostics). */
        fun decode(b: ByteArray): BeaconV1? {
            if (b.size < 20 || (b[0].toInt() and 0xFF) != 0x43 || b[1].toInt() != 1) return null
            fun u(i: Int) = b[i].toInt() and 0xFF
            val id = u(2).toLong() or (u(3).toLong() shl 8) or (u(4).toLong() shl 16) or (u(5).toLong() shl 24)
            return BeaconV1(
                deviceId = id, id4 = "%04X".format(id and 0xFFFF), seq = u(6),
                mode = MODES.getOrElse(u(7)) { "UNKNOWN" }, bodyState = BODY.getOrElse(u(8)) { "unknown" },
                bodyConf = u(9), hrBpm = u(10).takeIf { it != 0 }, hrTrend = b[11].toInt(),
                stillMin = u(12), flags = u(13), motionLevel = u(14), sosCount = u(15),
                batteryPct = u(16).takeIf { it != 255 }, lastAnswer = ANSWERS.getOrElse(u(17)) { "none" },
                missedCheckins = u(18), txPower1m = b[19].toInt(),
            )
        }

        fun hex(s: String): ByteArray = s.replace(" ", "").chunked(2).map { it.toInt(16).toByte() }.toByteArray()
    }
}

/** What the scanner classifies an advert as. */
sealed class Advert {
    data class V1(val beacon: BeaconV1) : Advert()
    data class Dormant(val id4: String) : Advert()
    data class Legacy(val id: String) : Advert()
    data class OtherCairn(val name: String?) : Advert()

    companion object {
        const val LEGACY_NAME = "Lifeline-17"
        fun classify(name: String?, mfg: ByteArray?): Advert? {
            mfg?.let { BeaconV1.decode(it)?.let { b -> return V1(b) } }
            if (name == null) return if (mfg != null && mfg.size >= 2 && mfg[0] == 0x43.toByte()) OtherCairn(null) else null
            if (name == LEGACY_NAME) return Legacy("17")
            if (name.startsWith("CAIRN-D") && name.length == 11) return Dormant(name.substring(7))
            if (name.startsWith("CAIRN-")) return OtherCairn(name)
            return null
        }
    }
}
