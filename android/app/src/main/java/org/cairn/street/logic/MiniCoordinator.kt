package org.cairn.street.logic

/** Input view of one case for the mini-coordinator (PHONE §7.3). Pure data so it is unit-testable. */
data class CaseInput(
    val id: String,
    val lang: String?,                // snapshot lang, null → en
    val linked: Boolean,
    val sosActive: Boolean,
    val needsAttention: Boolean,
    val fallRecent: Boolean,
    val hrBpm: Int?,
    val hrTrend: Int?,
    val stillLong: Boolean,
    val missedCheckins: Int,
    val contacted: Boolean,           // any answer since SOS began
    val lastAskQid: String?,
    val lastAskTs: Long?,             // seconds
    val lastAskAnswer: String?,       // yes/no/unclear/null(none)
    val lastSaveEnergyTs: Long?,
    val facts: VictimFacts?,
    val autopilot: Boolean = true,
)

sealed class CoordEvent {
    data class Answer(val qid: String, val answer: String, val mode: String) : CoordEvent()
    data class Facts(val facts: VictimFacts) : CoordEvent()
    object Beacon : CoordEvent()
    object Snapshot : CoordEvent()
    object Tick : CoordEvent()
    data class Other(val name: String) : CoordEvent()
}

/** Same signature the S13 2B model will implement. */
interface Coordinator {
    val source: String
    fun decide(event: CoordEvent, case: CaseInput, nowS: Long): List<ToolCall>
}

object RuleCoordinator : Coordinator {
    override val source = "rule"
    const val NO_ANSWER_S = 180L
    const val SAVE_ENERGY_S = 300L

    override fun decide(event: CoordEvent, case: CaseInput, nowS: Long): List<ToolCall> {
        val id = case.id; val lang = case.lang?.takeIf { it in setOf("en", "de", "ar") } ?: "en"
        val out = mutableListOf<ToolCall>()
        // Row 1: SOS / needs_attention, not yet linked
        if ((case.sosActive || case.needsAttention) && !case.linked) {
            out += ToolCall.updateCase(id, 1, "SOS, not yet contacted")
            out += ToolCall.requestHuman(id, "SOS, not yet contacted")
        }
        // Row 2: linked, no answer 3 min after last ASK
        val askOpen = case.lastAskTs != null && case.lastAskAnswer == null
        if (case.linked && askOpen && nowS - case.lastAskTs!! >= NO_ANSWER_S) {
            if (case.lastAskQid == "MOVE_IF_HEAR") {
                out += ToolCall.setCheckin(id, 1); out += ToolCall.requestHuman(id, "not responding")
            } else out += ToolCall.askVictim(id, "MOVE_IF_HEAR")
        }
        if (event is CoordEvent.Answer && event.qid == "MOVE_IF_HEAR" && event.answer != "yes") {
            out += ToolCall.setCheckin(id, 1); out += ToolCall.requestHuman(id, "not responding")
        }
        // Row 3: trapped = yes
        if (event is CoordEvent.Answer && event.qid == "ARE_YOU_TRAPPED" && event.answer == "yes") {
            out += ToolCall.updateCase(id, 1, "trapped", kotlinx.serialization.json.buildJsonObject {
                put("trapped", kotlinx.serialization.json.JsonPrimitive("yes")) })
            out += ToolCall.playPhrase(id, "HELP_COMING", lang)
            out += ToolCall.askVictim(id, "ARE_YOU_HURT")
        }
        // Row 4: vitals
        if ((case.hrTrend == 1 && (case.hrBpm ?: 0) > 110) || case.fallRecent) out += ToolCall.updateCase(id, 1, "vitals")
        // Row 5: facts needs_human
        val f = (event as? CoordEvent.Facts)?.facts ?: case.facts
        if (f?.needs_human == true) out += ToolCall.requestHuman(id, "Interpreter: needs a human (${f.answer})")
        // Row 6: otherwise linked and calm
        if (out.isEmpty() && case.linked && !case.sosActive && !case.needsAttention && !askOpen &&
            (case.lastSaveEnergyTs == null || nowS - case.lastSaveEnergyTs >= SAVE_ENERGY_S)) {
            out += ToolCall.playPhrase(id, "SAVE_ENERGY", lang); out += ToolCall.setCheckin(id, 5)
        }
        if (!case.autopilot) out.removeAll { it.name in setOf("play_phrase", "ask_victim", "set_checkin") }
        return combine(out)
    }

    /** First call per tool name in table order, most urgent priority wins, sorted to the dataset order. */
    fun combine(calls: List<ToolCall>): List<ToolCall> {
        val byName = LinkedHashMap<String, ToolCall>()
        for (c in calls) {
            val prev = byName[c.name]
            if (prev == null) byName[c.name] = c
            else if (c.name == "update_case" && (c.int("priority") ?: 3) < (prev.int("priority") ?: 3)) byName[c.name] = c
        }
        return byName.values.sortedBy { ToolCall.ORDER.indexOf(it.name).let { i -> if (i < 0) 99 else i } }
    }

    /** Local priority (PHONE §7.3). */
    fun priority(c: CaseInput): Int = when {
        c.sosActive || c.needsAttention || c.fallRecent || c.missedCheckins >= 2 -> 1
        c.stillLong || c.lastAskAnswer == "unclear" || (c.lastAskTs != null && c.lastAskAnswer == null) -> 2
        else -> 3
    }
}
