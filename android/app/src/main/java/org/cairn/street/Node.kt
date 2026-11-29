package org.cairn.street

import android.content.Context
import android.os.Handler
import android.os.Looper
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.serialization.json.*
import org.cairn.street.audio.Player
import org.cairn.street.audio.Wav
import org.cairn.street.ble.*
import org.cairn.street.db.CairnDb
import org.cairn.street.db.OfficialUpdate
import org.cairn.street.db.UpdateSent
import org.cairn.street.http.StreetHttp
import org.cairn.street.logic.*
import org.cairn.street.model.*
import org.cairn.street.net.CmdLink
import org.cairn.street.net.Envelope
import org.cairn.street.speech.Speech
import org.cairn.street.wifi.Hotspot
import org.cairn.street.wifi.UdpLink
import java.io.File
import java.util.concurrent.ConcurrentHashMap

data class LinkProgress(val id4: String, val step: Int, val failed: Boolean = false, val note: String? = null) // 0 BLE,1 creds,2 wifi,3 linked

data class AppStatus(
    val shiftStarted: Boolean = false,
    val heard: Int = 0,
    val lastScanMs: Long = 0,
    val scannerReady: Boolean = false,
    val sttOnDevice: Boolean = false,
    val phraseLangs: List<String> = emptyList(),
    val httpOn: Boolean = false,
    val task: Task? = null,
    val alerts: List<Alert> = emptyList(),
    val toast: String? = null,
    val linkProgress: LinkProgress? = null,
    val linkBusy: String? = null,
    val ttsOn: Boolean = true,
    val ccHost: String = "",
    val team: String = "2",
    val attribution: Boolean = false,
    val showSourceDots: Boolean = true,
    val activationMsg: String? = null,
    val recording: Boolean = false,
    val modelState: String = "rule-v1 (no model file)",
)

const val DEFAULT_CC = "127.0.0.1:8001"
val CLOSED_STATES = setOf("closed", "resolved", "rescued", "done", "cancelled", "canceled")

/** The street node. One instance per process (CairnApp). Radio callbacks only post into here. */
class Node(private val ctx: Context) {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val main = Handler(Looper.getMainLooper())
    private val prefs = ctx.getSharedPreferences("cairn", Context.MODE_PRIVATE)
    val db = CairnDb.open(ctx)
    val store = CaseStore()
    val status = MutableStateFlow(AppStatus(ccHost = prefs.getString("cc_host", null)?.takeIf { it.isNotBlank() } ?: DEFAULT_CC,
        ttsOn = prefs.getBoolean("tts_on", true), shiftStarted = prefs.getBoolean("shift", false), showSourceDots = prefs.getBoolean("dots", true)))
    val hotspot = Hotspot(ctx)
    val speech: Speech by lazy { Speech(ctx) }
    var interpreter: Interpreter = RuleInterpreter
    var coordinator: Coordinator = RuleCoordinator

    private val trackers = ConcurrentHashMap<String, ProximityTracker>()
    private val addresses = ConcurrentHashMap<String, String>()
    private val gatt = ConcurrentHashMap<String, GattLink>()
    private val ipToId = ConcurrentHashMap<String, String>()
    private val lastBeaconUp = ConcurrentHashMap<String, Pair<Long, List<Any>>>()
    private val lastProxSent = ConcurrentHashMap<String, Pair<Long, String>>()
    private val lastAdvMs = ConcurrentHashMap<String, Long>()
    private val joinRetries = ConcurrentHashMap<String, Int>()
    private val dedup = LineDedup()
    private var clockOffsetS = 0L
    private var reportN = 0
    private val pendingLinks = ArrayDeque<String>()

    val scanner = Scanner(ctx) { a, addr, rssi -> onAdvert(a, addr, rssi) }
    private val udp = UdpLink(ctx, scope) { ip, line -> onUdp(ip, line) }
    val http = StreetHttp(ctx, ::onVictimClip, ::onHistory).also { h -> h.onClipFetched = { id -> clipFetched[id] = System.currentTimeMillis() } }
    private val clipFetched = ConcurrentHashMap<String, Long>()
    val cmd = CmdLink(scope, db.outbox(), ::onCmd)
    private val activator = Activator(ctx, scope)
    private var started = false

    fun nowS() = System.currentTimeMillis() / 1000 + clockOffsetS
    val actKey: ByteArray? get() = Activation.parseKey(BuildConfig.CAIRN_ACT_KEY)

    // ---------------------------------------------------------------- lifecycle
    fun start() {
        if (started) return
        started = true
        scanner.start(true)
        hotspot.start()
        udp.start()
        // 60 s read timeout: the watch uploads ~256 KB slowly over power-save Wi-Fi
        runCatching { http.start(60_000, false) }.onFailure { L.w("http start", it) }
        cmd.start(status.value.ccHost)
        status.update { it.copy(httpOn = http.isAlive, phraseLangs = http.phraseLangs(), scannerReady = scanner.ready) }
        main.post { status.update { it.copy(sttOnDevice = speech.onDeviceAvailable) } }
        scope.launch { tickLoop() }
        loadModel()
        scope.launch { hotspot.state.collect { h -> if (h.on) gatt.values.filter { it.state == "linked" }.forEach { sendJoin(it.id4) } } }
    }

    // During a shift the scan stays LOW_LATENCY with screen off / app in background (the service holds a wake lock).
    fun setForeground(fg: Boolean) = scanner.start(fg || status.value.shiftStarted)

    private var lastScanRestartMs = 0L
    fun scanWatchdog() {
        val now = System.currentTimeMillis()
        val quiet = now - scanner.lastResultMs > 30_000
        if ((!scanner.isRunning || quiet) && now - lastScanRestartMs > 60_000) {   // Android allows ≤5 scan starts / 30 s
            lastScanRestartMs = now
            L.i("scan watchdog: running=${scanner.isRunning} quiet=${(now - scanner.lastResultMs) / 1000}s → restart")
            scanner.restart(status.value.shiftStarted)
        }
    }
    fun startShift() { prefs.edit().putBoolean("shift", true).apply(); status.update { it.copy(shiftStarted = true) }; scanner.start(true) }
    fun setCcHost(h0: String) { val h = h0.trim().ifBlank { DEFAULT_CC }; prefs.edit().putString("cc_host", h).commit(); status.update { it.copy(ccHost = h) }; cmd.start(h) }
    fun setTts(on: Boolean) { prefs.edit().putBoolean("tts_on", on).apply(); status.update { it.copy(ttsOn = on) } }
    fun setDots(on: Boolean) { prefs.edit().putBoolean("dots", on).apply(); status.update { it.copy(showSourceDots = on) } }
    fun toggleAttribution() = status.update { it.copy(attribution = !it.attribution) }
    fun toast(t: String?) = status.update { it.copy(toast = t) }

    private suspend fun tickLoop() {
        while (true) {
            delay(1000)
            val now = System.currentTimeMillis()
            store.cases.value.values.forEach { c ->
                trackers[c.id4]?.let { t ->
                    t.tick(now)
                    if (t.band != c.band) store.mutate(c.id4) { it.copy(band = t.band, trend = t.trend) }
                }
                if (c.kind != WatchKind.REPORT && now - c.lastSeenMs > 60_000 && !c.lost && c.lastSeenMs > 0 && !c.linked(now))
                    store.mutate(c.id4) { it.copy(lost = true) }
                // check-in timers (set_checkin)
                c.checkinDueS?.let { due ->
                    if (nowS() >= due) {
                        if (c.linked(now)) { sendToWatch(c.id4, Cmd.checkin()); store.mutate(c.id4) { it.copy(checkinDueS = null, checkinFlag = false) } }
                        else store.mutate(c.id4) { it.copy(checkinFlag = true) }
                    }
                }
                updateLocalPriority(c.id4)
                checkAlerts(c.id4, now)
            }
            if (now / 1000 % 5 == 0L) {
                if (!cmd.state.value.connected) store.cases.value.values.filter { it.linked(now) }.forEach { runLocal(it.id4, CoordEvent.Tick) }
                rebroadcastUpdates()
            }
            status.update { it.copy(heard = store.cases.value.values.count { c -> !c.lost && c.kind != WatchKind.REPORT }, lastScanMs = scanner.lastResultMs, scannerReady = scanner.ready) }
        }
    }

