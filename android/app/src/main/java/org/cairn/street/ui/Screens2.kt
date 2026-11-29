package org.cairn.street.ui

import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavController
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.cairn.street.Node
import org.cairn.street.audio.Player
import org.cairn.street.audio.Recorder
import org.cairn.street.audio.Wav
import org.cairn.street.logic.*
import org.cairn.street.model.Questions
import java.io.File

// ------------------------------------------------------------------ S4 VICTIM DETAIL
@Composable
fun VictimScreen(node: Node, id: String, nav: NavController) {
    val cmd by node.cmd.state.collectAsStateWithLifecycle(); val hs by node.hotspot.state.collectAsStateWithLifecycle()
    val st by node.status.collectAsStateWithLifecycle()
    val cases by node.store.cases.collectAsStateWithLifecycle()
    val c = cases[id] ?: Case(id)
    var expanded by remember { mutableStateOf(false) }
    var editKey by remember { mutableStateOf<String?>(null) }
    val dots = st.showSourceDots
    val transport = when { c.gattLinked && c.udpLinked() -> "BLE + Wi-Fi"; c.gattLinked -> "BLE"; c.udpLinked() -> "Wi-Fi"; else -> "not linked" }
    Screen(caseLabel(id), "P${c.priority} · $transport · ${c.lang?.uppercase() ?: "–"}", cmd, hs, onBack = { nav.popBackStack() }, bottom = {
        if (c.kind != WatchKind.REPORT) {
            if (!c.linked()) SecondaryButton("Link watch") { nav.navigate("link/$id") }
            PrimaryButton("Hold to talk", C.talk, enabled = c.linked()) { nav.navigate("talk/$id") }
        }
    }) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(top = 8.dp, bottom = 160.dp)) {
            if (c.takenOver) CardBox(bg = C.talkFill, border = C.talk) {
                Text("You're talking · AI paused", color = C.text, fontSize = 17.sp, fontWeight = FontWeight.ExtraBold)
                Text("Command and the local rules won't ask this victim anything until you give it back.", color = C.dim, fontSize = 12.sp)
                TextButton({ node.giveBack(id) }) { Text("Give back to AI", color = C.coordText, fontWeight = FontWeight.Bold) }
            }
            when (c.voiceState) {
                "sending" -> Text("Voice note sending…", color = C.dim, fontSize = 13.sp)
                "queued" -> Text("Voice note waiting · ${c.voiceReason ?: "will play soon"}", color = C.p2, fontSize = 13.sp)
                "delivered" -> Text("Voice note played on the watch ✓", color = C.go, fontSize = 13.sp)
                "failed" -> Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Voice not delivered" + (c.voiceReason?.let { " · $it" } ?: ""), color = C.p1, fontSize = 15.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                    TextButton({ nav.navigate("talk/$id") }) { Text("Retry", color = C.p1, fontWeight = FontWeight.Bold) }
                }
            }
            if (c.needsHuman) CardBox(bg = C.coordBg, border = Color(0xFFCE93D8)) {
                Row(verticalAlignment = Alignment.CenterVertically) { SourceDot(c.needsHumanSource.let { if (it == "rule") "rule" else "coordinator" }, dots)
                    Text("Needs a human: ${c.needsHumanReason ?: ""}", color = C.coordText, fontSize = 15.sp, fontWeight = FontWeight.Bold) }
                Text("Act to dismiss: ask, talk or take over.", color = C.dim, fontSize = 12.sp)
                TextButton({ node.takeOver(id) }) { Text("Take over", color = C.go) }
            }
            if (c.kind == WatchKind.LEGACY) Text("Legacy watch: beacon fields unknown.", color = C.dim)
            SectionLabel("Vitals")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Tile("Heart", c.hrBpm?.let { "$it ${trendArrow(c.hrTrend ?: 0).let { a -> if (c.hrTrend == 0) "" else a }}" } ?: "–", dots, Modifier.weight(1f))
                Tile("Still", c.stillS?.let { "${it / 60} min" } ?: "–", dots, Modifier.weight(1f))
                Tile("Battery", c.battery?.let { "$it%" } ?: "–", dots, Modifier.weight(1f))
            }
            Row(Modifier.padding(top = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                SourceDot("sensor", dots)
                Text("${bandWord(c.band)} ${trendArrow(c.trend)} · body ${c.snapshot?.bodyState ?: c.beacon?.bodyState ?: "–"} · missed ${c.missedCheckins}", color = C.dim, fontSize = 13.sp)
            }
            SectionLabel("Facts")
            val f = c.facts
            if (f == null) Text("No facts yet.", color = C.dim, fontSize = 14.sp)
            if (f != null && f.source in setOf("model", "rule") && f.model_version != "rescuer-override") { InterpChip(f.source, c.factsLatencyMs, victimFactsLine(f)); Spacer(Modifier.height(6.dp)) }
            if (f != null) FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                factChips(f).forEach { (k, label) -> Chip(label, C.interpBg, C.interpText, Modifier.clickable { editKey = k }) }
                Text("${f.source}/${f.model_version}", color = C.dim, fontSize = 11.sp)
            }
            c.lastClip?.let { SectionLabel("Victim's voice"); ClipPlayButton(it, c.lastClipS) }
            SectionLabel("Conversation")
            val tl = c.timeline.filter { it.who != "System" || expanded }
            (if (expanded) tl else tl.takeLast(3)).forEach { t ->
                Row(Modifier.padding(vertical = 3.dp).fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(when (t.who) { "Victim" -> C.interpBg.copy(alpha = .4f); "CAIRN" -> C.coordBg; "You" -> C.talkFill; else -> C.surface }).padding(8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    SourceDot(t.source, dots)
                    Text("${t.who}: ${t.text}", color = C.text, fontSize = 14.sp)
                }
            }
            Text(if (expanded) "Show less" else "Full timeline (${c.timeline.size})", color = C.radio, fontSize = 13.sp, modifier = Modifier.clickable { expanded = !expanded }.padding(6.dp))
            if (c.kind != WatchKind.REPORT) {
                // Ask / voice / take over, right under the conversation
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("Trapped?" to "ARE_YOU_TRAPPED", "Hurt?" to "ARE_YOU_HURT", "Breathing?" to "BREATHING_OK", "Can you move?" to "CAN_YOU_MOVE").forEach { (l, q) ->
                        Chip("Ask: $l", C.coordBg, C.coordText, Modifier.clickable { if (!node.ask(id, q)) node.toast("Not linked") }.padding(vertical = 2.dp))
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
                    SecondaryButton("🎙 Send voice", Modifier.weight(1f), height = 52) { nav.navigate("talk/$id") }
                    if (c.takenOver) SecondaryButton("Give back to AI", Modifier.weight(1f), height = 52) { node.giveBack(id) }
                    else SecondaryButton("Take over", Modifier.weight(1f), height = 52) { node.takeOver(id) }
                }
            }
            if (c.kind != WatchKind.REPORT) {
                val next = c.nextQuestion ?: suggestNext(c)
                CardBox(bg = C.coordBg, border = C.coord, modifier = Modifier.padding(top = 8.dp)) {
                    Text("SUGGESTED NEXT", color = C.coordText, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    Row(verticalAlignment = Alignment.CenterVertically) { SourceDot(if (c.nextQuestion != null) "coordinator" else "rule", dots)
                        Text(Questions.TEXT[next] ?: next, color = C.text, fontSize = 18.sp, fontWeight = FontWeight.Bold) }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
                        Button({ if (!node.ask(id, next)) node.toast("Not linked") }, Modifier.weight(2f).height(56.dp), shape = RoundedCornerShape(14.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = C.coord)) { Text("Ask", fontSize = 18.sp, fontWeight = FontWeight.ExtraBold) }
                        SecondaryButton("Skip", Modifier.weight(1f)) { node.skipSuggestion(id) }
                    }
                }
                SectionLabel("Quick phrases")
                val q = listOf("Help is coming" to "HELP_COMING", "Stay where you are" to "STAY_STILL", "Go upstairs" to "GO_UP", "Knock or shout" to "RESCUERS_CLOSE")
                q.chunked(2).forEach { row ->
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(bottom = 8.dp)) {
                        row.forEach { (label, pid) -> SecondaryButton(label, Modifier.weight(1f), height = 48) { if (!node.play(id, pid, c.lang)) node.toast("Not linked") } }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    SecondaryButton("Play chime", Modifier.weight(1f), height = 48) { node.play(id, "CHIME") }
                    SecondaryButton("Victim speaks", Modifier.weight(1f), height = 48) { if (!node.requestVictimClip(id)) node.toast("Not linked") }
                }
            }
            Spacer(Modifier.height(16.dp))
        }
    }
    editKey?.let { k ->
        val opts = when (k) { "trapped", "conscious" -> listOf("yes", "no", "unknown"); "distress" -> listOf("low", "med", "high"); "others_present" -> listOf("0", "1", "2", "3", "4"); else -> emptyList() }
        AlertDialog(onDismissRequest = { editKey = null }, containerColor = C.surface, confirmButton = {}, title = { Text("Set $k") }, text = {
            Column { opts.forEach { o -> TextButton({ node.overrideFact(id, k, o); editKey = null }) { Text(o) } }; if (opts.isEmpty()) Text("Not editable") }
        })
    }
}

