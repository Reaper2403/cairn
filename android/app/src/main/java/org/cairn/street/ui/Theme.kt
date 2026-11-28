package org.cairn.street.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** PHONE_UI §1 tokens. */
object C {
    val bg = Color(0xFF0E1114); val surface = Color(0xFF1A1F24); val surfaceHi = Color(0xFF263238); val surfaceBtn = Color(0xFF37474F)
    val text = Color(0xFFE8EAED); val dim = Color(0xFF9AA0A6)
    val p1 = Color(0xFFFF5252); val p2 = Color(0xFFFFB300); val p3 = Color(0xFF66BB6A)
    val go = Color(0xFF00C853); val radio = Color(0xFF4FC3F7); val radioDeep = Color(0xFF1E88E5)
    val coord = Color(0xFFAB47BC); val coordBg = Color(0xFF2A1236); val coordText = Color(0xFFE1BEE7)
    val interp = Color(0xFF43A047); val interpBg = Color(0xFF1B5E20); val interpText = Color(0xFF81C784)
    val offline = Color(0xFFFFB74D); val offlineBg = Color(0xFF3E2723)
    val talk = Color(0xFF00ACC1); val talkFill = Color(0xFF123A40)
    val reportBg = Color(0xFF1C1E2B); val reportLine = Color(0xFF9FA8DA)
    val divider = Color(0xFF1F262C); val ring = Color(0xFF2C3E50)
    val srcSensor = Color(0xFF2196F3); val srcRule = Color(0xFF9E9E9E)
    fun prio(p: Int) = when (p) { 1 -> p1; 2 -> p2; else -> p3 }
    fun src(s: String) = when (s) { "sensor", "radio" -> srcSensor; "coordinator", "model" -> coord; "interpreter" -> interp; else -> srcRule }
}

val Mono = FontFamily.Monospace

@Composable
fun CairnTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = darkColorScheme(background = C.bg, surface = C.surface, primary = C.go, onBackground = C.text, onSurface = C.text), content = content)
}

@Composable
fun SectionLabel(t: String) = Text(t.uppercase(), color = C.dim, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp,
    modifier = Modifier.padding(top = 12.dp, bottom = 6.dp))

@Composable
fun CardBox(modifier: Modifier = Modifier, bg: Color = C.surface, border: Color? = null, content: @Composable ColumnScope.() -> Unit) =
    Column(modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(bg)
        .let { if (border != null) it.border(2.dp, border, RoundedCornerShape(16.dp)) else it }.padding(horizontal = 16.dp, vertical = 12.dp), content = content)

@Composable
fun SourceDot(source: String, show: Boolean) {
    if (!show) return
    Box(Modifier.size(6.dp).clip(CircleShape).background(C.src(source)))
    Spacer(Modifier.width(8.dp))
}

@Composable
fun Chip(text: String, bg: Color, fg: Color, modifier: Modifier = Modifier) =
    Text(text, color = fg, fontSize = 13.sp, fontWeight = FontWeight.Bold,
        modifier = modifier.clip(RoundedCornerShape(8.dp)).background(bg).padding(horizontal = 8.dp, vertical = 4.dp))