    // ---------------------------------------------------------------- on-device Interpreter (S12)
    /** Newest Interpreter wins; older files stay as fallback. (file name, model_version) */
    private val modelCandidates = listOf("interp-s3.gguf" to "interp-s3", "interp.gguf" to "interp-s2-q8_0")
    private val modelChoice get() = modelCandidates.map { (n, v) -> File(ctx.getExternalFilesDir("models"), n) to v }.firstOrNull { it.first.exists() }
    val modelFile: File get() = modelChoice?.first ?: File(ctx.getExternalFilesDir("models"), "interp.gguf")
    private var modelHandle = 0L

    /** Loads models/interp.gguf (pushed with adb) into llama.cpp; keeps rule-v1 if absent or failing. */
    fun loadModel() = scope.launch(Dispatchers.IO) {
        val f = modelFile
        if (!LlamaBridge.available) { status.update { it.copy(modelState = "rule-v1 (native lib missing)") }; return@launch }
        if (!f.exists()) { status.update { it.copy(modelState = "rule-v1 (push models/interp.gguf)") }; return@launch }
        status.update { it.copy(modelState = "loading ${f.length() / 1_000_000} MB…") }
        val sys = ctx.assets.open("interp_system_prompt.txt").bufferedReader().readText()
        val t0 = System.currentTimeMillis()
        val h = runCatching { LlamaBridge.nativeLoad(f.absolutePath, QwenChat.prefix(sys), 4096, 4) }.getOrElse { L.w("model load", it); 0L }
        if (h == 0L) { status.update { it.copy(modelState = "rule-v1 (model load failed)") }; return@launch }
        modelHandle = h
        val ver = modelChoice?.second ?: "interp"
        interpreter = ModelInterpreter(h, ver)
        val ms = System.currentTimeMillis() - t0
        L.i("model $ver loaded in $ms ms")
        status.update { it.copy(modelState = "$ver loaded (${ms / 1000} s)") }
    }

    /** Runs the S9 cases (assets/interpreter_cases.json) through the current interpreter; logs pass/fail + latency. */
    fun modelSelfTest() = scope.launch(Dispatchers.Default) {
        val cases = Json.parseToJsonElement(ctx.assets.open("interpreter_cases.json").bufferedReader().readText()).jsonObject
        var pass = 0; var total = 0; val lat = mutableListOf<Long>()
        var vPass = 0
        fun check(label: String, out: JsonObject, case: JsonObject) {
            total++
            val bad = CaseMatch.mismatches(out, case)
            if (bad.isEmpty()) { pass++; if (label.startsWith("victim")) vPass++ } else L.i("selftest FAIL $label: ${bad.joinToString { "$it=${out[it]}" }} (case ${case["expect"]})")
        }
        for (c in cases["victim"]!!.jsonArray) {
            val o = c.jsonObject; val t0 = System.currentTimeMillis()
            val out = interpreter.victim(o["asked"]?.jsonPrimitive?.contentOrNull, o["transcript"]!!.jsonPrimitive.content, o["lang_hint"]?.jsonPrimitive?.contentOrNull).toJson()
            lat += System.currentTimeMillis() - t0
            check("victim '${o["transcript"]!!.jsonPrimitive.content}' src=${out["source"]}", out, o)
        }
        for (c in cases["rescuer"]!!.jsonArray) {
            val o = c.jsonObject; val t0 = System.currentTimeMillis()
            val out = interpreter.rescuer(o["transcript"]!!.jsonPrimitive.content).toJson()
            lat += System.currentTimeMillis() - t0
            check("rescuer '${o["transcript"]!!.jsonPrimitive.content}' src=${out["source"]}", out, o)
        }
        lat.sort()
        L.i("selftest DONE ${interpreter.javaClass.simpleName}: $pass/$total cases pass (victim $vPass/20, rescuer ${pass - vPass}/20), latency median ${lat[lat.size / 2]} ms, max ${lat.last()} ms")
    }

    // ---------------------------------------------------------------- discovery (S2/S3)
    private fun onAdvert(a: Advert, address: String, rssi: Int) {
        val now = System.currentTimeMillis()
        when (a) {
            is Advert.V1 -> {
                val b = a.beacon; val id = b.id4
                addresses[id] = address; lastAdvMs[id] = now
                val t = trackers.getOrPut(id) { ProximityTracker() }; t.txPower1m = b.txPower1m; t.add(rssi, now)
                var prev = store.get(id)
                // One rule: every watch boot (beacon seq drops, not a 255→0 wrap) or new SOS press is a NEW incident.
                val saved = savedClosed[id]?.split(',')
                val lastS = lastSeqSeen[id] ?: saved?.getOrNull(1)?.toIntOrNull()?.takeIf { it >= 0 }
                lastSeqSeen[id] = b.seq
                val rebooted = lastS != null && b.seq < lastS && !(lastS >= 240 && b.seq <= 15)
                val newPress = prev?.beacon?.let { pb -> b.sosCount > pb.sosCount } ?: false
                if (rebooted || newPress) { newIncident(id, if (rebooted) "watch rebooted (seq $lastS→${b.seq})" else "new SOS press (${prev?.beacon?.sosCount}→${b.sosCount})"); prev = store.get(id) }
                if (prev?.closedByCmd != true) savedClosed[id]?.split(',')?.let { p ->
                    closedCases.add(id)
                    store.mutate(id) { it.copy(closedByCmd = true, closedSosCount = p[0].toIntOrNull() ?: 0, closedBeaconSeq = p[1].toIntOrNull() ?: 0,
                        closedSosOn = p[2].toBoolean(), needsHuman = false) }
                    prev = store.get(id)
                }
                if (prev?.closedByCmd == true) {
                    if (prev.closedBeaconSeq < 0) store.mutate(id) { it.copy(closedSosCount = b.sosCount, closedSosOn = b.sosActive, closedBeaconSeq = b.seq) }
                    val newSos = prev.closedBeaconSeq >= 0 && b.sosCount > prev.closedSosCount || (b.sosActive && !prev.closedSosOn)
                    if (newSos) {
                        L.i("$id new SOS after command closed the case (count ${prev.closedSosCount}→${b.sosCount}, seq ${prev.closedBeaconSeq}→${b.seq})")
                        closedCases.remove(id); forgetClosed(id); newSosSinceClose.add(id)
                        store.mutate(id) { it.copy(closedByCmd = false).withEvent("Watch", "new SOS after close", "sensor") }
                    } else {
                        store.mutate(id) { it.copy(closedSosOn = it.closedSosOn && b.sosActive, closedBeaconSeq = b.seq) }
                        store.get(id)?.let { c -> saveClosed(id, "${c.closedSosCount},${c.closedBeaconSeq},${c.closedSosOn}") }
                    }
                }
                store.mutate(id) { it.copy(kind = WatchKind.V1, beacon = b, rssi = t.smoothedRssi, bars = t.bars(), band = t.band, trend = t.trend, lastSeenMs = now, lost = false) }
                // beacon up: 1 per 5 s, or immediately on a significant change
                val last = lastBeaconUp[id]
                val sig = b.significantKey()
                if (last == null || now - last.first >= 5000 || last.second != sig) {
                    lastBeaconUp[id] = now to sig
                    cmd.send("beacon", b.toJson(rssi, now / 1000), latestKey = id)
                    if (last?.second != sig && !cmd.state.value.connected) runLocal(id, CoordEvent.Beacon)
                }
                maybeProx(id, t, now)
                if (prev?.band != t.band) L.i("$id band ${prev?.band} → ${t.band}")
            }
            is Advert.Dormant -> {
                addresses["D" + a.id4] = address
                val t = trackers.getOrPut(a.id4) { ProximityTracker() }; t.add(rssi, now)
                store.mutate(a.id4) { it.copy(kind = if (it.beacon != null && now - it.lastSeenMs < 5000) it.kind else WatchKind.DORMANT,
                    rssi = t.smoothedRssi, bars = t.bars(), band = t.band, trend = t.trend, lastSeenMs = now, lost = false) }
            }
            is Advert.Legacy -> {
                addresses[a.id] = address
                val t = trackers.getOrPut(a.id) { ProximityTracker() }; t.add(rssi, now)
                store.mutate(a.id) { it.copy(kind = WatchKind.LEGACY, rssi = t.smoothedRssi, bars = t.bars(), band = t.band, trend = t.trend, lastSeenMs = now, lost = false,
                    reason = if (it.reason.isEmpty()) "legacy watch (fields unknown)" else it.reason) }
            }
            is Advert.OtherCairn -> {}
        }
    }

