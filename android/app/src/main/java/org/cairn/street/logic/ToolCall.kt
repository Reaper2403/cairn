package org.cairn.street.logic

import kotlinx.serialization.json.*

/** Coordinator tool call, exactly MODELS Model A / tools.json shape: {"name":..,"arguments":{..}}. */
data class ToolCall(val name: String, val arguments: JsonObject) {
    fun str(k: String) = (arguments[k] as? JsonPrimitive)?.contentOrNull
    fun int(k: String) = (arguments[k] as? JsonPrimitive)?.intOrNull
    fun toJson() = buildJsonObject { put("name", name); put("arguments", arguments) }

    companion object {
        fun fromJson(e: JsonElement): ToolCall? {
            val o = e as? JsonObject ?: return null
            val name = (o["name"] as? JsonPrimitive)?.contentOrNull ?: return null
            val args = when (val a = o["arguments"]) {
                is JsonObject -> a
                is JsonPrimitive -> runCatching { Json.parseToJsonElement(a.content).jsonObject }.getOrNull() ?: JsonObject(emptyMap())
                else -> JsonObject(emptyMap())
            }
            return ToolCall(name, args)
        }
        fun updateCase(id: String, priority: Int, reason: String? = null, fields: JsonObject? = null) =
            ToolCall("update_case", buildJsonObject { put("id", id); put("priority", priority); reason?.let { put("reason", it.take(90)) }; fields?.let { put("fields", it) } })
        fun requestHuman(id: String, reason: String) = ToolCall("request_human", buildJsonObject { put("id", id); put("reason", reason.take(90)) })
        fun playPhrase(id: String, phrase: String, lang: String) = ToolCall("play_phrase", buildJsonObject { put("id", id); put("phrase_id", phrase); put("lang", lang) })
        fun askVictim(id: String, q: String) = ToolCall("ask_victim", buildJsonObject { put("id", id); put("question_id", q) })
        fun setCheckin(id: String, minutes: Int) = ToolCall("set_checkin", buildJsonObject { put("id", id); put("minutes", minutes) })
        /** Fixed order from the Coordinator dataset (distil/coordinator/use-case.md), at most one call per tool. */
        val ORDER = listOf("update_case", "request_human", "play_phrase", "ask_victim", "set_checkin", "brief_team", "merge_reports", "resume_autopilot")
    }
}
