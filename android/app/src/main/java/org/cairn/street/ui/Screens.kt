package org.cairn.street.ui

import android.graphics.Bitmap
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavController
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import kotlinx.coroutines.delay
import org.cairn.street.BuildConfig
import org.cairn.street.Node
import org.cairn.street.logic.Case
import org.cairn.street.logic.WatchKind
import org.cairn.street.model.Questions

// ------------------------------------------------------------------ permissions
@Composable
fun PermissionScreen(onGrant: () -> Unit) = Column(Modifier.fillMaxSize().background(C.bg).systemBarsPadding().padding(16.dp)) {
    Text("CAIRN Street Node", color = C.text, fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
    Spacer(Modifier.height(16.dp))
    CardBox {
        Text("This phone becomes a relay and hotspot for victim watches. It needs:", color = C.text, fontSize = 15.sp)
        listOf("Nearby devices: find, wake and link watches over Bluetooth", "Nearby Wi-Fi: host the local hotspot",
            "Microphone: push-to-talk and voice reports", "Notifications: alerts and the 'CAIRN active' status").forEach {
            Text("• $it", color = C.dim, fontSize = 15.sp, modifier = Modifier.padding(top = 6.dp))
        }
        Text("No location access is used. Nothing is sent to the internet.", color = C.dim, fontSize = 13.sp, modifier = Modifier.padding(top = 10.dp))
    }
    Spacer(Modifier.weight(1f))
    PrimaryButton("Grant permissions", C.go, height = 80, onClick = onGrant)
}

// ------------------------------------------------------------------ S1 START
@Composable
fun StartScreen(node: Node, onStart: () -> Unit) {
    val st by node.status.collectAsStateWithLifecycle()
    val cmd by node.cmd.state.collectAsStateWithLifecycle()
    val hs by node.hotspot.state.collectAsStateWithLifecycle()
    val ready = st.scannerReady && hs.on
    Screen("CAIRN Street Node", "Rescuer P1 · Team ${st.team}", cmd, hs, onTitleLong = null, bottom = {
        PrimaryButton("Start shift", C.go, enabled = ready || hs.error != null, height = 80, onClick = onStart)
    }) {
        Column(Modifier.verticalScroll(rememberScrollState())) {
            Spacer(Modifier.height(12.dp))
            CardBox { Text("Shift not started", color = C.text, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold) }
            SectionLabel("System check")
            CheckRow("Command centre", if (cmd.connected) "linked · ${cmd.peer}" else if (st.ccHost.isBlank()) "not set" else "unreachable", cmd.connected)
            CheckRow("Hotspot", when { hs.on -> "${hs.ssid} · ${hs.band}"; hs.error != null -> hs.error!!; else -> "starting…" }, hs.on)
            CheckRow("Bluetooth scan", if (st.scannerReady) "ready" else "Bluetooth off", st.scannerReady)
            CheckRow("Interpreter", st.modelState, st.modelState.startsWith("interp"))
            CheckRow("Speech on device", if (st.sttOnDevice) "available" else "not available", st.sttOnDevice)
            CheckRow("Phrase pack", st.phraseLangs.joinToString(" · ").uppercase().ifEmpty { "none" }, st.phraseLangs.isNotEmpty())
            CheckRow("HTTP :8000", if (st.httpOn) "serving" else "off", st.httpOn)
            CheckRow("Activation key", if (node.actKey != null) "loaded" else "missing", node.actKey != null)
            CheckRow("Offline queue", "${cmd.queued}", true)
            if (hs.on && hs.ssid != null) {
                SectionLabel("Laptop: join this network")
                CardBox {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Qr("WIFI:T:WPA;S:${hs.ssid};P:${hs.pass};;", 120)
                        Spacer(Modifier.width(12.dp))
                        Column {
                            Text("SSID", color = C.dim, fontSize = 12.sp); Text(hs.ssid!!, color = C.text, fontSize = 15.sp, fontFamily = Mono)
                            Text("Password", color = C.dim, fontSize = 12.sp); Text(hs.pass ?: "", color = C.text, fontSize = 15.sp, fontFamily = Mono)
                            Text("${hs.band ?: ""} ${hs.security ?: ""}", color = C.dim, fontSize = 12.sp)
                        }
                    }
                }
            }
            SectionLabel("If command link drops")
            CardBox { Text("Local rules keep victims on autopilot and the queue syncs when command is back.", color = C.dim, fontSize = 15.sp) }
            SettingsBlock(node)
            Spacer(Modifier.height(16.dp))
        }
    }
}