    /** GATT link RSSI while connected (watch may stop advertising). Beacons still win when heard. */
    private fun onLinkRssi(id: String, r: Int) {
        val now = System.currentTimeMillis()
        if (now - (lastAdvMs[id] ?: 0) < 3000 || store.get(id) == null) return
        val t = trackers.getOrPut(id) { ProximityTracker() }; t.add(r, now)
        store.mutate(id) { it.copy(rssi = t.smoothedRssi, bars = t.bars(), band = t.band, trend = t.trend, lastSeenMs = now, lost = false) }
        maybeProx(id, t, now)
    }

    private fun maybeProx(id: String, t: ProximityTracker, now: Long) {
        if (gatt[id]?.state != "linked" || t.band == "unknown") return
        val lp = lastProxSent[id]
        if ((lp == null || lp.second != t.band) && (lp == null || now - lp.first >= 5000)) {
            lastProxSent[id] = now to t.band
            scope.launch { gatt[id]?.send(Cmd.prox(t.band)) }
        }
    }

    private fun updateLocalPriority(id: String) {
        if (store.coordinatorFresh()) return
        val c = store.get(id) ?: return
        if (c.kind == WatchKind.REPORT || c.kind == WatchKind.LEGACY) return
        val p = RuleCoordinator.priority(c.toInput())
        val reason = localReason(c)
        if (p != c.priority || reason != c.reason || c.reasonSource != "rule")
            store.mutate(id) { it.copy(priority = minOf(p, if (it.reasonSource == "rule") p else it.priority), reason = reason, reasonSource = "rule") }
    }

    private fun localReason(c: Case): String = buildList {
        if (c.sosActive) add("SOS")
        if (c.beacon?.needsAttention == true) add("needs attention")
        if (c.snapshot?.fallRecent == true || c.beacon?.fallRecent == true) add("fall")
        if (c.missedCheckins >= 2) add("missed ${c.missedCheckins} check-ins")
        if ((c.snapshot?.bodyState ?: c.beacon?.bodyState) == "still_long") add("still ${(c.stillS ?: 0) / 60} min")
        if (c.hrTrend == 1 && (c.hrBpm ?: 0) > 110) add("HR ${c.hrBpm} rising")
        if (c.lastAskAnswer != null) add("answered ${c.lastAskQid?.lowercase()?.replace('_', ' ')}: ${c.lastAskAnswer}")
        if (c.kind == WatchKind.DORMANT) add("dormant watch")
    }.joinToString(" · ").ifEmpty { "calm" }

    // ---------------------------------------------------------------- linking (S4/S5)
    fun link(id4: String, forced: Boolean = true) {
        val address = addresses[id4] ?: return toast("#$id4 not heard yet")
        gatt[id4]?.let { if (it.state == "linked" || it.state == "connecting") return }
        val active = gatt.values.filter { it.state == "linked" || it.state == "connecting" }
        if (active.size >= 2) {
            val victim = active.filter { !it.busy }.minByOrNull { it.lastUseMs }
            if (victim == null) {
                if (id4 !in pendingLinks) pendingLinks.addLast(id4)
                status.update { it.copy(linkBusy = "link busy: 2 watches linked") }; return
            }
            L.i("dropping LRU gatt ${victim.id4}"); victim.close(); gatt.remove(victim.id4)
        }
        status.update { it.copy(linkProgress = LinkProgress(id4, 0), linkBusy = null) }
        val g = GattLink(ctx, id4, address, scope, ::onWatchLine,
            onState = { id, s ->
                store.mutate(id) { it.copy(gattState = s, gattLinked = s == "linked") }
                if (s == "failed") status.update { st -> if (st.linkProgress?.id4 == id) st.copy(linkProgress = st.linkProgress.copy(failed = true, note = "Bluetooth connect failed")) else st }
                if (s == "idle" || s == "failed") { gatt.remove(id); pendingLinks.removeFirstOrNull()?.let { link(it) } }
            },
            onInfo = { id, info -> store.mutate(id) { it.copy(info = info) }; L.i("info $id $info") })
        g.onRssi = { id, r -> onLinkRssi(id, r) }
        g.onReady = {
            scope.launch {
                g.send(Cmd.hello()); g.send(Cmd.time(nowS()))
                store.mutate(id4) { it.withEvent("System", "Bluetooth linked", "radio") }
                status.update { it.copy(linkProgress = LinkProgress(id4, 1)) }
                sendJoin(id4)
            }
        }
        gatt[id4] = g
        g.connect()
    }

    private suspend fun sendJoin(id4: String) {
        val h = hotspot.state.value
        if (!h.on || h.ssid == null || h.pass == null) {
            status.update { st -> if (st.linkProgress?.id4 == id4) st.copy(linkProgress = LinkProgress(id4, 1, note = "no hotspot: Bluetooth only")) else st }
            return
        }
        val ok = gatt[id4]?.send(Cmd.join(h.ssid, h.pass)) ?: false
        status.update { st -> if (st.linkProgress?.id4 == id4) st.copy(linkProgress = LinkProgress(id4, if (ok) 2 else 1, failed = !ok)) else st }
        scope.launch {
            delay(15_000)
            status.update { st -> val lp = st.linkProgress; if (lp?.id4 == id4 && lp.step == 2) st.copy(linkProgress = lp.copy(failed = true, note = "watch did not join Wi-Fi; BLE still usable")) else st }
        }
    }

    fun unlink(id4: String) { gatt.remove(id4)?.close() }
    fun clearLinkProgress() = status.update { it.copy(linkProgress = null) }

    /** Prefer GATT, else UDP. Returns false with no link. */
    fun sendToWatch(id4: String, text: String): Boolean {
        val c = store.get(id4)
        val g = gatt[id4]
        if (g != null && g.state == "linked") { scope.launch { if (!g.send(text)) c?.udpIp?.let { udp.send(it, text) } }; return true }
        if (c != null && c.udpLinked()) { udp.send(c.udpIp!!, text); L.i("udp $id4 > ${text.lineSequence().first()}"); return true }
        return false
    }

    private fun onUdp(ip: String, line: String) {
        val parsed = WatchLine.parse(line)
        if (parsed is WatchLine.Hello) {
            ipToId[ip] = parsed.id4
            val first = store.get(parsed.id4)?.udpIp != ip
            udp.send(ip, "ACK")
            store.mutate(parsed.id4) { it.copy(udpIp = ip, udpLastMs = System.currentTimeMillis(), wifiIp = ip) }
            if (first) L.i("udp HELLO ${parsed.id4} $ip → ACK")
            return
        }
        val id = ipToId[ip] ?: (parsed as? WatchLine.Snap)?.snapshot?.deviceId ?: return
        ipToId[ip] = id
        store.mutate(id) { it.copy(udpIp = ip, udpLastMs = System.currentTimeMillis()) }
        onWatchLine(id, line)
    }

    private fun onWatchLine(id4: String, line: String) {
        val now = System.currentTimeMillis()
        when (val p = WatchLine.parse(line)) {
            is WatchLine.Snap -> {
                if (!dedup.snapshotIsNew(id4, p.snapshot.seq)) return
                L.i("SNAP $id4 ${p.snapshot.raw}")
                store.mutate(id4) { it.copy(snapshot = p.snapshot, lastSeenMs = now, lost = false) }
                cmd.send("snapshot", buildJsonObject { put("watch", id4); put("snapshot", p.snapshot.raw) }, latestKey = id4)
                if (!cmd.state.value.connected) runLocal(id4, CoordEvent.Snapshot)
            }
            is WatchLine.Evt -> {
                if (!dedup.eventIsNew(id4, p.line, now)) return
                L.i("$id4 < ${if (p.name == "join_request") "EVT,join_request,<ssid>" else p.line}")
                cmd.send("watch_event", buildJsonObject {
                    put("watch", id4); put("line", p.line); put("name", p.name); putJsonArray("args") { p.args.forEach { add(it) } }
                })
                handleEvt(id4, p)
            }
            is WatchLine.Hello -> {}
            is WatchLine.Other -> L.i("$id4 < $line")
        }
    }