fun factChips(f: VictimFacts): List<Pair<String, String>> = buildList {
    if (f.trapped != "unknown") add("trapped" to if (f.trapped == "yes") "Trapped" else "Not trapped")
    f.injury.forEach { add("injury" to "${it.replaceFirstChar(Char::uppercase)} injury") }
    if (f.others_present > 0) add("others_present" to "+${f.others_present} person")
    add("distress" to "Distress ${f.distress}")
    if (f.conscious != "unknown") add("conscious" to "Conscious ${f.conscious}")
    if (f.lang != "other") add("lang" to f.lang.uppercase())
}

/** Rule fallback for the "suggested next" card: the first question not yet answered. */
fun suggestNext(c: Case): String {
    val order = listOf("ARE_YOU_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT", "ANYONE_WITH_YOU", "CAN_YOU_MOVE", "BREATHING_OK")
    val asked = c.timeline.filter { it.who == "Victim" }.map { it.text }
    return order.firstOrNull { q -> asked.none { it.startsWith(Questions.TEXT[q] ?: q) } } ?: "ARE_YOU_OK"
}

@Composable
private fun Tile(label: String, value: String, dots: Boolean, modifier: Modifier) = Column(modifier.clip(RoundedCornerShape(12.dp)).background(C.surface).padding(10.dp)) {
    Text(label, color = C.dim, fontSize = 12.sp)
    Row(verticalAlignment = Alignment.CenterVertically) { SourceDot("sensor", dots); Text(value, color = C.text, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold) }
}

