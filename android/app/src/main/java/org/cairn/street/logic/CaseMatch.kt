package org.cairn.street.logic

import kotlinx.serialization.json.*

/**
 * S9 case matching shared by the JVM test and the on-device self-test.
 * expect: exact values; lists compare order-insensitively.
 * any: {field: [alternatives]}; superset: [list fields that may contain extras]; substring: [string fields, case-insensitive].
 */
object CaseMatch {
    private fun norm(e: JsonElement?): JsonElement? = if (e is JsonArray) JsonArray(e.sortedBy { it.toString() }) else e

    /** Returns the mismatching field names (empty = pass). */
    fun mismatches(out: JsonObject, case: JsonObject): List<String> {
        val expect = case["expect"]?.jsonObject ?: JsonObject(emptyMap())
        val any = case["any"]?.jsonObject ?: JsonObject(emptyMap())
        val superset = case["superset"]?.jsonArray?.map { it.jsonPrimitive.content }?.toSet() ?: emptySet()
        val substring = case["substring"]?.jsonArray?.map { it.jsonPrimitive.content }?.toSet() ?: emptySet()
        val bad = mutableListOf<String>()
        for ((k, want) in expect) {
            val got = out[k]
            val ok = when {
                k in substring -> (got as? JsonPrimitive)?.contentOrNull?.lowercase()?.contains((want as JsonPrimitive).content.lowercase()) == true
                k in superset -> (got as? JsonArray)?.map { it.toString() }?.containsAll((want as JsonArray).map { it.toString() }) == true
                else -> norm(got) == norm(want)
            }
            if (!ok) bad += k
        }
        for ((k, alts) in any) if (alts.jsonArray.none { norm(it) == norm(out[k]) }) bad += k
        return bad
    }
}