    private fun handleEvt(id4: String, e: WatchLine.Evt) {
        val a = e.args
        // PLAYURL outcome from the watch (fw 960998a): EVT,error,playurl_<reason> / EVT,queued,<screen>
        val pr = a.getOrNull(0)?.takeIf { e.name == "error" && it.startsWith("playurl_") }?.removePrefix("playurl_")
        if (pr != null || e.name == "queued") {
            if (pr == null || pr.startsWith("queued")) {
                val scr = if (pr == null) a.getOrNull(0) else a.getOrNull(1) ?: pr.removePrefix("queued").trim('_', ',')
                store.mutate(id4) { it.copy(voiceState = "queued", voiceReason = "Watch is busy (${scr?.ifBlank { null } ?: "screen open"}), will play after") }
            } else store.mutate(id4) { it.copy(voiceState = "failed", voiceReason = playUrlReason(pr)).withEvent("Watch", "voice note failed: ${playUrlReason(pr)}", "radio") }
        }
        when (e.name) {
            "answer" -> {
                val qid = a.getOrNull(0) ?: "CUSTOM"; val ans = a.getOrNull(1) ?: "unclear"; val mode = a.getOrNull(2) ?: "?"
                store.mutate(id4) {
                    it.copy(lastAskAnswer = if (it.lastAskQid == null || it.lastAskQid == qid) ans else it.lastAskAnswer, contacted = true,
                        lastAskQid = it.lastAskQid ?: qid)
                        .withEvent("Victim", "${Questions.TEXT[qid] ?: qid} → ${ans.uppercase()} ($mode)", "sensor")
                }
                gatt[id4]?.busy = false
                if (!cmd.state.value.connected) runLocal(id4, CoordEvent.Answer(qid, ans, mode))
            }
            "wifi_ip" -> {
                joinRetries.remove(id4)
                store.mutate(id4) { it.copy(wifiIp = a.getOrNull(0)).withEvent("System", "Watch joined Wi-Fi ${a.getOrNull(0)}", "radio") }
                status.update { st -> if (st.linkProgress?.id4 == id4) st.copy(linkProgress = LinkProgress(id4, 3)) else st }
            }
            "wifi_fail" -> {
                val n = joinRetries.merge(id4, 1, Int::plus) ?: 1
                if (n <= 2 && gatt[id4]?.state == "linked") scope.launch { delay(3000); L.i("JOIN retry $n for $id4"); sendJoin(id4) }
                status.update { st -> if (st.linkProgress?.id4 == id4) st.copy(linkProgress = st.linkProgress.copy(failed = true, note = "Wi-Fi join failed (${a.joinToString()}) — 5 GHz/WPA3? use fallback hotspot")) else st }
            }
            "mode" -> {
                store.mutate(id4) { it.withEvent("System", "mode ${a.joinToString(" ")}", "radio") }
                if (a.getOrNull(0) == "LINKED") status.update { st -> val lp = st.linkProgress; if (lp?.id4 == id4 && lp.step >= 1 && hotspot.state.value.on.not()) st.copy(linkProgress = LinkProgress(id4, 3)) else st }
            }
            "played" -> store.mutate(id4) { it.withEvent("CAIRN", "played ${a.getOrNull(0)}", "rule") }
            "clip_uploaded", "history_uploaded", "phrases_synced", "error", "sos", "check", "fall", "impact" ->
                store.mutate(id4) { it.withEvent("System", e.line.removePrefix("EVT,"), "radio") }
        }
    }

    // ---------------------------------------------------------------- talking to the victim
    fun ask(id4: String, qid: String, source: String = "You"): Boolean {
        if (!ensureLink(id4)) return false
        val ok = sendToWatch(id4, Cmd.ask(qid, 7))
        if (ok) {
            gatt[id4]?.busy = true
            store.mutate(id4) { it.copy(lastAskQid = qid, lastAskTs = nowS(), lastAskAnswer = null, nextQuestion = if (it.nextQuestion == qid) null else it.nextQuestion)
                .withEvent(if (source == "You") "You" else "CAIRN", "asked: ${Questions.TEXT[qid] ?: qid}", if (source == "You") "rule" else source) }
        }
        return ok
    }

    fun play(id4: String, phrase: String, lang: String? = null, source: String = "You"): Boolean {
        if (!ensureLink(id4)) return false
        val c = store.get(id4)
        if (lang != null && c?.lang != null && lang != c.lang) sendToWatch(id4, Cmd.lang(lang))
        val ok = sendToWatch(id4, Cmd.play(phrase))
        if (ok) store.mutate(id4) { it.copy(lastSaveEnergyTs = if (phrase == "SAVE_ENERGY") nowS() else it.lastSaveEnergyTs)
            .withEvent(if (source == "You") "You" else "CAIRN", Phrases.TEXT[phrase] ?: phrase, if (source == "You") "rule" else source) }
        return ok
    }

    /** If not linked and near/very_close: start a link (PHONE §6.3). Returns whether a link exists now. */
    private fun ensureLink(id4: String): Boolean {
        val c = store.get(id4) ?: return false
        if (c.linked()) return true
        if (c.band == "near" || c.band == "very_close") link(id4, forced = false)
        return false
    }

    // ---------------------------------------------------------------- coordinator + executor (S8)
    private fun runLocal(id4: String, ev: CoordEvent) {
        val c = store.get(id4) ?: return
        if (c.kind == WatchKind.REPORT || c.kind == WatchKind.LEGACY) return
        if (c.takenOver) return   // rescuer is talking: no local autopilot
        val calls = runCatching { coordinator.decide(ev, c.toInput(), nowS()) }.getOrElse { L.w("coord", it); emptyList() }
        if (calls.isEmpty()) return
        val fresh = calls.filter { notRedundant(c, it) }
        if (fresh.isEmpty()) return
        L.i("local decision $id4 ${fresh.map { it.toJson() }}")
        cmd.send("local_decision", buildJsonObject { put("watch", id4); putJsonArray("calls") { fresh.forEach { add(it.toJson()) } }; put("source", coordinator.source) })
        execute(id4, fresh, coordinator.source, null)
    }

    private fun notRedundant(c: Case, t: ToolCall) = when (t.name) {
        "request_human" -> !c.needsHuman
        "update_case" -> (t.int("priority") ?: 3) < c.priority || c.reasonSource != "rule" || t.arguments["fields"] != null && c.facts?.trapped != "yes"
        "ask_victim" -> !(c.lastAskQid == t.str("question_id") && c.lastAskAnswer == null && c.lastAskTs != null && nowS() - c.lastAskTs < 60)
        "set_checkin" -> c.checkinDueS == null
        else -> true
    }