// ------------------------------------------------------------------ hold-to-act helper
@Composable
fun HoldArea(modifier: Modifier, onStart: () -> Unit, onRelease: (cancelled: Boolean) -> Unit, content: @Composable BoxScope.() -> Unit) {
    val haptic = LocalHapticFeedback.current
    Box(modifier.pointerInput(Unit) {
        awaitEachGesture {
            val down = awaitFirstDown()
            haptic.performHapticFeedback(HapticFeedbackType.LongPress); onStart()
            var cancelled = false
            while (true) {
                val ev = awaitPointerEvent()
                val p = ev.changes.firstOrNull { it.id == down.id } ?: break
                if (p.position.x - down.position.x < -150) cancelled = true
                if (!p.pressed) break
            }
            haptic.performHapticFeedback(HapticFeedbackType.LongPress); onRelease(cancelled)
        }
    }, contentAlignment = Alignment.Center, content = content)
}

// ------------------------------------------------------------------ S5 TALK
@Composable
fun TalkScreen(node: Node, id: String, nav: NavController) {
    val cmd by node.cmd.state.collectAsStateWithLifecycle(); val hs by node.hotspot.state.collectAsStateWithLifecycle()
    val clip by node.lastVictimClip.collectAsStateWithLifecycle()
    val cases by node.store.cases.collectAsStateWithLifecycle()
    val c = cases[id] ?: Case(id)
    val rec = remember { Recorder() }
    var recording by remember { mutableStateOf(false) }
    var elapsed by remember { mutableLongStateOf(0) }
    var last by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val wifi = node.wifiCapable(id)
    LaunchedEffect(recording) { while (recording) { elapsed = rec.elapsedMs; delay(100) } }
    DisposableEffect(Unit) { onDispose { if (recording) rec.cancel(); node.setMic(false) } }
    Screen("Talk · #$id", "Victim speaks ${c.lang?.uppercase() ?: "–"}", cmd, hs, onBack = { nav.popBackStack() }, bottom = {
        SecondaryButton("Ask victim to speak (8 s)") { if (!node.requestVictimClip(id)) node.toast("Not linked") }
        PrimaryButton(if (recording) "Release to send" else "Back to victim", C.talk) { nav.popBackStack() }
    }) {
        clip?.takeIf { it.id4 == id }?.let { v ->
            Column(Modifier.padding(top = 8.dp)) {
                Text("VICTIM SPOKE", color = C.dim, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(6.dp))
                ClipPlayButton(v.file.absolutePath, Wav.durationS(v.file))
            }
        }
        last?.let { Text("Last sent: $it", color = C.dim, fontSize = 13.sp, modifier = Modifier.padding(top = 8.dp)) }
        Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
            if (!wifi) Text("Needs Wi-Fi link (BLE only)", color = C.offline, fontSize = 18.sp)
            else HoldArea(Modifier.size(220.dp), onStart = {
                val clipId = "P1-${System.currentTimeMillis() / 1000}"
                val f = File(node.http.clipsDir, "$clipId.wav")
                node.setMic(true); recording = true
                rec.start(scope, f, voiceNote = true) { out ->
                    recording = false; node.setMic(false)
                    if (out != null) { val ok = node.sendRescuerClip(id, out, clipId); last = "voice clip ${"%.1f".format(Wav.durationS(out))} s" + if (!ok) " (not delivered)" else "" }
                }
            }, onRelease = { cancelled -> if (cancelled) rec.cancel() else rec.stop() }) {
                val progress = (elapsed / (Wav.MAX_S * 1000f)).coerceIn(0f, 1f)
                Canvas(Modifier.fillMaxSize()) {
                    drawCircle(C.talkFill); drawCircle(C.talk, style = Stroke(6.dp.toPx()))
                    if (recording) drawArc(Color.White, -90f, 360f * progress, false, style = Stroke(6.dp.toPx()))
                }
                Text(if (recording) "RECORDING\n${"%.1f".format(elapsed / 1000f)} of 8 s" else "HOLD\nTO TALK", color = C.text, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, textAlign = TextAlign.Center)
            }
        }
        Text("Release to send · slide left to cancel", color = C.dim, fontSize = 13.sp, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp))
    }
}

