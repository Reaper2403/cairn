package org.cairn.street.logic

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject

/** PHONE §7.1 output. Same keys as the future Interpreter model (MODELS Model B). */
@Serializable
data class VictimFacts(
    val answer: String = "unclear",
    val trapped: String = "unknown",
    val injury: List<String> = emptyList(),
    val others_present: Int = 0,
    val conscious: String = "unknown",
    val distress: String = "low",
    val lang: String = "other",
    val needs_human: Boolean = false,
    val source: String = "rule",
    val model_version: String = "rule-v1",
)

/** PHONE §7.2 output. */
@Serializable
data class RescuerReport(
    val people: Int = 0,
    val location_text: String? = null,
    val conscious: List<String> = emptyList(),
    val injury: List<String> = emptyList(),
    val hazards: List<String> = emptyList(),
    val needs: List<String> = emptyList(),
    val urgency: String = "low",
    val mentions_watch: String? = null,
    val needs_human: Boolean = false,
    val source: String = "rule",
    val model_version: String = "rule-v1",
)

/** Same signature the S12 llama.cpp model will implement. */
interface Interpreter {
    fun victim(asked: String?, transcript: String, langHint: String?): VictimFacts
    fun rescuer(transcript: String): RescuerReport
}

val factsJson = Json { encodeDefaults = true; explicitNulls = true }
fun VictimFacts.toJson(): JsonObject = factsJson.encodeToJsonElement(VictimFacts.serializer(), this).jsonObject
fun RescuerReport.toJson(): JsonObject = factsJson.encodeToJsonElement(RescuerReport.serializer(), this).jsonObject

/** Rule-v1: keyword lexicon (en/de). Ambiguous → unclear + needs_human. */
object RuleInterpreter : Interpreter {
    private val YES = setOf("yes", "yeah", "yep", "ja", "jawohl", "jo", "genau", "correct", "stimmt")
    private val NO = setOf("no", "nope", "nein", "nee", "nicht", "not", "never", "nie", "kein", "keine")
    private val DE_HINTS = setOf("ich", "bin", "ja", "nein", "hilfe", "wasser", "keller", "nicht", "kind", "mein", "meine",
        "bein", "kopf", "arm", "blute", "blut", "eingeklemmt", "gefangen", "hier", "und", "mit", "atmen", "schmerzen")
    private val EN_HINTS = setOf("i", "am", "yes", "no", "help", "water", "basement", "not", "child", "my", "leg", "head",
        "bleeding", "trapped", "stuck", "here", "and", "with", "breathe", "hurt", "the", "is", "are")
    private val INJURY = linkedMapOf(
        "head" to listOf("head", "kopf"),
        "leg" to listOf("leg", "legs", "knee", "foot", "ankle", "bein", "beine", "knie", "fuß", "fuss"),
        "arm" to listOf("arm", "arms", "hand", "shoulder", "wrist", "schulter"),
        "bleeding" to listOf("bleed", "bleeding", "blood", "blute", "blutet", "blut", "blutung"),
        "breathing" to listOf("breathe", "breathing", "breath", "atmen", "atme", "luft"),
    )
    private val HURT_OTHER = listOf("hurt", "pain", "injured", "verletzt", "schmerzen", "weh")
    private val TRAPPED = listOf("trapped", "stuck", "pinned", "can't get out", "cannot get out", "eingeklemmt",
        "gefangen", "eingesperrt", "komme nicht raus", "feststecken", "stecke fest")
    private val CHILD = listOf("child", "children", "kid", "baby", "kind", "kinder", "baby", "säugling", "son", "daughter", "sohn", "tochter")
    private val NUM = mapOf("one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5, "eins" to 1, "einer" to 1,
        "zwei" to 2, "drei" to 3, "vier" to 4, "fünf" to 5, "a" to 1, "an" to 1, "ein" to 1, "eine" to 1)
    private val PERSON = listOf("person", "people", "persons", "man", "woman", "men", "women", "others", "neighbour", "neighbor", "neighbours", "neighbors", "nachbarn",
        "wife", "husband", "mother", "father", "mom", "dad", "grandma", "grandpa", "leute", "personen", "mann", "frau",
        "mutter", "vater", "oma", "opa", "nachbar", "nachbarin") + CHILD
    private val HIGH = listOf("help", "hilfe", "please", "bitte", "dying", "sterbe", "scared", "angst", "panic", "rising", "steigt", "schnell", "quick")
    private val UNCONSCIOUS = listOf("unconscious", "not waking", "not responding", "bewusstlos", "wacht nicht", "ohnmächtig")