    /** PHONE §6.2. inReplyTo != null → tool_result per call. */
    fun execute(watch: String?, calls: List<ToolCall>, source: String, inReplyTo: String?) {
        val tag = if (source == "rule") "[local]" else "coordinator"
        calls.forEachIndexed { i, t ->
            val id = t.str("id") ?: watch
            var status = "done"; var detail: String? = null
            when (t.name) {
                "play_phrase" -> if (id == null || !play(id, t.str("phrase_id") ?: "CHIME", t.str("lang"), tag)) { status = "failed"; detail = "no_link" }
                "ask_victim" -> if (id == null || !ask(id, t.str("question_id") ?: "ARE_YOU_OK", tag)) { status = "failed"; detail = "no_link" }
                "set_checkin" -> id?.let { w -> store.mutate(w) { it.copy(checkinDueS = nowS() + 60L * (t.int("minutes") ?: 5)).withEvent("CAIRN", "check-in in ${t.int("minutes")} min", "rule") } }
                "request_human" -> id?.let { w ->
                    val reason = t.str("reason") ?: "needs a human"
                    store.mutate(w) { it.copy(needsHuman = true, needsHumanReason = reason, needsHumanSource = source).withEvent("CAIRN", "needs you: $reason", source) }
                    alertSound(); notify("NEEDS YOU #$w", reason)
                }
                "brief_team" -> {
                    if (t.str("team") == status_team()) showTask(Task("local-${System.currentTimeMillis()}", t.str("team")!!, watch, t.str("text") ?: "", t.int("priority") ?: 2, source))
                    else { status = "skipped"; detail = "other_team" }
                }
                "update_case" -> id?.let { w ->
                    val fields = t.arguments["fields"] as? JsonObject
                    store.mutate(w) { c ->
                        val p = t.int("priority") ?: c.priority
                        var f = c.facts
                        fields?.let { fo -> f = (f ?: VictimFacts()).let { base -> mergeFacts(base, fo) } }
                        c.copy(priority = minOf(p, c.priority).takeIf { source == "rule" } ?: p,
                            reason = t.str("reason")?.let { r -> if (source == "rule") "[local] $r" else r } ?: c.reason,
                            reasonSource = if (source == "rule") "rule" else "coordinator", facts = f)
                    }
                }
                "resume_autopilot" -> id?.let { w -> store.mutate(w) { it.copy(needsHuman = false, needsHumanReason = null, autopilot = true).withEvent("CAIRN", t.str("summary") ?: "autopilot resumed", source) } }
                "show_update" -> id?.let { w -> scope.launch { db.updates().all().firstOrNull { it.updateId == t.str("update_id") }?.let { u -> sendToWatch(w, Cmd.show("OFFICIAL", u.text)) } } }
                else -> { status = "skipped"; detail = "not_for_phone" }
            }
            if (inReplyTo != null) cmd.send("tool_result", buildJsonObject {
                put("in_reply_to", inReplyTo); put("call_index", i); put("status", status); detail?.let { put("detail", it) } })
        }
    }

    private fun status_team() = status.value.team

    private fun mergeFacts(base: VictimFacts, f: JsonObject): VictimFacts {
        fun s(k: String) = (f[k] as? JsonPrimitive)?.contentOrNull
        return base.copy(
            trapped = s("trapped") ?: base.trapped,
            injury = (f["injury"] as? JsonArray)?.mapNotNull { it.jsonPrimitive.contentOrNull } ?: base.injury,
            others_present = s("others_present")?.toIntOrNull() ?: base.others_present,
            conscious = s("conscious") ?: base.conscious, distress = s("distress") ?: base.distress,
            lang = s("lang") ?: base.lang, needs_human = s("needs_human")?.toBooleanStrictOrNull() ?: base.needs_human,
            source = "coordinator", model_version = base.model_version)
    }

    // ---------------------------------------------------------------- command centre down-link (S7)
    private fun onCmd(e: Envelope) {
        val p = e.payload
        L.i("cmd < ${e.type}")
        when (e.type) {
            "hello_ack" -> p["time"]?.jsonPrimitive?.longOrNull?.let { t ->
                clockOffsetS = t - System.currentTimeMillis() / 1000
                gatt.values.filter { it.state == "linked" }.forEach { g -> scope.launch { g.send(Cmd.time(t)) } }
            }
            "case_view" -> {
                val cases = p["cases"]?.jsonArray ?: return
                store.caseViewMs = System.currentTimeMillis()
                val prevOrder = store.caseViewOrder
                fun isClosed(o: JsonObject) = (o["status"] as? JsonPrimitive)?.contentOrNull?.lowercase() in CLOSED_STATES
                store.caseViewOrder = cases.filterNot { isClosed(it.jsonObject) }.mapNotNull { it.jsonObject["watch"]?.jsonPrimitive?.contentOrNull }
                val explicitlyClosed = cases.mapNotNull { el -> el.jsonObject.takeIf { o -> (o["status"] as? JsonPrimitive)?.contentOrNull?.lowercase() in CLOSED_STATES }?.get("watch")?.jsonPrimitive?.contentOrNull }.toSet()
                val nowOrder = store.caseViewOrder
                // a case the CC listed before and no longer lists is closed too
                val gone = explicitlyClosed + (prevOrder - nowOrder.toSet())
                (nowOrder.toSet() - explicitlyClosed).forEach { w -> forgetClosed(w); if (closedCases.remove(w)) store.mutate(w) { it.copy(closedByCmd = false) } }
                // case_view repeats closed entries: close only once, and not again after a new SOS until the CC has reopened it
                val toClose = gone.filter { it !in closedCases && it !in newSosSinceClose }
                closedCases.addAll(gone - newSosSinceClose)
                toClose.forEach { caseClosed(it, "case_view") }
                newSosSinceClose.retainAll(explicitlyClosed)
                cases.forEach { el ->
                    val o = el.jsonObject; val w = o["watch"]?.jsonPrimitive?.contentOrNull ?: return@forEach
                    if (isClosed(o)) return@forEach   // closed entries only feed caseClosed() above
                    val nh = o["needs_human"]?.jsonPrimitive?.booleanOrNull ?: false
                    val before = store.get(w)?.needsHuman ?: false
                    store.mutate(w) { c -> c.copy(
                        kind = if (c.lastSeenMs == 0L && c.beacon == null) WatchKind.REPORT else c.kind,
                        priority = o["priority"]?.jsonPrimitive?.intOrNull ?: c.priority,
                        reason = o["reason"]?.jsonPrimitive?.contentOrNull ?: c.reason, reasonSource = "coordinator",
                        needsHuman = nh, needsHumanReason = if (nh) (o["reason"]?.jsonPrimitive?.contentOrNull ?: c.needsHumanReason) else null,
                        needsHumanSource = "coordinator",
                        autopilot = if (c.takenOver) false else (o["autopilot"]?.jsonPrimitive?.booleanOrNull ?: c.autopilot),
                        nextQuestion = (o["next_question_id"] ?: o["facts"]?.jsonObject?.get("next_question_id"))?.jsonPrimitive?.contentOrNull ?: c.nextQuestion,
                        facts = (o["facts"] as? JsonObject)?.let { mergeFacts(c.facts ?: VictimFacts(), it) } ?: c.facts) }
                    if (nh && !before) { alertSound(); notify("NEEDS YOU #$w", o["reason"]?.jsonPrimitive?.contentOrNull ?: "") }
                }
            }
            "tool_calls" -> {
                val w = p["watch"]?.jsonPrimitive?.contentOrNull
                val calls = p["calls"]?.jsonArray?.mapNotNull { ToolCall.fromJson(it) } ?: emptyList()
                calls.firstOrNull { it.name == "ask_victim" }?.let { a -> w?.let { store.mutate(it) { c -> c.copy(nextQuestion = a.str("question_id")) } } }
                execute(w, calls, "coordinator", e.id)
            }
            "demo_reset" -> demoReset("command centre")
            "task_cancel", "task_cancelled", "task_update" -> {
                fun str(k: String) = (p[k] as? JsonPrimitive)?.contentOrNull
                val st = str("status")?.lowercase()
                if (e.type != "task_update" || st in CLOSED_STATES) {
                    cancelTask(str("task_id"), str("watch") ?: str("case_id"))
                    toast("Task cancelled" + (str("reason")?.let { ": $it" } ?: ""))
                    scope.launch { delay(5000); toast(null) }
                }
            }
            "task" -> {
                fun str(k: String) = (p[k] as? JsonPrimitive)?.contentOrNull
                if (str("status")?.lowercase() in CLOSED_STATES) { cancelTask(str("task_id"), str("watch") ?: str("case_id")); return }
                val w = str("watch")?.takeIf { it.isNotBlank() }   // HQ team moves have watch:"" (no victim case)
                showTask(Task(str("task_id") ?: return, str("team") ?: "", w, str("brief") ?: "", p["priority"]?.jsonPrimitive?.intOrNull ?: 2,
                    "coordinator", caseId = w, viaHq = str("origin").equals("hq", ignoreCase = true),
                    simulated = (p["simulated"] as? JsonPrimitive)?.booleanOrNull == true || (p["task"] as? JsonObject)?.get("simulated")?.jsonPrimitive?.booleanOrNull == true))
            }
            "update" -> if ((p["kind"] as? JsonPrimitive)?.contentOrNull?.uppercase() in setOf("TASK_CANCEL", "CASE_CLOSED")) {
                cancelTask((p["task_id"] as? JsonPrimitive)?.contentOrNull, ((p["watch"] ?: p["case_id"]) as? JsonPrimitive)?.contentOrNull)
            } else scope.launch {
                db.updates().put(OfficialUpdate(p["update_id"]!!.jsonPrimitive.content, p["kind"]?.jsonPrimitive?.contentOrNull ?: "OFFICIAL",
                    p["text"]?.jsonPrimitive?.contentOrNull ?: "", p["source"]?.jsonPrimitive?.contentOrNull, p["expires_ts"]?.jsonPrimitive?.longOrNull))
                rebroadcastUpdates()
            }
        }
    }