@Composable
private fun CheckRow(label: String, value: String, ok: Boolean) = Row(Modifier.fillMaxWidth().height(32.dp), verticalAlignment = Alignment.CenterVertically) {
    Box(Modifier.size(8.dp).clip(CircleShape).background(if (ok) C.go else C.offline)); Spacer(Modifier.width(10.dp))
    Text(label, color = C.text, fontSize = 15.sp, modifier = Modifier.weight(1f))
    Text(value, color = if (ok) C.dim else C.offline, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 200.dp))
}

@Composable
fun Qr(text: String, sizeDp: Int) {
    val bmp = remember(text) {
        val m = QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, 256, 256)
        Bitmap.createBitmap(256, 256, Bitmap.Config.RGB_565).apply { for (x in 0 until 256) for (y in 0 until 256) setPixel(x, y, if (m[x, y]) 0xFF000000.toInt() else -1) }
    }
    Image(bmp.asImageBitmap(), "QR", Modifier.size(sizeDp.dp))
}

/** Settings shown on START and on its own page: cc host, fallback hotspot, TTS, source dots. */
@Composable
fun SettingsBlock(node: Node) {
    val st by node.status.collectAsStateWithLifecycle()
    var host by remember { mutableStateOf(st.ccHost) }
    var fbOn by remember { mutableStateOf(node.hotspot.fallbackOn) }
    var ssid by remember { mutableStateOf(node.hotspot.fallbackSsid ?: "") }
    var pass by remember { mutableStateOf("") }
    SectionLabel("Settings")
    CardBox {
        OutlinedTextField(host, { host = it }, label = { Text("Command centre host (IP[:port])") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        TextButton({ node.setCcHost(host.trim()) }) { Text("Save host") }
        Row(verticalAlignment = Alignment.CenterVertically) { Switch(fbOn, { fbOn = it }); Spacer(Modifier.width(8.dp)); Text("Use my normal hotspot", color = C.text) }
        if (fbOn) {
            OutlinedTextField(ssid, { ssid = it }, label = { Text("Hotspot SSID") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(pass, { pass = it }, label = { Text("Hotspot password") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        }
        TextButton({ node.hotspot.setFallback(fbOn, ssid.takeIf { fbOn }, pass.takeIf { fbOn && it.isNotEmpty() }) }) { Text("Apply hotspot setting") }
        Row(verticalAlignment = Alignment.CenterVertically) { Switch(st.ttsOn, node::setTts); Spacer(Modifier.width(8.dp)); Text("Read tasks and alerts aloud", color = C.text) }
        Row(verticalAlignment = Alignment.CenterVertically) { Switch(st.showSourceDots, node::setDots); Spacer(Modifier.width(8.dp)); Text("Show source dots", color = C.text) }
        Row(verticalAlignment = Alignment.CenterVertically) { Switch(st.attribution, { node.toggleAttribution() }); Spacer(Modifier.width(8.dp)); Text("Judge view (attribution)", color = C.text) }
        Text("v${BuildConfig.VERSION_NAME} · node P1", color = C.dim, fontSize = 12.sp)
    }
}

@Composable
fun SettingsScreen(node: Node, nav: NavController) {
    val cmd by node.cmd.state.collectAsStateWithLifecycle(); val hs by node.hotspot.state.collectAsStateWithLifecycle()
    Screen("Settings", null, cmd, hs, onBack = { nav.popBackStack() }) { Column(Modifier.verticalScroll(rememberScrollState())) {
        SettingsBlock(node)
        var confirm by remember { mutableStateOf(false) }
        Spacer(Modifier.height(16.dp))
        SecondaryButton("Reset local data (demo)") { confirm = true }
        if (confirm) AlertDialog(onDismissRequest = { confirm = false }, title = { Text("Reset local data?") },
            text = { Text("Wipes all cases, alerts, tasks, conversations and the offline queue on this phone. Keeps the shift, command centre address, hotspot and scanning.") },
            confirmButton = { TextButton({ node.demoReset("settings"); confirm = false; nav.navigate("near") { launchSingleTop = true } }) { Text("Reset") } },
            dismissButton = { TextButton({ confirm = false }) { Text("Cancel") } })
    } }
}

// ------------------------------------------------------------------ S2 NEAR ME (+ S8 OFFLINE)
@Composable
fun NearMeScreen(node: Node, nav: NavController) {
    val st by node.status.collectAsStateWithLifecycle()
    val cmd by node.cmd.state.collectAsStateWithLifecycle()
    val hs by node.hotspot.state.collectAsStateWithLifecycle()
    val cases by node.store.cases.collectAsStateWithLifecycle()
    var filter by remember { mutableStateOf<Boolean?>(null) }
    var menuFor by remember { mutableStateOf<String?>(null) }
    var showAuto by remember { mutableStateOf(false) }
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) { while (true) { delay(1000); now = System.currentTimeMillis() } }
    val ranked0 = remember(cases, now) { node.store.ranked(now) }
    // CC linked: a case it closed is hidden unless the watch's SOS is still on (then a muted "Reopen?" card)
    val ranked = ranked0.filter { !(closedHere(it, !node.store.coordinatorFresh(now)) && !it.sosActive) }
    val fresh = node.store.coordinatorFresh(now)
    // The watch you're tasked to is pinned first; then real watches before simulated/report-only cases at the same priority.
    val taskW = st.task?.takeIf { it.state == "accepted" || it.state == "new" }?.watch
    val order = compareBy<org.cairn.street.logic.Case>({ if (it.id4 == taskW) 0 else 1 }, { it.priority }, { if (it.beacon != null || it.lastSeenMs > 0) 0 else 1 })
    val needYou = ranked.filter { needsYou(it, !fresh) }.sortedWith(order)
    val auto = ranked.filter { !needsYou(it, !fresh) }.sortedWith(compareBy<org.cairn.street.logic.Case> { closedHere(it, !fresh) }.then(order))
    LaunchedEffect(cmd.connected) { if (cmd.connected && cmd.syncedAt > 0) { node.toast("Synced ${cmd.syncedN}"); delay(3000); node.toast(null) } }
    Screen("Near me", "${st.heard} watches heard" + if (!fresh) " · local ranking" else "", cmd, hs,
        onTitleLong = { nav.navigate("settings") },
        bottom = { OutlineButton("🎙 Hold to report") { nav.navigate("report") } }) {
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp), contentPadding = PaddingValues(vertical = 8.dp)) {
            st.toast?.let { t -> item { CardBox(bg = C.interpBg) { Text(t, color = C.text, fontWeight = FontWeight.Bold) } } }
            if (!cmd.connected) item {
                CardBox(bg = C.offlineBg, border = C.offline) {
                    Text("OUT OF COMMAND RANGE", color = C.offline, fontWeight = FontWeight.ExtraBold, fontSize = 15.sp)
                    Text("Offline: ${cmd.queued} queued · Local coordinator (rules) running", color = C.text, fontSize = 13.sp)
                }
            }
            st.task?.takeIf { it.state == "accepted" }?.let { t -> item {
                CardBox(bg = C.coordBg, border = C.coord, modifier = Modifier.clickable { t.watch?.let { nav.navigate("victim/$it") } }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("MY TASK · P${t.priority}" + (t.caseId?.let { " · " + caseLabel(it) } ?: ""), color = C.coordText, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        if (t.viaHq) { Spacer(Modifier.width(8.dp)); Chip("via HQ", C.coordBg, C.coordText) }
                    }
                    Text(t.brief, color = C.text, fontSize = 15.sp)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        t.watch?.let { w -> SecondaryButton("FIND #$w", Modifier.weight(1f)) { nav.navigate("finder/$w") } }
                        SecondaryButton("Mark reached ✓", Modifier.weight(1f)) { node.taskAck("done") }
                    }
                    t.watch?.let { w -> PrimaryButton("Open case / Talk", C.talk, height = 52) { nav.navigate("victim/$w") } }
                    Row {
                    }
                    Text("Autopilot cases won't interrupt you during this task.", color = C.dim, fontSize = 12.sp)
                }
            } }
            st.linkBusy?.let { b -> item { Text(b, color = C.offline, fontSize = 13.sp) } }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    SplitTile("${needYou.size} need you", C.p1, filter == true, Modifier.weight(1f)) { filter = if (filter == true) null else true }
                    SplitTile("${auto.size} on autopilot", C.dim, filter == false, Modifier.weight(1f)) { filter = if (filter == false) null else false }
                }
                Text("scan ${if (st.lastScanMs > 0) "${(now - st.lastScanMs) / 1000} s ago" else "–"} · ${if (cmd.connected) "synced" else "offline"} · ${cmd.queued} queued",
                    color = C.dim, fontSize = 12.sp, modifier = Modifier.padding(top = 6.dp))
            }
            val shown = when (filter) { true -> needYou; false -> auto; null -> needYou + auto.take(if (showAuto) 100 else 4) }
            items(shown, key = { it.id4 }) { c ->
                Box(Modifier.animateItem()) {
                    VictimCard(c, st.showSourceDots, !fresh, now,
                        onTap = { nav.navigate("victim/${c.id4}") },   // case screen always; it offers "Link watch" when not linked
                        onBand = { nav.navigate("finder/${c.id4}") }, onLong = { menuFor = c.id4 }, onReopen = { node.reopen(c.id4) })
                }
            }
            if (filter == null && !showAuto && auto.size > 4) item {
                Text("+ ${auto.size - 4} more on autopilot", color = C.dim, modifier = Modifier.clickable { showAuto = true }.padding(12.dp))
            }
            if (ranked.isEmpty()) item { Text("No watches heard yet. Walk the area; beacons appear here.", color = C.dim, modifier = Modifier.padding(16.dp)) }
        }
        if (st.attribution) Text("Judge view: purple = Coordinator · green = Interpreter · blue = radio/sensors · grey = rules", color = C.coordText, fontSize = 12.sp)
    }
    menuFor?.let { id ->
        var confirmDisarm by remember { mutableStateOf(false) }
        AlertDialog(onDismissRequest = { menuFor = null }, containerColor = C.surface, confirmButton = {}, title = { Text("#$id") }, text = {
            Column {
                TextButton({ menuFor = null; nav.navigate("finder/$id") }) { Text("Find") }
                TextButton({ menuFor = null; node.ask(id, "ARE_YOU_OK") }) { Text("Ask: Are you okay?") }
                TextButton({ menuFor = null; node.mute(id) }) { Text("Mute 5 min") }
                TextButton({ menuFor = null; if (!node.syncPhrases(id)) node.toast("Needs Wi-Fi link") }) { Text("Sync phrases (setup)") }
                TextButton({ menuFor = null; if (!node.requestHistory(id)) node.toast("Not linked") }) { Text("Get history (60 s)") }
                TextButton({ confirmDisarm = true }) { Text("Disarm watch (debug)", color = C.dim) }
            }
        })
        if (confirmDisarm) AlertDialog(onDismissRequest = { confirmDisarm = false }, title = { Text("Disarm #$id?") },
            text = { Text("The watch goes back to DORMANT. Debug only.") },
            confirmButton = { TextButton({ node.disarm(id); confirmDisarm = false; menuFor = null }) { Text("Disarm") } },
            dismissButton = { TextButton({ confirmDisarm = false }) { Text("Cancel") } })
    }
}

