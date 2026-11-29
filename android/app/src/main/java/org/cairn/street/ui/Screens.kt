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
    // Home (PHONE_UI S2): header + one hero (task, or calm scanning) + real watches near you + simulated cases collapsed.
    val isReal = { c: org.cairn.street.logic.Case -> c.kind != WatchKind.REPORT && (c.beacon != null || c.lastSeenMs > 0) }
    val bandRank = mapOf("very_close" to 0, "near" to 1, "in_range" to 2)
    val real = (needYou + auto).filter(isReal).sortedWith(compareBy({ if (it.id4 == taskW) 0 else 1 }, { if (needsYou(it, !fresh)) 0 else 1 }, { it.priority }, { bandRank[it.band] ?: 3 }))
    val other = (needYou + auto).filterNot(isReal)
    val otherNeed = other.count { needsYou(it, !fresh) }
    val ctx = androidx.compose.ui.platform.LocalContext.current
    var batt by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { while (true) { batt = ctx.getSystemService(android.os.BatteryManager::class.java).getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY); delay(30_000) } }
    val linkWord = when { real.any { it.gattLinked && it.udpLinked(now) } -> "Bluetooth + Wi-Fi"; real.any { it.gattLinked } -> "Bluetooth"; real.any { it.udpLinked(now) } -> "Wi-Fi"; else -> "none" }
    Column(Modifier.fillMaxSize().background(C.bg).systemBarsPadding()) {
        // ---- header
        Column(Modifier.fillMaxWidth().padding(start = 20.dp, end = 12.dp, top = 12.dp, bottom = 12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("CAIRN", color = C.text, fontSize = 22.sp, fontWeight = FontWeight.Black, letterSpacing = 2.sp)
                Text("  ·  Rescuer P1 · Team ${st.team}", color = C.dim, fontSize = 15.sp, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("$batt%", color = C.dim, fontSize = 12.sp)
                Text("⚙", color = C.text, fontSize = 24.sp, modifier = Modifier.clickable { nav.navigate("settings") }.padding(horizontal = 10.dp, vertical = 4.dp))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 10.dp)) {
                StatusChip(if (cmd.connected) "Command ✓ linked" else "Command · offline", cmd.connected)
                StatusChip("Watch link: $linkWord", linkWord != "none")
                StatusChip("Queue ${cmd.queued}", cmd.queued == 0)
            }
        }
        Box(Modifier.fillMaxWidth().height(1.dp).background(C.divider))
        LazyColumn(Modifier.weight(1f).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp), contentPadding = PaddingValues(vertical = 16.dp)) {
            st.toast?.let { t -> item { CardBox(bg = C.interpBg) { Text(t, color = C.text, fontWeight = FontWeight.Bold) } } }
            if (!cmd.connected) item {
                CardBox(bg = C.offlineBg, border = C.offline) {
                    Text("OUT OF COMMAND RANGE", color = C.offline, fontWeight = FontWeight.ExtraBold, fontSize = 15.sp)
                    Text("Offline: ${cmd.queued} queued · local rules keep victims on autopilot", color = C.text, fontSize = 13.sp)
                }
            }
            // ---- hero
            val task = st.task?.takeIf { it.state == "accepted" }
            item {
                if (task != null) {
                    val tc = task.watch?.let { cases[it] }
                    CardBox(bg = C.coordBg, border = C.coord, modifier = Modifier.clickable { task.watch?.let { nav.navigate("victim/$it") } }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("MY TASK", color = C.coordText, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp, modifier = Modifier.weight(1f))
                            if (task.viaHq) Chip("via HQ", C.coordBg, C.coordText)
                        }
                        Text(task.caseId?.let { "Case $it" } ?: "Team move", color = C.text, fontSize = 30.sp, fontWeight = FontWeight.Black, fontFamily = Mono, modifier = Modifier.padding(top = 4.dp))
                        Text(listOfNotNull(prioWord(task.priority), tc?.let { bandWord(it.band) }).joinToString(" · "), color = C.prio(task.priority), fontSize = 17.sp, fontWeight = FontWeight.ExtraBold)
                        Text(task.brief, color = C.text, fontSize = 15.sp, maxLines = 3, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(vertical = 8.dp))
                        task.watch?.let { w ->
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Box(Modifier.weight(2f)) { PrimaryButton("Open case", C.talk, height = 56) { nav.navigate("victim/$w") } }
                                SecondaryButton("Find", Modifier.weight(1f)) { nav.navigate("finder/$w") }
                            }
                        }
                        Text("Mark reached ✓", color = C.coordText, fontSize = 14.sp, fontWeight = FontWeight.Bold, modifier = Modifier.clickable { node.taskAck("done") }.padding(top = 10.dp, bottom = 2.dp))
                    }
                } else {
                    val pulse = androidx.compose.animation.core.rememberInfiniteTransition(label = "scan")
                    val a by pulse.animateFloat(0.25f, 1f, androidx.compose.animation.core.infiniteRepeatable(androidx.compose.animation.core.tween(1400), androidx.compose.animation.core.RepeatMode.Reverse), label = "a")
                    val nearest = real.minByOrNull { bandRank[it.band] ?: 3 }
                    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(C.surface).padding(vertical = 28.dp, horizontal = 20.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Box(Modifier.size(18.dp).alpha(a).clip(androidx.compose.foundation.shape.CircleShape).background(C.radio))
                        Text("Scanning for watches nearby…", color = C.text, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, modifier = Modifier.padding(top = 14.dp))
                        Text("${real.size} ${if (real.size == 1) "victim" else "victims"} heard", color = C.dim, fontSize = 15.sp, modifier = Modifier.padding(top = 4.dp))
                        nearest?.takeIf { it.band in bandRank }?.let { n ->
                            Text("Closest: #${n.id4} · ${bandWord(n.band)} ${trendArrow(n.trend)}", color = C.radio, fontSize = 15.sp, fontWeight = FontWeight.Bold,
                                modifier = Modifier.padding(top = 10.dp).clickable { nav.navigate("finder/${n.id4}") })
                        }
                    }
                }
            }
            st.linkBusy?.let { b -> item { Text(b, color = C.offline, fontSize = 13.sp) } }
            // ---- real watches near you
            item { SectionLabel("Near you") }
            if (real.isEmpty()) item { Text("No watches heard yet. Walk the area; watches appear here.", color = C.dim, fontSize = 14.sp, modifier = Modifier.padding(vertical = 4.dp)) }
            items(real, key = { it.id4 }) { c ->
                Box(Modifier.animateItem()) {
                    VictimCard(c, st.showSourceDots, !fresh, now,
                        onTap = { nav.navigate("victim/${c.id4}") },
                        onBand = { nav.navigate("finder/${c.id4}") }, onLong = { menuFor = c.id4 }, onReopen = { node.reopen(c.id4) })
                }
            }
            // ---- simulated / reported cases, collapsed
            if (other.isNotEmpty()) {
                item {
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp).clip(RoundedCornerShape(14.dp)).background(C.surface).clickable { showAuto = !showAuto }.padding(horizontal = 16.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("${other.size} simulated / reported cases", color = C.text, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                            Text("exercise · $otherNeed need you · ${other.size - otherNeed} on autopilot", color = C.dim, fontSize = 13.sp)
                        }
                        Text(if (showAuto) "▾" else "▸", color = C.dim, fontSize = 20.sp)
                    }
                }
                if (showAuto) items(other, key = { "o-" + it.id4 }) { c ->
                    VictimCard(c, st.showSourceDots, !fresh, now, onTap = { nav.navigate("victim/${c.id4}") },
                        onBand = { nav.navigate("finder/${c.id4}") }, onLong = { menuFor = c.id4 }, onReopen = { node.reopen(c.id4) })
                }
            }
        }
        if (st.attribution) Text("Judge view: purple = Coordinator · green = Interpreter · blue = radio/sensors · grey = rules", color = C.coordText, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 16.dp))
        Column(Modifier.fillMaxWidth().padding(16.dp)) { OutlineButton("🎙 Hold to report") { nav.navigate("report") } }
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

fun prioWord(p: Int) = when (p) { 1 -> "Life-threatening"; 2 -> "Urgent"; else -> "Stable" }

@Composable
private fun StatusChip(text: String, ok: Boolean) = Text(text, color = if (ok) C.text else C.offline, fontSize = 12.sp, maxLines = 1,
    modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(if (ok) C.surfaceHi else C.offlineBg).padding(horizontal = 8.dp, vertical = 4.dp))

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