    // ---------------------------------------------------------------- case closed / task cancelled
    private val closedCases = java.util.Collections.newSetFromMap(ConcurrentHashMap<String, Boolean>())
    private val newSosSinceClose = java.util.Collections.newSetFromMap(ConcurrentHashMap<String, Boolean>())
    /** Closed-by-command signatures survive app restarts (the CC drops closed cases from case_view). id4 → "sosCount,seq,sosOn" */
    private val savedClosed = ConcurrentHashMap<String, String>().apply {
        prefs.getStringSet("closed_by_cmd", emptySet())!!.forEach { e -> e.split('=', limit = 2).takeIf { it.size == 2 }?.let { put(it[0], it[1]) } }
    }
    private fun persistClosed() = prefs.edit().putStringSet("closed_by_cmd", savedClosed.map { "${it.key}=${it.value}" }.toSet()).apply()
    private fun saveClosed(id4: String, sig: String) { savedClosed[id4] = sig; persistClosed() }
    private fun forgetClosed(id4: String) { if (savedClosed.remove(id4) != null) persistClosed() }
    private fun caseClosed(id4: String, why: String) {
        L.i("case closed $id4 ($why): dismiss alert + task")
        // no beacon heard yet (case_view came first): closedBeaconSeq = -1 → the first beacon becomes the baseline, not a "new SOS"
        store.mutate(id4) { c -> c.copy(closedByCmd = true, closedSosCount = c.beacon?.sosCount ?: 0, closedSosOn = c.sosActive,
            closedBeaconSeq = c.beacon?.seq ?: -1, needsHuman = false).withEvent("Command", "case closed", "coordinator") }
        store.get(id4)?.let { saveClosed(id4, "${it.closedSosCount},${it.closedBeaconSeq},${it.closedSosOn}") }
        dismissAlertsFor(id4)
        status.update { st -> if (st.task?.watch == id4 || st.task?.caseId == id4) st.copy(task = null) else st }
    }
    private fun cancelTask(taskId: String?, watch: String?) {
        L.i("task cancel $taskId watch=$watch")
        status.update { st -> val t = st.task
            if (t != null && ((taskId != null && t.taskId == taskId) || (watch != null && (t.watch == watch || t.caseId == watch)))) st.copy(task = null) else st }
        watch?.let { closedCases.add(it); dismissAlertsFor(it) }
    }

    // ---------------------------------------------------------------- tasks (S7 screen)
    /** task_ids already answered (accepted/declined/done): re-sent frames for them are ignored. */
    private val answeredTasks = java.util.Collections.newSetFromMap(ConcurrentHashMap<String, Boolean>())
    private fun showTask(t: Task) {
        val cur = status.value.task
        if (t.taskId in answeredTasks || (t.watch != null && "${t.watch}|${t.team}" in answeredTasks)) { L.i("task ${t.taskId} already answered: ignored"); return }
        // simulated / report-only cases are never tasks for this phone (they stay read-only in the list)
        if (t.simulated) { L.i("task ${t.taskId} for simulated case ${t.watch}: not shown"); return }
        // same task id, or same (case, team): update the existing card quietly, no new popup/vibration
        if (cur != null && (cur.taskId == t.taskId || (cur.watch == t.watch && cur.team == t.team))) {
            L.i("task ${t.taskId} duplicate of ${cur.taskId}: updated quietly")
            status.update { st -> st.copy(task = st.task?.copy(taskId = t.taskId, brief = t.brief, priority = t.priority)) }
            return
        }
        L.i("task shown ${t.taskId} team=${t.team} watch=${t.watch}")
        status.update { it.copy(task = t) }
        if (status.value.ttsOn) main.post { speech.speak("New task. ${t.brief}") }
        alertSound(); notify("NEW TASK", t.brief)
    }

    fun taskAck(st: String, note: String = "") {
        val t = status.value.task ?: return
        if (st != "accepted") { answeredTasks.add(t.taskId); answeredTasks.add("${t.watch}|${t.team}") }
        if (!t.taskId.startsWith("local-")) cmd.send("task_ack", buildJsonObject { put("task_id", t.taskId); put("status", st); put("note", note) })
        status.update { it.copy(task = if (st == "accepted") t.copy(state = "accepted") else null) }
        if (st == "accepted") dismissAlertsFor(t.watch)
    }

    // ---------------------------------------------------------------- updates rebroadcast (S14)
    private val rebroadcastMutex = kotlinx.coroutines.sync.Mutex()
    private fun rebroadcastUpdates() = scope.launch {
        if (!rebroadcastMutex.tryLock()) return@launch
        try {
            val now = nowS()
            val ups = db.updates().all().filter { it.expiresTs == null || it.expiresTs > now }
            for (u in ups) for (c in store.cases.value.values) {
                if (c.kind == WatchKind.REPORT || !c.linked()) continue
                if (db.updates().sentCount(c.id4, u.updateId) > 0) continue
                if (sendToWatch(c.id4, Cmd.show("OFFICIAL", u.text))) {
                    db.updates().markSent(UpdateSent(c.id4, u.updateId, System.currentTimeMillis()))
                    store.mutate(c.id4) { it.withEvent("CAIRN", "official update: ${u.text}", "rule") }
                    L.i("update ${u.updateId} → ${c.id4}")
                }
            }
        } finally { rebroadcastMutex.unlock() }
    }

    // ---------------------------------------------------------------- alerts (S14 / UI S10)
    private val alerted = ConcurrentHashMap<String, Long>()
    private fun checkAlerts(id4: String, now: Long) {
        val c = store.get(id4) ?: return
        if (c.closedByCmd && cmd.state.value.connected) return
        if (now < c.mutedUntilMs) return
        val stopped = (c.missedCheckins >= 2 && (c.stillS ?: 0) > 120)
        if (stopped && alerted.putIfAbsent("stopped|$id4", now) == null) {
            store.mutate(id4) { it.copy(priority = 1, needsHuman = true, needsHumanReason = it.needsHumanReason ?: "stopped responding") }
            raise(Alert("stopped", id4, "Missed ${c.missedCheckins} check-ins · still ${(c.stillS ?: 0) / 60} min" + (c.hrBpm?.let { " · Heart $it" } ?: "")))
        }
        if (!stopped) alerted.remove("stopped|$id4")
        if (c.band == "very_close") {
            val since = c.veryCloseSinceMs ?: now.also { t -> store.mutate(id4) { it.copy(veryCloseSinceMs = t) } }
            val last = alerted["close|$id4"] ?: 0L
            // once per 5 min per watch, and only while the case is still on autopilot (not taken over)
            if (now - since >= 5000 && c.autopilot && last == 0L) {   // once per incident (newIncident clears it)
                alerted["close|$id4"] = now
                if (c.linked(now)) play(id4, "RESCUERS_CLOSE", source = "rule")
                raise(Alert("very_close", id4, ""))   // autopilot line is derived live from the latest case_view in the UI
            }
        } else if (c.veryCloseSinceMs != null) store.mutate(id4) { it.copy(veryCloseSinceMs = null) }   // alerted["close|id"] stays: no re-alert this incident
    }

    private fun raise(a: Alert) {
        if (a.id4 in closedCases) return
        if (status.value.task?.state == "accepted" && a.kind != "stopped" && a.kind != "very_close") return
        if (status.value.alerts.any { it.kind == a.kind && it.id4 == a.id4 }) return
        status.update { it.copy(alerts = it.alerts + a) }
        alertSound()
        if (status.value.ttsOn) main.post { speech.speak(if (a.kind == "stopped") "Alert. Victim ${a.id4} stopped responding." else "Very close to ${a.id4}. Call out and listen.") }
    }