    private fun words(t: String) = t.lowercase().split(Regex("[^\\p{L}\\p{N}']+")).filter { it.isNotBlank() }
    private fun has(t: String, keys: List<String>): Boolean {
        val ws = words(t).toSet(); val lt = t.lowercase()
        return keys.any { if (' ' in it || '\'' in it) lt.contains(it) else it in ws }
    }

    fun lang(t: String, hint: String?): String {
        val ws = words(t)
        if (ws.isEmpty()) return hint?.takeIf { it in setOf("de", "en", "ar") } ?: "other"
        if (t.any { it in '؀'..'ۿ' }) return "ar"
        val de = ws.count { it in DE_HINTS || 'ß' in it || 'ä' in it || 'ö' in it || 'ü' in it }
        val en = ws.count { it in EN_HINTS }
        return when { de > en -> "de"; en > de -> "en"; else -> hint?.takeIf { it in setOf("de", "en", "ar") } ?: "other" }
    }

    override fun victim(asked: String?, transcript: String, langHint: String?): VictimFacts {
        val ws = words(transcript)
        val y = ws.count { it in YES }; val n = ws.count { it in NO }
        val answer = when { y > 0 && n == 0 -> "yes"; n > 0 && y == 0 -> "no"; else -> "unclear" }
        val injury = INJURY.filter { (_, k) -> has(transcript, k) }.keys.toMutableList()
        if (injury.isEmpty() && has(transcript, HURT_OTHER)) injury += "other"
        var trapped = if (has(transcript, TRAPPED)) "yes" else "unknown"
        if (asked == "ARE_YOU_TRAPPED" && answer != "unclear") trapped = answer
        val others = othersPresent(ws)
        val child = has(transcript, CHILD)
        val distress = when {
            has(transcript, HIGH) || "bleeding" in injury || "breathing" in injury || child -> "high"
            injury.isNotEmpty() || trapped == "yes" -> "med"
            else -> "low"
        }
        val conscious = when { has(transcript, UNCONSCIOUS) -> "no"; ws.isNotEmpty() -> "yes"; else -> "unknown" }
        val needsHuman = child || (answer == "unclear" && injury.isEmpty() && trapped == "unknown" && others == 0) || ws.isEmpty()
        return VictimFacts(answer, trapped, injury, others, conscious, distress, lang(transcript, langHint), needsHuman)
    }

    private fun othersPresent(ws: List<String>): Int {
        // sum over person nouns; each counts the number word/digit within 2 words before it, else 1
        var total = 0
        for ((i, w) in ws.withIndex()) {
            if (w !in PERSON) continue
            var n = 1
            for (j in maxOf(0, i - 2) until i) (NUM[ws[j]] ?: ws[j].toIntOrNull())?.let { n = it }
            total += n
        }
        return total
    }