// ------------------------------------------------------------------ S6 REPORT
@Composable
fun ReportScreen(node: Node, nav: NavController) {
    val cmd by node.cmd.state.collectAsStateWithLifecycle(); val hs by node.hotspot.state.collectAsStateWithLifecycle()
    val st by node.status.collectAsStateWithLifecycle()
    var phase by remember { mutableStateOf("idle") } // idle | listening | confirm
    var partial by remember { mutableStateOf("") }
    var text by remember { mutableStateOf("") }
    var report by remember { mutableStateOf<RescuerReport?>(null) }
    var err by remember { mutableStateOf<String?>(null) }
    var holding by remember { mutableStateOf(false) }
    var reportMs by remember { mutableStateOf<Long?>(null) }
    val pieces = remember { mutableListOf<String>() }
    DisposableEffect(Unit) { onDispose { node.speech.stop(); node.setMic(false) } }
    val scope = rememberCoroutineScope()
    fun finish(t: String) {
        text = t; phase = "thinking"
        scope.launch {
            val t0 = System.currentTimeMillis()
            report = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Default) { node.interpreter.rescuer(t) }
            reportMs = System.currentTimeMillis() - t0; phase = "confirm"
        }
    }
    Screen(if (phase == "confirm") "Confirm report" else "Report", if (phase == "confirm") "Tap a fact to fix it" else "Say what you see", cmd, hs, onBack = { nav.popBackStack() }, bottom = {
        if (phase == "confirm") {
            SecondaryButton("Record again") { phase = "idle"; partial = "" }
            PrimaryButton("Send report", C.go) {
                node.sendReport(text, report!!)
                node.toast(if (cmd.connected) "Report sent · relayed" else "Report queued (offline)")
                nav.popBackStack()
            }
        }
    }) {
        if (phase != "confirm") {
            Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
                HoldArea(Modifier.size(240.dp), onStart = {
                    err = null; partial = ""; phase = "listening"; node.setMic(true)
                    holding = true; pieces.clear()
                    // keep listening while held: the recognizer ends at each pause, so restart and join the pieces
                    fun session() {
                        node.speech.listen(null, { p -> partial = (pieces + p).joinToString(" ") }, { t, e ->
                            if (t != null) pieces += t
                            if (holding) session()
                            else {
                                node.setMic(false)
                                val all = pieces.joinToString(" ").trim()
                                if (all.isNotEmpty()) finish(all) else { err = e ?: "nothing heard"; phase = "idle" }
                            }
                        })
                    }
                    session()
                }, onRelease = { holding = false; node.speech.finish() }) {
                    Canvas(Modifier.fillMaxSize()) { drawCircle(C.reportBg); drawCircle(C.reportLine, style = Stroke(3.dp.toPx())) }
                    Text(when (phase) { "listening" -> "LISTENING"; "thinking" -> "UNDERSTANDING…"; else -> "HOLD\nTO REPORT" }, color = C.text, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, textAlign = TextAlign.Center)
                }
            }
            if (partial.isNotEmpty()) CardBox { Text("“$partial”", color = C.text, fontSize = 15.sp) }
            err?.let { Text("$it — type instead:", color = C.offline, fontSize = 13.sp) }
            if (!st.sttOnDevice || err != null) {
                var typed by remember { mutableStateOf("") }
                OutlinedTextField(typed, { typed = it }, label = { Text("Report text") }, modifier = Modifier.fillMaxWidth())
                TextButton({ if (typed.isNotBlank()) finish(typed) }) { Text("Use text") }
            }
            Spacer(Modifier.height(8.dp))
        } else report?.let { r ->
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Text("“$text”", color = C.dim, fontSize = 14.sp, modifier = Modifier.padding(vertical = 8.dp))
                Spacer(Modifier.height(4.dp))
                InterpChip(r.source, reportMs, reportFactsLine(r))
                SectionLabel("Facts found")
                val rows = listOf("People" to "${r.people}", "Location" to (r.location_text ?: "–"), "Conscious" to r.conscious.joinToString().ifEmpty { "–" },
                    "Injury" to r.injury.joinToString().ifEmpty { "–" }, "Hazards" to r.hazards.joinToString().ifEmpty { "–" },
                    "Needs" to r.needs.joinToString().ifEmpty { "–" }, "Urgency" to r.urgency, "Watch" to (r.mentions_watch?.let { "#$it" } ?: "–"))
                rows.forEach { (k, v) ->
                    var editing by remember { mutableStateOf(false) }
                    Row(Modifier.fillMaxWidth().height(52.dp).padding(vertical = 2.dp).clip(RoundedCornerShape(10.dp)).background(C.surface).clickable { editing = k in setOf("People", "Urgency") }, verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.width(4.dp).fillMaxHeight().background(C.interp)); Spacer(Modifier.width(12.dp))
                        Text(k, color = C.dim, modifier = Modifier.weight(1f)); Text(v, color = C.text, fontWeight = FontWeight.Bold, modifier = Modifier.padding(end = 12.dp))
                    }
                    if (editing) AlertDialog(onDismissRequest = { editing = false }, confirmButton = {}, title = { Text(k) }, text = {
                        Column {
                            val opts = if (k == "People") (0..6).map { "$it" } else listOf("low", "med", "high")
                            opts.forEach { o -> TextButton({ report = if (k == "People") r.copy(people = o.toInt()) else r.copy(urgency = o); editing = false }) { Text(o) } }
                        }
                    })
                }
                Text("source ${r.source}/${r.model_version}", color = C.dim, fontSize = 11.sp)
                SectionLabel("Case")
                CardBox(bg = C.coordBg) {
                    val target = r.mentions_watch?.takeIf { node.store.get(it) != null }
                    Text(if (target != null) "Adds to #$target" else "New case from your report", color = C.coordText)
                }
            }
        }
    }
}

