package org.cairn.street.model

/** Parsed watch line: EVT,..., SNAP,<json>, PART is handled by PartAssembler before this. */
sealed class WatchLine {
    data class Evt(val line: String, val name: String, val args: List<String>) : WatchLine()
    data class Snap(val snapshot: Snapshot) : WatchLine()
    data class Hello(val id4: String, val ip: String) : WatchLine()
    data class Other(val line: String) : WatchLine()

    companion object {
        fun parse(raw: String): WatchLine {
            val line = raw.trimEnd('\r', '\n')
            if (line.startsWith("SNAP,")) return Snapshot.parse(line.substring(5))?.let { Snap(it) } ?: Other(line)
            if (line.startsWith("EVT,")) {
                val parts = line.substring(4).split(',')
                return Evt(line, parts[0], parts.drop(1))
            }
            if (line.startsWith("HELLO,")) {
                val p = line.split(',')
                if (p.size >= 3) return Hello(p[1], p[2])
            }
            return Other(line)
        }
    }
}

object Questions {
    val ALL = listOf("ARE_YOU_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT", "CAN_YOU_MOVE", "ANYONE_WITH_YOU", "BREATHING_OK", "MOVE_IF_HEAR")
    val TEXT = mapOf(
        "ARE_YOU_OK" to "Are you okay?", "ARE_YOU_TRAPPED" to "Are you trapped?", "ARE_YOU_HURT" to "Are you hurt?",
        "CAN_YOU_MOVE" to "Can you move?", "ANYONE_WITH_YOU" to "Is anyone with you?",
        "BREATHING_OK" to "Are you breathing normally?", "MOVE_IF_HEAR" to "If you can hear me, move your wrist.",
    )
}

object Phrases {
    /** WATCH §10, frozen ids, English text is the source of truth. */
    val TEXT = linkedMapOf(
        "CHIME" to "(tone)",
        "HELP_COMING" to "Help is coming. You are not alone.",
        "STAY_STILL" to "Stay where you are if it is safe.",
        "MOVE_IF_HEAR" to "If you can hear me, move your wrist.",
        "ARE_YOU_OK" to "Are you okay? Twist your wrist for yes. Move your hand up and down for no.",
        "ARE_YOU_TRAPPED" to "Are you trapped? Twist your wrist for yes. Move your hand up and down for no.",
        "ARE_YOU_HURT" to "Are you hurt? Twist your wrist for yes. Move your hand up and down for no.",
        "CAN_YOU_MOVE" to "Can you move? Twist your wrist for yes. Move your hand up and down for no.",
        "ANYONE_WITH_YOU" to "Is anyone with you? Twist your wrist for yes. Move your hand up and down for no.",
        "BREATHING_OK" to "Are you breathing normally? Twist your wrist for yes. Move your hand up and down for no.",
        "RESCUERS_CLOSE" to "Rescuers are close. Knock or shout when you hear them.",
        "RESCUERS_MINUTES" to "Rescuers are on their way.",
        "COVER_MOUTH" to "Cover your mouth and nose from dust.",
        "GO_UP" to "If water is rising and you can move, go upstairs.",
        "SAVE_ENERGY" to "Rest and save your energy. We are checking on you.",
        "WE_HEARD_YOU" to "We heard you. Help is on the way.",
        "SPEAK_NOW" to "Speak after the tone.",
        "CHECKING_AGAIN" to "We will check on you again soon.",
    )
}
