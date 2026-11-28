package org.cairn.street.wifi

import android.annotation.SuppressLint
import android.content.Context
import android.net.wifi.SoftApConfiguration
import android.net.wifi.WifiManager
import android.os.Handler
import android.os.Looper
import kotlinx.coroutines.flow.MutableStateFlow
import org.cairn.street.L
import java.net.Inet4Address
import java.net.NetworkInterface

data class HotspotState(
    val on: Boolean = false, val ssid: String? = null, val pass: String? = null, val band: String? = null,
    val security: String? = null, val error: String? = null, val fallback: Boolean = false, val generation: Int = 0,
)

/**
 * LocalOnlyHotspot (PHONE §4.5) with the "use my normal hotspot" fallback (§11b).
 * Logs band and security, never the passphrase.
 */
@SuppressLint("MissingPermission")
class Hotspot(private val ctx: Context) {
    private val wm = ctx.applicationContext.getSystemService(WifiManager::class.java)
    private var reservation: WifiManager.LocalOnlyHotspotReservation? = null
    val state = MutableStateFlow(HotspotState())
    private val prefs = ctx.getSharedPreferences("cairn", Context.MODE_PRIVATE)

    val fallbackSsid get() = prefs.getString("fb_ssid", null)
    val fallbackOn get() = prefs.getBoolean("fb_on", false)
    fun setFallback(on: Boolean, ssid: String?, pass: String?) {
        prefs.edit().putBoolean("fb_on", on).apply {
            if (ssid != null) putString("fb_ssid", ssid); if (pass != null) putString("fb_pass", pass)
        }.apply()
        stop(); start()
    }

    fun start() {
        if (fallbackOn) {
            state.value = HotspotState(on = true, ssid = prefs.getString("fb_ssid", null), pass = prefs.getString("fb_pass", null),
                band = "manual", fallback = true, generation = state.value.generation + 1)
            L.i("hotspot: using normal tethering hotspot (fallback)")
            return
        }
        if (reservation != null) return
        try {
            wm.startLocalOnlyHotspot(object : WifiManager.LocalOnlyHotspotCallback() {
                override fun onStarted(r: WifiManager.LocalOnlyHotspotReservation) {
                    reservation = r
                    val c = r.softApConfiguration
                    val ch = runCatching { c.channels }.getOrNull()
                    val bands = (0 until (ch?.size() ?: 0)).map { ch!!.keyAt(it) }
                    val band = when {
                        bands.isEmpty() -> "auto(unknown)"
                        bands.all { it == SoftApConfiguration.BAND_2GHZ } -> "2.4GHz"
                        bands.none { it and SoftApConfiguration.BAND_2GHZ != 0 } -> "5GHz+"
                        else -> "bands=" + bands.joinToString("|")
                    }
                    val sec = when (c.securityType) {
                        SoftApConfiguration.SECURITY_TYPE_OPEN -> "open"
                        SoftApConfiguration.SECURITY_TYPE_WPA2_PSK -> "WPA2"
                        SoftApConfiguration.SECURITY_TYPE_WPA3_SAE_TRANSITION -> "WPA3-transition"
                        SoftApConfiguration.SECURITY_TYPE_WPA3_SAE -> "WPA3-only"
                        else -> "sec=${c.securityType}"
                    }
                    L.i("hotspot started band=$band security=$sec channels=$ch")
                    state.value = HotspotState(true, c.wifiSsid?.toString()?.trim('"') ?: c.ssid, c.passphrase, band, sec, generation = state.value.generation + 1)
                }
                override fun onStopped() { L.i("hotspot stopped; restarting"); reservation = null; state.value = state.value.copy(on = false)
                    Handler(Looper.getMainLooper()).postDelayed({ if (reservation == null && !fallbackOn) start() }, 3_000) }
                override fun onFailed(reason: Int) {
                    L.w("hotspot failed $reason (3 = another hotspot/tethering is on); retry in 10 s")
                    state.value = HotspotState(error = if (reason == 3) "turn off normal hotspot" else "failed ($reason)")
                    Handler(Looper.getMainLooper()).postDelayed({ if (reservation == null && !fallbackOn) start() }, 10_000)
                }
            }, Handler(Looper.getMainLooper()))
        } catch (e: SecurityException) {
            L.w("hotspot security exception", e); state.value = HotspotState(error = "needs location permission")
        } catch (e: Exception) { L.w("hotspot", e); state.value = HotspotState(error = e.message) }
    }

    fun stop() { runCatching { reservation?.close() }; reservation = null; state.value = state.value.copy(on = false) }

    companion object {
        /** The phone's IPv4 on the hotspot interface; prefer the one on the same /24 as the watch's IP. */
        fun localIp(watchIp: String? = null): String? {
            val addrs = runCatching { NetworkInterface.getNetworkInterfaces().toList() }.getOrDefault(emptyList())
                .filter { it.isUp && !it.isLoopback }
                .flatMap { i -> i.inetAddresses.toList().filterIsInstance<Inet4Address>().map { i.name to it.hostAddress!! } }
            watchIp?.substringBeforeLast('.')?.let { p -> addrs.firstOrNull { it.second.startsWith("$p.") }?.let { return it.second } }
            return addrs.firstOrNull { it.first.startsWith("ap") || it.first.startsWith("swlan") || it.first.startsWith("wlan") && it.second.endsWith(".1") }?.second
                ?: addrs.firstOrNull { it.second.startsWith("192.168.") || it.second.startsWith("10.") || it.second.startsWith("172.") }?.second
        }
    }
}
