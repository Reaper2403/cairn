package org.cairn.street.logic

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import org.cairn.street.model.BeaconV1
import org.cairn.street.model.Snapshot

data class TimelineItem(val tsMs: Long, val who: String, val text: String, val source: String) // who: CAIRN|Victim|You|System

enum class WatchKind { V1, LEGACY, DORMANT, REPORT }

/** One victim/watch as the UI sees it. Immutable; replaced on every change. */
data class Case(
    val id4: String,
    val kind: WatchKind = WatchKind.V1,
    val beacon: BeaconV1? = null,
    val rssi: Int? = null,
    val bars: Int = 0,
    val band: String = "unknown",
    val trend: Int = 0,
    val lastSeenMs: Long = 0,
    val lost: Boolean = false,
    /** CC closed this case while linked; cleared by a NEW SOS (off→on, higher sos count, watch reboot) or the CC reopening it. */
    val closedByCmd: Boolean = false,
    /** This rescuer took over the conversation: AI (CC + local rules) paused until "Give back to AI". */
    val takenOver: Boolean = false,
    /** Last rescuer voice note: null, "sending", "delivered", "failed". */
    val voiceState: String? = null,
    val voiceReason: String? = null,
    val closedSosCount: Int = 0,
    val closedSosOn: Boolean = false,
    val closedBeaconSeq: Int = 0,
    val snapshot: Snapshot? = null,
    val gattLinked: Boolean = false,
    val gattState: String = "idle",              // idle|connecting|linked|failed
    val udpIp: String? = null,
    val udpLastMs: Long = 0,
    val wifiIp: String? = null,
    val info: String? = null,
    val facts: VictimFacts? = null,
    val factsLatencyMs: Long? = null,
    val lastClip: String? = null,               // newest victim voice clip (file path)
    val lastClipS: Double? = null,           // on-device Interpreter time (UI only, not sent)
    val factsOverride: Map<String, String> = emptyMap(),
    val timeline: List<TimelineItem> = emptyList(),
    val priority: Int = 3,
    val reason: String = "",
    val reasonSource: String = "rule",           // rule | coordinator
    val needsHuman: Boolean = false,
    val needsHumanReason: String? = null,
    val needsHumanSource: String = "rule",
    val autopilot: Boolean = true,
    val nextQuestion: String? = null,
    val lastAskQid: String? = null,
    val lastAskTs: Long? = null,
    val lastAskAnswer: String? = null,
    val contacted: Boolean = false,
    val checkinDueS: Long? = null,
    val checkinFlag: Boolean = false,
    val lastSaveEnergyTs: Long? = null,
    val mutedUntilMs: Long = 0,
    val fromReport: Boolean = false,
    val veryCloseSinceMs: Long? = null,
) {
    fun udpLinked(nowMs: Long = System.currentTimeMillis()) = udpIp != null && nowMs - udpLastMs < 15_000
    fun linked(nowMs: Long = System.currentTimeMillis()) = gattLinked || udpLinked(nowMs)
    val lang: String? get() = snapshot?.lang
    val missedCheckins get() = snapshot?.missedCheckins ?: beacon?.missedCheckins ?: 0
    val sosActive get() = snapshot?.sosActive ?: beacon?.sosActive ?: false
    val hrBpm get() = snapshot?.hrBpm ?: beacon?.hrBpm
    val hrTrend get() = snapshot?.hrTrend ?: beacon?.hrTrend
    val stillS get() = snapshot?.stillS ?: beacon?.stillMin?.times(60)
    val battery get() = snapshot?.batteryPct ?: beacon?.batteryPct

    fun toInput(nowMs: Long = System.currentTimeMillis()) = CaseInput(
        id = id4, lang = lang, linked = linked(nowMs), sosActive = sosActive,
        needsAttention = beacon?.needsAttention ?: false,
        fallRecent = snapshot?.fallRecent ?: beacon?.fallRecent ?: false,
        hrBpm = hrBpm, hrTrend = hrTrend,
        stillLong = (snapshot?.bodyState ?: beacon?.bodyState) == "still_long",
        missedCheckins = missedCheckins, contacted = contacted, lastAskQid = lastAskQid, lastAskTs = lastAskTs,
        lastAskAnswer = lastAskAnswer, lastSaveEnergyTs = lastSaveEnergyTs, facts = facts, autopilot = autopilot)

    fun withEvent(who: String, text: String, source: String, nowMs: Long = System.currentTimeMillis()) =
        copy(timeline = (timeline + TimelineItem(nowMs, who, text, source)).takeLast(100))
}

data class Task(val taskId: String, val team: String, val watch: String?, val brief: String, val priority: Int,
                val source: String, val state: String = "new",  // new|accepted|declined|done
                val caseId: String? = null,                      // the id the CC/HQ dashboards show (case_id, else watch)
                val viaHq: Boolean = false,
                val simulated: Boolean = false)

data class Alert(val kind: String, val id4: String, val cause: String) // stopped | very_close

class CaseStore {
    private val _cases = MutableStateFlow<Map<String, Case>>(emptyMap())
    val cases: StateFlow<Map<String, Case>> = _cases
    /** Coordinator ranking from case_view (watch → (priority, reason, needs_human, autopilot)); fresh ≤ 60 s. */
    @Volatile var caseViewMs: Long = 0
    var caseViewOrder: List<String> = emptyList()

    fun get(id: String) = _cases.value[id]
    fun mutate(id: String, f: (Case) -> Case) = _cases.update { m -> m + (id to f(m[id] ?: Case(id))) }
    fun replaceAll(m: Map<String, Case>) { _cases.value = m; caseViewOrder = emptyList(); caseViewMs = 0 }
    fun mutateAll(f: (Case) -> Case) = _cases.update { m -> m.mapValues { f(it.value) } }

    fun coordinatorFresh(nowMs: Long = System.currentTimeMillis()) = nowMs - caseViewMs <= 60_000

    /** Ranked list (PHONE §6.1 + UI S2 order). */
    fun ranked(nowMs: Long = System.currentTimeMillis()): List<Case> {
        val all = _cases.value.values.filter { !it.lost || it.needsHuman }
        val bandRank = mapOf("very_close" to 0, "near" to 1, "in_range" to 2, "unknown" to 3)
        if (coordinatorFresh(nowMs) && caseViewOrder.isNotEmpty()) {
            val idx = caseViewOrder.withIndex().associate { it.value to it.index }
            return all.sortedWith(compareBy<Case>({ idx[it.id4] ?: Int.MAX_VALUE }, { it.priority }, { -it.missedCheckins }, { bandRank[it.band] }))
        }
        return all.sortedWith(compareBy<Case>({ it.priority }, { -it.missedCheckins }, { it.trend }, { -(it.stillS ?: 0) }, { bandRank[it.band] }))
    }
}