    private val HAZ = linkedMapOf(
        "water" to listOf("water", "flood", "flooded", "wasser", "hochwasser", "überflutet"),
        "fire" to listOf("fire", "smoke", "burning", "feuer", "rauch", "brennt"),
        "gas" to listOf("gas", "smell of gas", "gasgeruch"),
        "structural" to listOf("collapse", "collapsed", "unstable", "rubble", "cracked", "eingestürzt", "einsturz", "trümmer", "instabil"),
        "electrical" to listOf("electric", "electrical", "wires", "live wire", "strom", "kabel"),
    )
    private val NEEDS = linkedMapOf(
        "cutting_tools" to listOf("cut", "cutting", "saw", "pinned", "trapped", "eingeklemmt", "säge", "schneiden"),
        "boat" to listOf("boat", "boot"),
        "lifting" to listOf("lift", "lifting", "heavy", "beam", "heben", "balken"),
        "more_people" to listOf("more people", "more hands", "backup", "verstärkung", "mehr leute"),
    )
    private val LOC = Regex("(?i)\\b(?:in|at|on|im|in der|auf dem|am)\\s+((?:the\\s+)?(?:basement|cellar|keller|attic|dachboden|roof|dach|first floor|ground floor|second floor|upstairs|erdgeschoss|obergeschoss|garage|kitchen|küche)(?:\\s+of\\s+[^,.;]+)?|[A-ZÄÖÜ][\\wäöüß]+(?:straße|strasse|str\\.|weg|platz|gasse)?\\s*\\d+[a-z]?)")
    private val WATCH = Regex("(?i)(?:#|watch\\s+|uhr\\s+)([0-9A-F]{4})\\b")

    override fun rescuer(transcript: String): RescuerReport {
        val ws = words(transcript)
        val people = maxOf(othersPresent(ws), countNumberBefore(ws, listOf("people", "persons", "personen", "leute", "victims", "opfer")))
        // conscious list: "one unconscious" → [no, yes...] pattern
        val unc = ws.indexOfFirst { it == "unconscious" || it == "bewusstlos" }
        val conscious = if (people > 0 && unc >= 0) {
            val n = (if (unc > 0) NUM[ws[unc - 1]] ?: ws[unc - 1].toIntOrNull() else null) ?: 1
            List(minOf(n, people)) { "no" } + List(maxOf(0, people - n)) { "unknown" }   // never invent a state
        } else emptyList()
        val injury = INJURY.filter { (_, k) -> has(transcript, k) }.keys.toMutableList()
        if (injury.isEmpty() && has(transcript, HURT_OTHER)) injury += "other"
        val hazards = HAZ.filter { (_, k) -> has(transcript, k) }.keys.toList()
        val needs = mutableListOf<String>()
        // medical only when someone is unconscious, bleeding, not breathing, or a medic is asked for (training policy)
        if (unc >= 0 || "bleeding" in injury || "breathing" in injury || (injury.isNotEmpty() && has(transcript, TRAPPED)) || has(transcript, listOf("medic", "medical", "doctor", "ambulance", "stretcher", "arzt", "notarzt", "sanitäter"))) needs += "medical"
        NEEDS.forEach { (k, v) -> if (has(transcript, v)) needs += k }
        val child = has(transcript, CHILD)
        val urgency = when {
            unc >= 0 || "bleeding" in injury || "breathing" in injury || ("water" in hazards && people > 0) || "fire" in hazards || "gas" in hazards || child -> "high"
            injury.isNotEmpty() || hazards.isNotEmpty() || has(transcript, TRAPPED) -> "med"
            else -> "low"
        }
        val loc = LOC.find(transcript)?.groupValues?.get(1)?.trim()?.removePrefix("the ")?.removePrefix("The ")
        val watch = WATCH.find(transcript)?.groupValues?.get(1)?.uppercase()
        val needsHuman = child || (people == 0 && hazards.isEmpty() && injury.isEmpty())
        return RescuerReport(people, loc, conscious, injury, hazards, needs, urgency, watch, needsHuman)
    }

    private fun countNumberBefore(ws: List<String>, nouns: List<String>): Int {
        for ((i, w) in ws.withIndex()) if (w in nouns) for (j in maxOf(0, i - 2) until i) (NUM[ws[j]] ?: ws[j].toIntOrNull())?.let { return it }
        return 0
    }
}