    fun dismissAlert() = status.update { it.copy(alerts = it.alerts.drop(1)) }
    fun dismissAlertsFor(id4: String?) = status.update { it.copy(alerts = if (id4 == null) it.alerts else it.alerts.filter { a -> a.id4 != id4 }) }
    private fun playUrlReason(r: String): String = when {
        r == "no_wifi" -> "Watch not on Wi-Fi"
        r == "conn_1" || r.startsWith("conn") && r != "conn_11" -> "Watch couldn't reach the phone"
        r == "conn_11" -> "Download timed out"
        r.startsWith("http_") -> "Phone server error (${r.removePrefix("http_")})"
        r.startsWith("short_") -> "Download cut off"
        r == "no_psram" || r == "too_big" -> "Clip too big for the watch"
        r == "bad_wav" || r == "bad_url" -> "Clip format not accepted"
        r == "dormant" -> "Watch is dormant (not activated)"
        r == "recording" -> "Watch is recording, try again after"
        r == "queue_full" -> "Watch is busy playing, try again"
        else -> "Watch error: $r"
    }

    fun giveBack(id4: String) {
        L.i("give back $id4")
        store.mutate(id4) { it.copy(takenOver = false, autopilot = true).withEvent("You", "gave back to AI", "rule") }
        cmd.send("watch_event", buildJsonObject { put("watch", id4); put("line", "EVT,screen,AUTO"); put("name", "give_back"); putJsonArray("args") { add("AUTO") } })
    }
    fun takeOver(id4: String) {
        L.i("take over $id4 → CC watch_event screen,TALK (outbox)")
        store.mutate(id4) { it.copy(autopilot = false, takenOver = true, needsHuman = false).withEvent("You", "took over", "rule") }
        cmd.send("watch_event", buildJsonObject { put("watch", id4); put("line", "EVT,screen,TALK"); put("name", "screen"); putJsonArray("args") { add("TALK") } })
    }
    fun mute(id4: String) = store.mutate(id4) { it.copy(mutedUntilMs = System.currentTimeMillis() + 5 * 60_000) }

    var alertSound: () -> Unit = {}
    var notify: (String, String) -> Unit = { _, _ -> }
    var clearNotifications: () -> Unit = {}

    /** Demo reset (CC `demo_reset` or Settings): wipe all local case state; keep shift, cc_host, hotspot, BLE scan and links. */
    fun demoReset(why: String) {
        L.i("DEMO RESET ($why)")
        val now = System.currentTimeMillis()
        closedCases.clear(); newSosSinceClose.clear(); savedClosed.clear(); persistClosed()
        alerted.clear(); lastBeaconUp.clear(); lastProxSent.clear(); lastSeqSeen.clear(); joinRetries.clear()
        // currently heard watches come back as fresh cases (radio/link fields only); everything else goes
        store.replaceAll(store.cases.value.values.filter { it.kind != WatchKind.REPORT && now - it.lastSeenMs < 30_000 }.associate { old ->
            old.id4 to Case(old.id4).copy(kind = old.kind, rssi = old.rssi, bars = old.bars, band = old.band, trend = old.trend,
                lastSeenMs = old.lastSeenMs, gattLinked = old.gattLinked, wifiIp = old.wifiIp, udpIp = old.udpIp) })
        lastVictimClip.value = null
        status.update { it.copy(alerts = emptyList(), task = null, toast = "Local data reset") }
        scope.launch { db.outbox().all().map { it.id }.takeIf { it.isNotEmpty() }?.let { db.outbox().deleteAll(it) }; delay(4000); toast(null) }
        main.post { clearNotifications() }
    }
    var setMic: (Boolean) -> Unit = {}

    // ---------------------------------------------------------------- victim clips + rescuer talk (S10)
    private fun onVictimClip(id4: String, clipId: String, f: File) {
        val dur = Wav.durationS(f)
        cmd.send("clip", buildJsonObject { put("watch", id4); put("clip_id", clipId); put("dir", "victim"); put("duration_s", (dur * 10).toInt() / 10.0) })
        store.mutate(id4) { it.withEvent("Victim", "voice clip ${"%.1f".format(dur)} s", "sensor") }
        lastVictimClip.value = VictimClip(id4, clipId, f, null, null)
        // No transcription: this phone's recognizer can't read recorded clips (tested). The rescuer plays it.
        store.mutate(id4) { it.copy(lastClip = f.absolutePath, lastClipS = dur) }
        alertSound()
    }

    data class VictimClip(val id4: String, val clipId: String, val file: File, val transcript: String?, val facts: VictimFacts?, val ms: Long? = null)
    val lastVictimClip = MutableStateFlow<VictimClip?>(null)

    /**
     * Victim clip → text. This phone's recognizers ignore EXTRA_AUDIO_SOURCE (tested: even the phone's own recordings
     * come back empty) and listen to the mic. So: start listening, then play the clip loudly on the speaker
     * (media volume raised for the clip, restored after). PHONE §6.6 allows this speaker→mic fallback.
     */
    /** Debug (adb): re-run speech-to-text + Interpreter on a stored clip. */
    fun debugTranscribe(clipId: String) {
        val f = File(http.clipsDir, "$clipId.wav")
        if (f.exists()) main.post { transcribeClip(clipId.substringBefore('-'), clipId, f) } else L.w("no clip $clipId")
    }

