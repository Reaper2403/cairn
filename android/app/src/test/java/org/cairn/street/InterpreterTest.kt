package org.cairn.street

import kotlinx.serialization.json.*
import org.cairn.street.logic.RuleInterpreter
import org.cairn.street.logic.CaseMatch
import org.cairn.street.logic.toJson
import org.junit.Assert.assertEquals
import org.junit.Test

class InterpreterTest {
    private val cases = Json.parseToJsonElement(javaClass.getResource("/interpreter_cases.json")!!.readText()).jsonObject

    private fun check(label: String, out: JsonObject, case: JsonObject, fails: MutableList<String>) {
        for (k in CaseMatch.mismatches(out, case)) fails += "$label: $k got ${out[k]} (case ${case["expect"]})"
    }

    @Test fun victimCases() {
        val fails = mutableListOf<String>()
        for (c in cases["victim"]!!.jsonArray) {
            val o = c.jsonObject
            val out = RuleInterpreter.victim(o["asked"]!!.jsonPrimitive.contentOrNull, o["transcript"]!!.jsonPrimitive.content,
                o["lang_hint"]!!.jsonPrimitive.contentOrNull).toJson()
            assertEquals("rule", out["source"]!!.jsonPrimitive.content)
            check(o["transcript"]!!.jsonPrimitive.content, out, o, fails)
        }
        assertEquals(fails.joinToString("\n"), 0, fails.size)
    }

    @Test fun rescuerCases() {
        val fails = mutableListOf<String>()
        for (c in cases["rescuer"]!!.jsonArray) {
            val o = c.jsonObject
            val out = RuleInterpreter.rescuer(o["transcript"]!!.jsonPrimitive.content).toJson()
            check(o["transcript"]!!.jsonPrimitive.content, out, o, fails)
        }
        assertEquals(fails.joinToString("\n"), 0, fails.size)
    }
}
