package org.cairn.street.model

import kotlinx.serialization.json.*

/** Lenient view over a cairn.watch.v1 snapshot (PHONE §4.3). Keeps the raw JSON; null/missing allowed everywhere. */
class Snapshot(val raw: JsonObject) {
    private fun obj(k: String) = raw[k] as? JsonObject
    private fun JsonObject?.str(k: String) = (this?.get(k) as? JsonPrimitive)?.takeIf { it !is JsonNull }?.contentOrNull
    private fun JsonObject?.int(k: String) = (this?.get(k) as? JsonPrimitive)?.takeIf { it !is JsonNull }?.doubleOrNull?.toInt()
    private fun JsonObject?.bool(k: String) = (this?.get(k) as? JsonPrimitive)?.takeIf { it !is JsonNull }?.booleanOrNull

    val deviceId get() = raw.str("device_id")
    val seq get() = raw.int("seq")
    val mode get() = raw.str("mode")
    val bodyState get() = obj("body_state").str("label")
    val gesture get() = obj("gesture").str("label")
    val audioClass get() = obj("audio_class").str("label")
    val hrBpm get() = obj("vitals").int("hr_bpm")
    val hrTrend get() = obj("vitals").int("hr_trend")
    val stillS get() = obj("motion").int("still_s")
    val fallRecent get() = obj("motion").bool("fall_recent")
    val proxBand get() = obj("proximity").str("band")
    val screen get() = obj("interaction").str("screen")
    val sosActive get() = obj("interaction").bool("sos_active")
    val lastAnswer get() = obj("interaction").str("last_answer")
    val lastAnswerMode get() = obj("interaction").str("last_answer_mode")
    val lastQuestionId get() = obj("interaction").str("last_question_id")
    val missedCheckins get() = obj("interaction").int("missed_checkins")
    val lang get() = obj("interaction").str("lang")
    val batteryPct get() = obj("device").int("battery_pct")
    val fw get() = obj("device").str("fw")

    companion object {
        private val json = Json { ignoreUnknownKeys = true; isLenient = true }
        fun parse(text: String): Snapshot? = try {
            (json.parseToJsonElement(text) as? JsonObject)?.let { Snapshot(it) }
        } catch (e: Exception) { null }
    }
}
