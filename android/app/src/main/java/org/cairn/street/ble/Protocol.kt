package org.cairn.street.ble

import java.util.UUID

object Gatt {
    val SERVICE: UUID = UUID.fromString("4c494645-0000-4000-8000-00000000aa00")
    val CMD: UUID = UUID.fromString("4c494645-0000-4000-8000-00000000aa01")
    val EVT: UUID = UUID.fromString("4c494645-0000-4000-8000-00000000aa02")
    val INFO: UUID = UUID.fromString("4c494645-0000-4000-8000-00000000aa03")
    val CCCD: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
}

/** PART,<n>/<N>,<chunk> reassembly (PHONE §4.2). Non-PART lines pass straight through. */
class PartAssembler {
    private val buf = StringBuilder()
    private var expectN = 0
    private var total = 0

    /** Returns a complete line, or null while collecting. */
    fun feed(line: String): String? {
        if (!line.startsWith("PART,")) return line
        val c1 = line.indexOf(',', 5)
        if (c1 < 0) return null
        val hdr = line.substring(5, c1).split('/')
        val n = hdr.getOrNull(0)?.toIntOrNull() ?: return null
        val nn = hdr.getOrNull(1)?.toIntOrNull() ?: return null
        val chunk = line.substring(c1 + 1)
        if (n == 1) { buf.clear(); expectN = 1; total = nn }
        if (n != expectN || nn != total) { buf.clear(); expectN = 0; return null }
        buf.append(chunk); expectN++
        if (n == nn) { val s = buf.toString(); buf.clear(); expectN = 0; return s }
        return null
    }
}

/** Command formatting (PHONE §4.4). The last field takes the rest of the line. */
object Cmd {
    const val NODE = "P1"
    fun hello() = "HELLO,$NODE"
    fun ping() = "PING"
    fun time(unix: Long) = "TIME,$unix"
    fun ask(qid: String, mask: Int = 7) = "ASK,$qid,$mask"
    fun play(phrase: String) = "PLAY,$phrase"
    fun show(kind: String, text: String) = "SHOW,$kind,${text.replace('\n', ' ')}"
    fun checkin() = "CHECKIN"
    fun lang(l: String) = "LANG,$l"
    fun prox(band: String) = "PROX,$band"
    fun join(ssid: String, pass: String) = "JOIN\n$ssid\n$pass"
    fun record(s: Int = 8) = "RECORD,$s"
    fun playUrl(url: String) = "PLAYURL,$url"
    fun history(sinceS: Int) = "HISTORY,$sinceS"
    fun syncPhrases(base: String) = "SYNCPHRASES,$base"
    fun snap() = "SNAP"
    fun status() = "STATUS"
}