@Composable
fun PrimaryButton(text: String, color: Color, enabled: Boolean = true, height: Int = 72, fg: Color = Color.Black, onClick: () -> Unit) =
    Button(onClick, enabled = enabled, modifier = Modifier.fillMaxWidth().height(height.dp), shape = RoundedCornerShape(16.dp),
        colors = ButtonDefaults.buttonColors(containerColor = color, contentColor = fg, disabledContainerColor = C.surfaceHi, disabledContentColor = C.dim)) {
        Text(text, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
    }

@Composable
fun SecondaryButton(text: String, modifier: Modifier = Modifier.fillMaxWidth(), height: Int = 56, onClick: () -> Unit) =
    Button(onClick, modifier = modifier.height(height.dp), shape = RoundedCornerShape(16.dp),
        colors = ButtonDefaults.buttonColors(containerColor = C.surfaceBtn, contentColor = C.text)) { Text(text, fontSize = 16.sp, fontWeight = FontWeight.Bold) }

@Composable
fun OutlineButton(text: String, onClick: () -> Unit) =
    OutlinedButton(onClick, modifier = Modifier.fillMaxWidth().height(72.dp), shape = RoundedCornerShape(16.dp),
        border = BorderStroke(2.dp, C.reportLine), colors = ButtonDefaults.outlinedButtonColors(containerColor = C.reportBg, contentColor = C.text)) {
        Text(text, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
    }

fun bandWord(b: String) = when (b) { "very_close" -> "VERY CLOSE"; "near" -> "NEARBY"; "in_range" -> "IN RANGE"; else -> "NO SIGNAL" }
fun trendArrow(t: Int) = when (t) { 1 -> "▲"; -1 -> "▼"; else -> "▶" }
fun trendWord(t: Int) = when (t) { 1 -> "▲ warmer"; -1 -> "▼ colder"; else -> "▶ steady" }

@Composable
fun Bars(n: Int) = Row(verticalAlignment = Alignment.Bottom) {
    for (i in 1..4) { Box(Modifier.padding(end = 2.dp).width(5.dp).height((6 + i * 4).dp).background(if (i <= n) C.radio else C.surfaceHi)); }
}

/** Same case identity as the CC dashboard and HQ: "Case 4DD0 · Sinzig" (demo area). */
const val AREA = "Sinzig"
fun caseLabel(id: String) = "Case $id · $AREA"

/** Hero chip: where the on-device Interpreter acted. Honest about the rules fallback. */
@Composable
fun InterpChip(source: String, ms: Long?, facts: String) {
    val model = source == "model"
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(C.interpBg.copy(alpha = if (model) 0.55f else 0.25f))
        .border(1.dp, if (model) C.interp else C.srcRule, RoundedCornerShape(12.dp)).padding(horizontal = 12.dp, vertical = 8.dp)) {
        Text(if (model) "Interpreted on this phone · offline" + (ms?.let { " · %.1f s".format(it / 1000.0) } ?: "") else "Rules fallback (no model)",
            color = if (model) C.interpText else C.dim, fontSize = 12.sp, fontWeight = FontWeight.Bold)
        if (facts.isNotBlank()) Text(facts, color = C.text, fontSize = 14.sp)
    }
}

fun victimFactsLine(f: org.cairn.street.logic.VictimFacts) = buildList {
    add("Answer: ${f.answer}")
    if (f.trapped != "unknown") add("Trapped: ${f.trapped}")
    if (f.injury.isNotEmpty()) add("Hurt: ${f.injury.joinToString()}")
    if (f.others_present > 0) add("+${f.others_present} with them")
    add("Distress: ${f.distress}")
    if (f.needs_human) add("needs a human")
}.joinToString(" · ")

fun reportFactsLine(r: org.cairn.street.logic.RescuerReport) = buildList {
    add("People: ${r.people}")
    r.location_text?.let { add(it) }
    if (r.injury.isNotEmpty()) add("Hurt: ${r.injury.joinToString()}")
    if (r.hazards.isNotEmpty()) add("Hazards: ${r.hazards.joinToString()}")
    if (r.needs.isNotEmpty()) add("Needs: ${r.needs.joinToString()}")
    add("Urgency: ${r.urgency}")
}.joinToString(" · ")

/** Large play button for a victim voice clip (no transcript: played by the rescuer). */
@Composable
fun ClipPlayButton(path: String, seconds: Double?) {
    var playing by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf(false) }
    Button({
        if (playing) { org.cairn.street.audio.Player.stop(); playing = false }
        else { org.cairn.street.audio.Player.play(java.io.File(path)) { playing = false }; playing = true }
    }, modifier = Modifier.fillMaxWidth().height(88.dp), shape = RoundedCornerShape(20.dp),
        colors = ButtonDefaults.buttonColors(containerColor = C.talk, contentColor = Color.Black)) {
        Text((if (playing) "■  Stop" else "▶  Play victim's voice") + (seconds?.let { " · %.1f s".format(it) } ?: ""),
            fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
    }
}
