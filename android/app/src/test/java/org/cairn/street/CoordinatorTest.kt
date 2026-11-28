package org.cairn.street

import org.cairn.street.logic.*
import org.junit.Assert.*
import org.junit.Test

class CoordinatorTest {
    private val base = CaseInput("4DD0", "de", linked = false, sosActive = false, needsAttention = false, fallRecent = false,
        hrBpm = 80, hrTrend = 0, stillLong = false, missedCheckins = 0, contacted = false, lastAskQid = null, lastAskTs = null,
        lastAskAnswer = null, lastSaveEnergyTs = null, facts = null)
    private fun names(c: List<ToolCall>) = c.map { it.name }

    @Test fun sosNotLinked() {
        val c = RuleCoordinator.decide(CoordEvent.Beacon, base.copy(sosActive = true), 1000)
        assertEquals(listOf("update_case", "request_human"), names(c))
        assertEquals(1, c[0].int("priority"))
        assertEquals(1, RuleCoordinator.priority(base.copy(sosActive = true)))
    }

    @Test fun trappedYes() {
        val c = RuleCoordinator.decide(CoordEvent.Answer("ARE_YOU_TRAPPED", "yes", "wrist"), base.copy(linked = true), 1000)
        assertEquals(listOf("update_case", "play_phrase", "ask_victim"), names(c))
        assertEquals("HELP_COMING", c[1].str("phrase_id")); assertEquals("de", c[1].str("lang"))
        assertEquals("ARE_YOU_HURT", c[2].str("question_id"))
    }

    @Test fun noAnswerThreeMinutes() {
        val waiting = base.copy(linked = true, lastAskQid = "ARE_YOU_OK", lastAskTs = 0)
        assertEquals(emptyList<String>(), names(RuleCoordinator.decide(CoordEvent.Tick, waiting, 100)))
        assertEquals(listOf("ask_victim"), names(RuleCoordinator.decide(CoordEvent.Tick, waiting, 181)))
        val moveCheck = waiting.copy(lastAskQid = "MOVE_IF_HEAR")
        assertEquals(listOf("request_human", "set_checkin"), names(RuleCoordinator.decide(CoordEvent.Tick, moveCheck, 200)))
        assertEquals(listOf("request_human", "set_checkin"),
            names(RuleCoordinator.decide(CoordEvent.Answer("MOVE_IF_HEAR", "no", "wrist"), base.copy(linked = true), 0)))
    }

    @Test fun vitalsAndFacts() {
        assertEquals(listOf("update_case"), names(RuleCoordinator.decide(CoordEvent.Snapshot, base.copy(hrBpm = 118, hrTrend = 1), 0)))
        assertEquals(listOf("update_case"), names(RuleCoordinator.decide(CoordEvent.Snapshot, base.copy(fallRecent = true), 0)))
        val f = VictimFacts(needs_human = true)
        assertEquals(listOf("request_human"), names(RuleCoordinator.decide(CoordEvent.Facts(f), base, 0)))
    }

    @Test fun calmLinked() {
        val c = RuleCoordinator.decide(CoordEvent.Tick, base.copy(linked = true), 1000)
        assertEquals(listOf("play_phrase", "set_checkin"), names(c))
        assertEquals("SAVE_ENERGY", c[0].str("phrase_id")); assertEquals(5, c[1].int("minutes"))
        assertEquals(emptyList<String>(), names(RuleCoordinator.decide(CoordEvent.Tick, base.copy(linked = true, lastSaveEnergyTs = 900), 1000)))
    }

    @Test fun manualModeBlocksVictimTools() {
        val c = RuleCoordinator.decide(CoordEvent.Answer("ARE_YOU_TRAPPED", "yes", "wrist"), base.copy(linked = true, autopilot = false), 0)
        assertEquals(listOf("update_case"), names(c))
    }

    @Test fun combineKeepsMostUrgent() {
        val c = RuleCoordinator.combine(listOf(ToolCall.updateCase("A", 2), ToolCall.updateCase("A", 1, "x")))
        assertEquals(1, c.single().int("priority"))
    }

    @Test fun priorities() {
        assertEquals(1, RuleCoordinator.priority(base.copy(missedCheckins = 2)))
        assertEquals(2, RuleCoordinator.priority(base.copy(stillLong = true)))
        assertEquals(3, RuleCoordinator.priority(base))
    }
}