// ------------------------------------------------------------------ S7 MY TASK overlay
@Composable
fun TaskOverlay(node: Node, t: Task, nav: NavController) {
    val cases by node.store.cases.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().background(Color(0xFF1A0F22)).systemBarsPadding().padding(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("NEW TASK FROM COMMAND", color = C.coordText, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
            if (t.viaHq) { Spacer(Modifier.width(8.dp)); Chip("via HQ", C.coordBg, C.coordText) }
        }
        t.caseId?.let { Text(caseLabel(it), color = C.text, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, fontFamily = Mono, modifier = Modifier.padding(top = 8.dp)) }
        Text(t.brief.lineSequence().first(), color = C.text, fontSize = 28.sp, fontWeight = FontWeight.Black, modifier = Modifier.padding(vertical = 12.dp))
        CardBox(bg = C.coordBg, border = C.coord) {
            Row(verticalAlignment = Alignment.CenterVertically) { SourceDot(if (t.source == "rule") "rule" else "coordinator", true); Text(t.brief, color = C.text, fontSize = 16.sp) }
        }
        Text("${t.watch?.let { cases[it]?.band?.let(::bandWord) } ?: ""} · P${t.priority}", color = C.dim, fontSize = 15.sp, modifier = Modifier.padding(top = 8.dp))
        Spacer(Modifier.weight(1f))
        SecondaryButton("Can't — busy / blocked", height = 64) { node.taskAck("declined") }
        Spacer(Modifier.height(8.dp))
        PrimaryButton("Accept", C.go, height = 84) { node.taskAck("accepted") }
    }
}

