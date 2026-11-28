package org.cairn.street.wifi

import android.content.Context
import android.net.wifi.WifiManager
import kotlinx.coroutines.*
import org.cairn.street.L
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InetSocketAddress

/** UDP 4210 (PHONE §4.5): watch HELLO broadcasts, ACK replies, mirrored EVT/SNAP lines, commands to the watch. */
class UdpLink(ctx: Context, private val scope: CoroutineScope, private val onPacket: (String, String) -> Unit) {
    private val wm = ctx.applicationContext.getSystemService(WifiManager::class.java)
    private var lock: WifiManager.MulticastLock? = null
    private var sock: DatagramSocket? = null
    private var job: Job? = null

    fun start() {
        if (job != null) return
        lock = wm.createMulticastLock("cairn-udp").apply { setReferenceCounted(false); acquire() }
        job = scope.launch(Dispatchers.IO) {
            while (isActive) {
                try {
                    DatagramSocket(null).use { s ->
                        s.reuseAddress = true; s.broadcast = true; s.bind(InetSocketAddress(4210)); sock = s
                        L.i("udp listening :4210")
                        val buf = ByteArray(2048)
                        while (isActive) {
                            val p = DatagramPacket(buf, buf.size); s.receive(p)
                            val text = String(p.data, 0, p.length)
                            val ip = p.address.hostAddress ?: continue
                            text.split('\n').filter { it.isNotBlank() }.forEach { onPacket(ip, it) }
                        }
                    }
                } catch (e: Exception) { if (isActive) { L.w("udp", e); delay(1000) } }
            }
        }
    }

    fun send(ip: String, text: String) {
        scope.launch(Dispatchers.IO) {
            runCatching {
                val b = text.toByteArray()
                (sock ?: DatagramSocket()).send(DatagramPacket(b, b.size, InetAddress.getByName(ip), 4210))
            }.onFailure { L.w("udp send $ip", it) }
        }
    }

    fun stop() { job?.cancel(); job = null; runCatching { sock?.close() }; lock?.release() }
}