/** With the CC linked, its case_view is the truth: a case it closed doesn't need you (until a new SOS). Offline: local rules. */
fun closedHere(c: Case, local: Boolean) = c.closedByCmd && !local
fun needsYou(c: Case, local: Boolean = false) = !closedHere(c, local) && (c.needsHuman || c.missedCheckins >= 2)

@Composable
private fun SplitTile(text: String, color: Color, selected: Boolean, modifier: Modifier, onClick: () -> Unit) =
    Box(modifier.height(48.dp).clip(RoundedCornerShape(12.dp)).background(if (color == C.p1) Color(0xFF3A1414) else C.surfaceHi)
        .let { if (selected) it.border(2.dp, color, RoundedCornerShape(12.dp)) else it }.clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Text(text, color = if (color == C.p1) C.p1 else C.text, fontWeight = FontWeight.ExtraBold, fontSize = 16.sp)
    }

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun VictimCard(c: Case, dots: Boolean, local: Boolean, now: Long, onTap: () -> Unit, onBand: () -> Unit, onLong: () -> Unit, onReopen: () -> Unit = {}) {
    val ny = needsYou(c, local)
    val closed = closedHere(c, local)
    Row(Modifier.fillMaxWidth().alpha(if (closed) 0.6f else 1f).clip(RoundedCornerShape(16.dp)).background(C.surface)
        .let { if (ny) it.border(2.dp, C.p1, RoundedCornerShape(16.dp)) else it }
        .combinedClickable(onClick = onTap, onLongClick = onLong).height(IntrinsicSize.Min)) {
        Box(Modifier.width(6.dp).fillMaxHeight().background(C.prio(c.priority)))
        Column(Modifier.padding(horizontal = 12.dp, vertical = 10.dp).weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Chip("P${c.priority}", C.prio(c.priority), Color.Black)
                Spacer(Modifier.width(8.dp))
                Text("#${c.id4}", color = C.text, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold, fontFamily = Mono)
                Spacer(Modifier.weight(1f))
                when {
                    ny -> Chip("NEEDS YOU", C.p1, Color.Black)
                    closed -> Chip("CLOSED BY COMMAND", C.surfaceHi, C.dim)
                    c.kind == WatchKind.DORMANT -> Chip("DORMANT", C.surfaceHi, C.p2)
                    c.kind == WatchKind.LEGACY -> Chip("LEGACY", C.surfaceHi, C.dim)
                    c.kind == WatchKind.REPORT -> Chip("REPORT", C.surfaceHi, C.dim)
                    c.autopilot -> Text("AUTOPILOT", color = C.dim, fontSize = 12.sp, modifier = Modifier.border(1.dp, C.dim, RoundedCornerShape(6.dp)).padding(horizontal = 6.dp, vertical = 2.dp))
                    else -> Chip("MANUAL", C.surfaceHi, C.text)
                }
            }
            if (c.kind != WatchKind.REPORT) Row(Modifier.clickable(onClick = onBand).padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                SourceDot("sensor", dots); Bars(c.bars); Spacer(Modifier.width(10.dp))
                Text(bandWord(c.band), color = C.text, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold)
                Spacer(Modifier.width(8.dp)); Text(trendArrow(c.trend), color = C.radio, fontSize = 20.sp)
                if (c.linked(now)) { Spacer(Modifier.width(8.dp)); Chip(if (c.gattLinked) "BLE" else "Wi-Fi", C.interpBg, C.go) }
                if (c.lost) { Spacer(Modifier.width(8.dp)); Text("lost", color = C.dim, fontSize = 13.sp) }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                SourceDot(if (c.reasonSource == "coordinator") "coordinator" else "rule", dots)
                Text((if (local && c.reasonSource == "rule" && !c.reason.startsWith("[local]")) "[local] " else "") + c.reason,
                    color = if (c.reasonSource == "coordinator") C.coordText else C.dim, fontSize = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            if (closed) Row(verticalAlignment = Alignment.CenterVertically) {
                Text(if (c.sosActive) "Closed by command · SOS still on" else "Closed by command", color = C.dim, fontSize = 14.sp, modifier = Modifier.weight(1f))
                if (c.sosActive) androidx.compose.material3.TextButton(onClick = onReopen) { Text("Reopen?", color = C.p2, fontWeight = FontWeight.Bold) }
            }
            if (c.checkinFlag) Text("check-in due", color = C.p2, fontSize = 13.sp)
            if (c.fromReport) Text("NEW · from your report", color = C.interpText, fontSize = 12.sp)
        }
    }
}

// ------------------------------------------------------------------ S3 FINDER
@Composable
fun FinderScreen(node: Node, id: String, nav: NavController) {
    val cmd by node.cmd.state.collectAsStateWithLifecycle(); val hs by node.hotspot.state.collectAsStateWithLifecycle()
    val st by node.status.collectAsStateWithLifecycle()
    val cases by node.store.cases.collectAsStateWithLifecycle()
    val c = cases[id] ?: Case(id)
    val period = when (c.band) { "very_close" -> 600; "near" -> 1200; else -> 2000 }
    val pulse by rememberInfiniteTransition(label = "p").animateFloat(0.4f, 1f, infiniteRepeatable(tween(period / 2), RepeatMode.Reverse), label = "a")
    Screen("Find #$id", "P${c.priority} · ${c.lang?.uppercase() ?: "–"}", cmd, hs, onBack = { nav.popBackStack() }, bottom = {
        st.activationMsg?.let { Text(it, color = C.p2, fontSize = 13.sp) }
        PrimaryButton("Activate dormant watches", C.p2) { node.activateDormant() }
    }) {
        Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
            Canvas(Modifier.size(300.dp)) {
                val radii = listOf(150.dp, 104.dp, 58.dp).map { it.toPx() }
                val active = when (c.band) { "very_close" -> 2; "near" -> 1; "in_range" -> 0; else -> -1 }
                radii.forEachIndexed { i, r ->
                    drawCircle(if (i == active) C.radio else C.ring, r - 3.dp.toPx(), style = Stroke(if (i == active) 6.dp.toPx() else 3.dp.toPx()))
                    if (i == active) drawCircle(C.radio.copy(alpha = pulse), 6.dp.toPx(), center.copy(y = center.y - r + 3.dp.toPx()))
                }
            }
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(bandWord(c.band), color = C.text, fontSize = 44.sp, fontWeight = FontWeight.Black)
                Text(trendWord(c.trend), color = C.radio, fontSize = 30.sp)
            }
        }
        Text("Walk toward the stronger signal.", color = C.dim, fontSize = 17.sp, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp))
    }
}