    private fun transcribeClip(id4: String, clipId: String, f: File) {
        val lang = store.get(id4)?.lang
        val am = ctx.getSystemService(android.media.AudioManager::class.java)
        val prev = am.getStreamVolume(android.media.AudioManager.STREAM_MUSIC)
        fun restore() { runCatching { am.setStreamVolume(android.media.AudioManager.STREAM_MUSIC, prev, 0) } }
        val pieces = mutableListOf<String>()
        var playing = true
        fun session() {
            speech.listen(lang, {}, { t, e ->
                if (t != null) pieces += t
                if (playing) { session(); return@listen }
                Player.stop(); restore()
                val all = pieces.joinToString(" ").trim()
                L.i("clip stt: ${all.ifEmpty { "(nothing, $e)" }}")
                if (all.isNotEmpty()) onVictimTranscript(id4, clipId, f, all)
                else store.mutate(id4) { it.withEvent("System", "voice not understood offline ($e)", "rule") }
            }, onReady = {
                if (pieces.isEmpty() && !Player.isPlaying()) {
                    runCatching { am.setStreamVolume(android.media.AudioManager.STREAM_MUSIC, am.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC), 0) }
                    Player.play(f) { playing = false; main.postDelayed({ speech.finish() }, 1200) }
                }
            })
        }
        session()
    }

    private fun onVictimTranscript(id4: String, clipId: String, f: File, text: String) = scope.launch {
        val c = store.get(id4)
        val t0 = System.currentTimeMillis()
        val facts = interpreter.victim(c?.lastAskQid, text, c?.lang)
        val ms = System.currentTimeMillis() - t0
        lastVictimClip.value = VictimClip(id4, clipId, f, text, facts, ms)
        store.mutate(id4) { it.copy(facts = facts, factsLatencyMs = ms, lastAskAnswer = if (it.lastAskAnswer == null && facts.answer != "unclear") facts.answer else it.lastAskAnswer)
            .withEvent("Victim", "“$text”", "interpreter") }
        cmd.send("facts", facts.toJson().let { JsonObject(it + mapOf("watch" to JsonPrimitive(id4), "speaker" to JsonPrimitive("victim"), "transcript" to JsonPrimitive(text))) })
        if (!cmd.state.value.connected) runLocal(id4, CoordEvent.Facts(facts))
    }

    fun requestVictimClip(id4: String): Boolean = sendToWatch(id4, Cmd.record(8)).also { if (it) store.mutate(id4) { c -> c.withEvent("You", "asked victim to speak", "rule") } }

    /** Rescuer clip recorded → PLAYURL (needs a Wi-Fi link). */
    fun sendRescuerClip(id4: String, f: File, clipId: String): Boolean {
        val c = store.get(id4) ?: return false
        val ip = Hotspot.localIp(c.wifiIp ?: c.udpIp) ?: return false
        runCatching { Wav.normalizeVoice(f) }.onFailure { L.w("normalize $clipId", it) }   // watch speaker: as loud as the phrases
        val url = "http://$ip:8000/api/clips/$clipId.wav"
        val ok = sendToWatch(id4, Cmd.playUrl(url))
        // Delivery = the watch actually fetches the clip. No fetch in 8 s → resend once (UDP first if Wi-Fi linked), then show failure.
        store.mutate(id4) { it.copy(voiceState = if (ok) "sending" else "failed", voiceReason = if (ok) null else "Watch not linked") }
        if (ok) scope.launch {
            for (attempt in 1..2) {
                delay(8000)
                if (store.get(id4)?.voiceState == "queued") {   // plays when the watch's screen closes: wait up to 60 s for the fetch
                    var w = 0; while (w++ < 60 && !clipFetched.containsKey(clipId)) delay(1000)
                }
                if (clipFetched.remove(clipId) != null) { store.mutate(id4) { it.copy(voiceState = "delivered").withEvent("Watch", "played your voice note", "radio") }; return@launch }
                if (attempt == 1) {
                    L.i("voice $clipId not fetched by $id4 → retry")
                    val cc = store.get(id4)
                    val sent = if (cc?.udpLinked() == true) { udp.send(cc.udpIp!!, Cmd.playUrl(url)); true } else sendToWatch(id4, Cmd.playUrl(url))
                    if (!sent) break
                }
            }
            L.w("voice $clipId NOT delivered to $id4")
            store.mutate(id4) { it.copy(voiceState = "failed", voiceReason = it.voiceReason ?: "No answer from the watch").withEvent("System", "voice note not delivered", "radio") }
        }
        cmd.send("clip", buildJsonObject { put("watch", id4); put("clip_id", clipId); put("dir", "rescuer"); put("duration_s", (Wav.durationS(f) * 10).toInt() / 10.0) })
        store.mutate(id4) { it.withEvent("You", "voice clip ${"%.1f".format(Wav.durationS(f))} s", "rule") }
        return ok
    }

    /** Setup/bench: watch downloads every phrase for its lang from this phone (WATCH §8.4). */
    fun syncPhrases(id4: String): Boolean {
        val c = store.get(id4) ?: return false
        val ip = Hotspot.localIp(c.wifiIp ?: c.udpIp) ?: return false
        return sendToWatch(id4, Cmd.syncPhrases("http://$ip:8000")).also { if (it) store.mutate(id4) { x -> x.withEvent("You", "sync phrases", "rule") } }
    }
    fun requestHistory(id4: String, sinceS: Int = 60) = sendToWatch(id4, Cmd.history(sinceS))

    fun wifiCapable(id4: String) = store.get(id4)?.let { it.udpLinked() || it.wifiIp != null } ?: false

    // ---------------------------------------------------------------- rescuer report (S9)
    fun sendReport(transcript: String, r: RescuerReport): String {
        val now = System.currentTimeMillis()
        val near = store.cases.value.values.filter { it.band == "near" || it.band == "very_close" }.map { it.id4 }
        cmd.send("report", r.toJson().let { JsonObject(it + mapOf("speaker" to JsonPrimitive("rescuer"), "transcript" to JsonPrimitive(transcript),
            "near_watches" to JsonArray(near.map { JsonPrimitive(it) }))) })
        val target = r.mentions_watch?.takeIf { store.get(it) != null }
        if (target == null) {
            reportN++
            val id = "R%d".format(reportN)
            store.mutate(id) { it.copy(kind = WatchKind.REPORT, fromReport = true, lastSeenMs = now,
                priority = when (r.urgency) { "high" -> 1; "med" -> 2; else -> 3 },
                reason = "[local] ${r.people} people" + (r.location_text?.let { " · $it" } ?: "") + (if (r.hazards.isNotEmpty()) " · ${r.hazards.joinToString()}" else ""),
                needsHuman = r.needs_human, needsHumanReason = if (r.needs_human) "report needs review" else null)
                .withEvent("You", "“$transcript”", "interpreter") }
            return id
        }
        store.mutate(target) { it.withEvent("You", "report: “$transcript”", "interpreter") }
        return target
    }

    // ---------------------------------------------------------------- activation (S11)
    fun activateDormant() {
        val key = actKey ?: return status.update { it.copy(activationMsg = "No CAIRN_ACT_KEY in secrets.properties") }
        activator.advertise(key)
        val dormant = addresses.keys.filter { it.startsWith("D") }
        status.update { it.copy(activationMsg = "Broadcasting 30 s · ${dormant.size} dormant watch(es) contacted") }
        dormant.forEach { k ->
            val id4 = k.substring(1); val addr = addresses[k] ?: return@forEach
            val line = Activation.command(key, Activation.ACTIVATE, 1, activator.nonce(), nowS())
            oneShot(id4, addr, line)
        }
    }

    private val lastSeqSeen = ConcurrentHashMap<String, Int>()
    /** Watch rebooted or SOS pressed again: drop closed-by-command and old local case data for this id; it is a new incident. */
    private fun newIncident(id4: String, why: String) {
        L.i("$id4 NEW INCIDENT: $why")
        closedCases.remove(id4); forgetClosed(id4); newSosSinceClose.add(id4)
        alerted.keys.removeAll { it.endsWith("|$id4") }
        answeredTasks.removeAll { it.startsWith("$id4|") }
        dismissAlertsFor(id4)
        store.mutate(id4) { old -> Case(id4).copy(kind = old.kind, rssi = old.rssi, bars = old.bars, band = old.band, trend = old.trend,
            lastSeenMs = old.lastSeenMs, gattLinked = old.gattLinked, wifiIp = old.wifiIp, udpIp = old.udpIp).withEvent("Watch", "new incident: $why", "sensor") }
    }

    /** Rescuer asks command to reopen a case it closed (SOS still on). */
    fun reopen(id4: String) {
        closedCases.remove(id4); forgetClosed(id4); newSosSinceClose.add(id4)
        store.mutate(id4) { it.copy(closedByCmd = false).withEvent("You", "asked command to reopen", "rule") }
        cmd.send("watch_event", buildJsonObject { put("watch", id4); put("line", "EVT,reopen_request"); put("name", "reopen_request"); putJsonArray("args") {} })
    }

    fun disarm(id4: String) {
        val key = actKey ?: return toast("No activation key")
        val line = Activation.command(key, Activation.DISARM, 1, activator.nonce(), nowS())
        if (!sendToWatch(id4, line)) addresses[id4]?.let { oneShot(id4, it, line) }
    }

    private fun oneShot(id4: String, addr: String, line: String) {
        val g = GattLink(ctx, id4, addr, scope, ::onWatchLine, { _, _ -> }, { _, _ -> })
        g.onReady = { scope.launch { val ok = g.send(line); L.i("oneshot $id4 ${line.substringBefore(',')} $ok"); delay(1500); g.close() } }
        g.connect()
    }

    fun onHistory(id4: String, lines: List<String>) { store.mutate(id4) { it.withEvent("System", "history ${lines.size} records", "radio") } }

    // ---------------------------------------------------------------- facts edit (rescuer override wins, logged)
    fun overrideFact(id4: String, key: String, value: String) {
        store.mutate(id4) { c ->
            val f = c.facts ?: VictimFacts()
            val nf = when (key) {
                "trapped" -> f.copy(trapped = value); "conscious" -> f.copy(conscious = value); "distress" -> f.copy(distress = value)
                "others_present" -> f.copy(others_present = value.toIntOrNull() ?: f.others_present)
                else -> f
            }
            c.copy(facts = nf.copy(source = "rule", model_version = "rescuer-override"), factsOverride = c.factsOverride + (key to value)).withEvent("You", "set $key = $value", "rule")
        }
        cmd.send("facts", (store.get(id4)!!.facts!!).toJson().let { JsonObject(it + mapOf("watch" to JsonPrimitive(id4), "speaker" to JsonPrimitive("rescuer"), "transcript" to JsonPrimitive("override $key=$value"))) })
    }

    fun skipSuggestion(id4: String) = store.mutate(id4) { it.copy(nextQuestion = null).withEvent("You", "skipped suggestion", "rule") }
}
