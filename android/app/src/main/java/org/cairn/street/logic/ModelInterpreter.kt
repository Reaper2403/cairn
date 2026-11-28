package org.cairn.street.logic

import kotlinx.serialization.json.*
import org.cairn.street.L

/** JNI to llama.cpp (src/main/cpp/cairn_llama.cpp). */
object LlamaBridge {
    val available: Boolean = runCatching { System.loadLibrary("cairn_llama") }.isSuccess
    external fun nativeLoad(path: String, prefix: String, nCtx: Int, nThreads: Int): Long
    external fun nativeGenerate(handle: Long, suffix: String, maxTokens: Int, temp: Float, seed: Int): String
    external fun nativeFree(handle: Long)
}

/** Qwen chat format with thinking off, exactly as the model's chat template renders it. */
object QwenChat {
    fun prefix(system: String) = "<|im_start|>system\n$system<|im_end|>\n"
    fun suffix(user: String) = "<|im_start|>user\n$user<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
}

/**
 * S12: the distilled Interpreter (Qwen3.5-0.8B fine-tune, GGUF) behind the same [Interpreter] interface.
 * Output is validated against the frozen enums; anything invalid falls back to [RuleInterpreter].
 * Call from a background thread.
 */
class ModelInterpreter(
    private val handle: Long,
    private val version: String,
    private val fallback: Interpreter = RuleInterpreter,
    private val temp: Float = 0f,   // greedy: matches the laptop bench that scored the model (temperature 0, max 400 tokens)
) : Interpreter {
    @Volatile var lastLatencyMs = 0L; private set

    private fun run(input: JsonObject): JsonObject? {
        val t0 = System.currentTimeMillis()
        val raw = LlamaBridge.nativeGenerate(handle, QwenChat.suffix(input.toString()), 400, temp, 42)
        lastLatencyMs = System.currentTimeMillis() - t0
        L.i("model ${lastLatencyMs} ms: ${raw.take(300)}")
        return Parse.firstJsonObject(raw)
    }

    override fun victim(asked: String?, transcript: String, langHint: String?): VictimFacts {
        val o = run(buildJsonObject { put("asked", asked); put("speaker", "victim"); put("transcript", transcript); put("lang_hint", langHint) })
        return o?.let { Parse.victim(it, version) } ?: fallback.victim(asked, transcript, langHint).also { L.w("model output invalid, rule fallback") }
    }

    override fun rescuer(transcript: String): RescuerReport {
        val o = run(buildJsonObject { put("speaker", "rescuer"); put("transcript", transcript) })
        return o?.let { Parse.rescuer(it, version) }?.let { r -> if (r.mentions_watch == null) Parse.watchId(transcript)?.let { id -> L.i("watch id post-filled by regex: $id"); r.copy(mentions_watch = id) } ?: r else r } ?: fallback.rescuer(transcript).also { L.w("model output invalid, rule fallback") }
    }
}

/** Pure parsing/validation of model output (unit-tested). Returns null on any enum/shape violation. */
object Parse {
    private val INJ = setOf("head", "leg", "arm", "bleeding", "breathing", "other")
    private val HAZ = setOf("water", "fire", "gas", "structural", "electrical", "other")
    private val NEEDS = setOf("medical", "cutting_tools", "boat", "lifting", "more_people", "other")

    /** Post-fill when the model misses an explicit id: "#7A1C", "watch 7a1c", "Uhr 4DD0". */
    fun watchId(t: String): String? = Regex("(?i)(?:#|watch\\s+|uhr\\s+)([0-9A-F]{4})\\b").find(t)?.groupValues?.get(1)?.uppercase()

    fun firstJsonObject(raw: String): JsonObject? {
        val s = raw.substringAfter("</think>", raw).trim()
        val a = s.indexOf('{'); val b = s.lastIndexOf('}')
        if (a < 0 || b <= a) return null
        return runCatching { Json.parseToJsonElement(s.substring(a, b + 1)).jsonObject }.getOrNull()
    }

    private fun JsonObject.str(k: String) = (this[k] as? JsonPrimitive)?.takeIf { it !is JsonNull && it.isString }?.content
    private fun JsonObject.list(k: String) = (this[k] as? JsonArray)?.map { (it as? JsonPrimitive)?.content ?: return null }
    private fun JsonObject.int(k: String) = (this[k] as? JsonPrimitive)?.intOrNull
    private fun JsonObject.bool(k: String) = (this[k] as? JsonPrimitive)?.booleanOrNull
    private fun <T> T?.inSet(s: Set<T>) = this?.takeIf { it in s }

    fun victim(o: JsonObject, version: String): VictimFacts? {
        val injury = o.list("injury") ?: return null
        if (!injury.all { it in INJ }) return null
        return VictimFacts(
            answer = o.str("answer").inSet(setOf("yes", "no", "unclear")) ?: return null,
            trapped = o.str("trapped").inSet(setOf("yes", "no", "unknown")) ?: return null,
            injury = injury,
            others_present = o.int("others_present")?.takeIf { it >= 0 } ?: return null,
            conscious = o.str("conscious").inSet(setOf("yes", "no", "unknown")) ?: return null,
            distress = o.str("distress").inSet(setOf("low", "med", "high")) ?: return null,
            lang = o.str("lang").inSet(setOf("de", "en", "ar", "other")) ?: return null,
            needs_human = o.bool("needs_human") ?: return null,
            source = "model", model_version = version,
        )
    }

    fun rescuer(o: JsonObject, version: String): RescuerReport? {
        val conscious = o.list("conscious") ?: return null
        val injury = o.list("injury") ?: return null
        val hazards = o.list("hazards") ?: return null
        val needs = o.list("needs") ?: return null
        if (!conscious.all { it in setOf("yes", "no", "unknown") } || !injury.all { it in INJ } || !hazards.all { it in HAZ } || !needs.all { it in NEEDS }) return null
        val watch = o.str("mentions_watch")?.takeIf { Regex("^[0-9A-F]{4}$").matches(it) }
        if (o["mentions_watch"] !is JsonNull && o["mentions_watch"] != null && watch == null) return null
        return RescuerReport(
            people = o.int("people")?.takeIf { it >= 0 } ?: return null,
            location_text = o.str("location_text"),
            conscious = conscious, injury = injury, hazards = hazards, needs = needs,
            urgency = o.str("urgency").inSet(setOf("low", "med", "high")) ?: return null,
            mentions_watch = watch,
            needs_human = o.bool("needs_human") ?: return null,
            source = "model", model_version = version,
        )
    }
}