// ------------------------------------------------------------------ S9 LINKING
@Composable
fun LinkingScreen(node: Node, id: String, nav: NavController) {
    val cmd by node.cmd.state.collectAsStateWithLifecycle(); val hs by node.hotspot.state.collectAsStateWithLifecycle()
    val st by node.status.collectAsStateWithLifecycle()
    LaunchedEffect(id) { node.link(id) }
    val lp = st.linkProgress?.takeIf { it.id4 == id }
    val done = lp?.step == 3
    LaunchedEffect(done) { if (done) { delay(2000); node.clearLinkProgress(); nav.navigate("victim/$id") { popUpTo("near") } } }
    Screen("Linking #$id", null, cmd, hs, onBack = { node.clearLinkProgress(); nav.popBackStack() }, bottom = {
        if (lp?.failed == true || (lp != null && lp.step >= 1 && !done)) SecondaryButton("Use Bluetooth only") { node.clearLinkProgress(); nav.navigate("victim/$id") { popUpTo("near") } }
        if (lp?.failed == true) PrimaryButton("Retry", C.go) { node.unlink(id); node.link(id) }
        else SecondaryButton("Cancel") { node.unlink(id); node.clearLinkProgress(); nav.popBackStack() }
    }) {
        if (done) Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
            Box(Modifier.size(140.dp).clip(RoundedCornerShape(24.dp)).background(C.go), contentAlignment = Alignment.Center) { Text("✓", fontSize = 80.sp, color = Color.Black) }
            Text("#$id linked", color = C.text, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold, modifier = Modifier.padding(top = 16.dp))
        } else Column(Modifier.padding(top = 24.dp)) {
            Text("Connecting…", color = C.text, fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
            Spacer(Modifier.height(16.dp))
            CardBox {
                listOf("Bluetooth connect", "Send hotspot details", "Watch joins Wi-Fi", "Linked").forEachIndexed { i, s ->
                    val step = lp?.step ?: 0
                    Text((if (i < step) "✓ " else if (i == step) "• " else "  ") + s, color = if (i <= step) C.text else C.dim, fontSize = 17.sp, modifier = Modifier.padding(vertical = 8.dp))
                }
                lp?.note?.let { Text(it, color = C.offline, fontSize = 13.sp) }
                Text("Timeout 15 s per step", color = C.dim, fontSize = 12.sp)
            }
        }
    }
}