// ------------------------------------------------------------------ S10 ALERTS overlay
@Composable
fun AlertOverlay(node: Node, a: Alert, nav: NavController) {
    val stopped = a.kind == "stopped"
    val cases by node.store.cases.collectAsStateWithLifecycle()
    androidx.activity.compose.BackHandler { node.dismissAlert() }
    Column(Modifier.fillMaxSize().background(if (stopped) Color(0xFF4A0000) else Color(0xFF0B3D1E)).systemBarsPadding().padding(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("Alert", color = C.text, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, modifier = Modifier.weight(1f))
            androidx.compose.material3.TextButton(onClick = { node.dismissAlert(); nav.navigate("near") { launchSingleTop = true } }) {
                Text("✕  Back to list", color = C.text, fontSize = 16.sp, fontWeight = FontWeight.Bold)
            }
        }
        Spacer(Modifier.height(40.dp))
        Text(if (stopped) "NEEDS YOU NOW" else "VERY CLOSE", color = if (stopped) C.p1 else C.go, fontSize = 14.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
        Text("#${a.id4}", color = C.text, fontSize = 64.sp, fontWeight = FontWeight.Black, fontFamily = Mono)
        Text(if (stopped) "Stopped responding" else "Call out and listen", color = C.text, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold)
        val ap = cases[a.id4]?.autopilot ?: true
        val cause = if (stopped) a.cause else if (ap) "Autopilot on · command is running this case" else "Autopilot paused for this victim"
        Text(cause, color = C.text, fontSize = 15.sp, modifier = Modifier.padding(top = 12.dp), textAlign = TextAlign.Center)
        if (stopped) Text("Raised to P1 · request_human", color = C.coordText, fontSize = 13.sp, modifier = Modifier.padding(top = 8.dp))
        Spacer(Modifier.weight(1f))
        if (stopped) {
            SecondaryButton("Tell command, I can't") { node.dismissAlert() }
            Spacer(Modifier.height(8.dp))
            PrimaryButton("Go · find", C.p1) { node.dismissAlert(); nav.navigate("finder/${a.id4}") }
        } else {
            SecondaryButton("Play chime on watch") { node.play(a.id4, "CHIME") }
            Spacer(Modifier.height(8.dp))
            SecondaryButton("Open case") { node.dismissAlert(); nav.navigate("victim/${a.id4}") }
            Spacer(Modifier.height(8.dp))
            PrimaryButton("I'm taking over", C.go) { node.dismissAlert(); node.takeOver(a.id4); nav.navigate("victim/${a.id4}") }
        }
    }
}
