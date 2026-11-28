package org.cairn.street.ble

import android.annotation.SuppressLint
import android.bluetooth.*
import android.content.Context
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel
import org.cairn.street.L

/**
 * One GATT link to one watch (PHONE §4.2 connect sequence). Writes are serialised through a queue,
 * because Android allows only one outstanding GATT operation.
 */
@SuppressLint("MissingPermission")
class GattLink(
    private val ctx: Context,
    val id4: String,
    private val address: String,
    private val scope: CoroutineScope,
    private val onLine: (String, String) -> Unit,      // (id4, line)
    private val onState: (String, String) -> Unit,     // (id4, state)
    private val onInfo: (String, String) -> Unit,
) {
    private var gatt: BluetoothGatt? = null
    private var cmd: BluetoothGattCharacteristic? = null
    private val ops = Channel<suspend () -> Unit>(Channel.UNLIMITED)
    private var opDone: CompletableDeferred<Boolean>? = null
    private val parts = PartAssembler()
    var lastUseMs = System.currentTimeMillis(); private set
    @Volatile var busy = false   // open ASK / TALK: don't drop
    @Volatile var state = "idle"; private set
    private var pingJob: Job? = null
    private var worker: Job? = null
    var onReady: (() -> Unit)? = null
    var rssi: Int? = null; private set
    /** A connected watch may stop advertising: feed the link RSSI into the band tracker. */
    var onRssi: ((String, Int) -> Unit)? = null

    private fun set(s: String) { state = s; onState(id4, s) }

    fun connect() {
        set("connecting")
        val dev = ctx.getSystemService(BluetoothManager::class.java).adapter.getRemoteDevice(address)
        worker = scope.launch { for (op in ops) op() }
        gatt = dev.connectGatt(ctx, false, cb, BluetoothDevice.TRANSPORT_LE)
        scope.launch { delay(15_000); if (state == "connecting") { L.w("gatt $id4 timeout"); close("failed") } }
    }

    private suspend fun await(block: () -> Boolean): Boolean {
        val d = CompletableDeferred<Boolean>(); opDone = d
        if (!block()) { opDone = null; return false }
        return withTimeoutOrNull(5_000) { d.await() } ?: false
    }

    private val cb = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED) { L.i("gatt $id4 connected"); g.requestMtu(247) }
            else if (newState == BluetoothProfile.STATE_DISCONNECTED) { L.i("gatt $id4 disconnected $status"); close(if (state == "linked") "idle" else "failed") }
        }
        override fun onMtuChanged(g: BluetoothGatt, mtu: Int, status: Int) { L.i("gatt $id4 mtu $mtu"); g.discoverServices() }
        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            val svc = g.getService(Gatt.SERVICE) ?: return close("failed")
            cmd = svc.getCharacteristic(Gatt.CMD)
            val evt = svc.getCharacteristic(Gatt.EVT)
            val info = svc.getCharacteristic(Gatt.INFO)
            ops.trySend {
                if (evt != null) {
                    g.setCharacteristicNotification(evt, true)
                    evt.getDescriptor(Gatt.CCCD)?.let { d -> await { g.writeDescriptor(d, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE) == BluetoothStatusCodes.SUCCESS } }
                }
                if (info != null) await { g.readCharacteristic(info) }
                set("linked")
                pingJob = scope.launch { var n = 0; while (isActive) { delay(1_000); g.readRemoteRssi(); if (++n % 5 == 0) writeNow("PING") } }
                onReady?.invoke()
            }
        }
        override fun onDescriptorWrite(g: BluetoothGatt, d: BluetoothGattDescriptor, status: Int) { opDone?.complete(status == 0) }
        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray, status: Int) {
            if (c.uuid == Gatt.INFO) onInfo(id4, String(value))
            opDone?.complete(status == 0)
        }
        override fun onCharacteristicWrite(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) { opDone?.complete(status == 0) }
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray) {
            String(value).split('\n').filter { it.isNotBlank() }.forEach { l -> parts.feed(l)?.let { onLine(id4, it) } }
        }
        override fun onReadRemoteRssi(g: BluetoothGatt, r: Int, status: Int) { if (status == 0) { rssi = r; onRssi?.invoke(id4, r) } }
    }

    private suspend fun writeNow(text: String): Boolean {
        val g = gatt ?: return false; val c = cmd ?: return false
        return await { g.writeCharacteristic(c, text.toByteArray(), BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT) == BluetoothStatusCodes.SUCCESS }
    }

    /** Queue a command; returns false if not linked or the write failed. */
    suspend fun send(text: String): Boolean {
        if (state != "linked" && state != "connecting") return false
        lastUseMs = System.currentTimeMillis()
        val r = CompletableDeferred<Boolean>()
        ops.send { r.complete(writeNow(text)) }
        val ok = withTimeoutOrNull(8_000) { r.await() } ?: false
        L.i("gatt $id4 > ${text.lineSequence().first()} ${if (ok) "ok" else "FAIL"}")
        return ok
    }

    fun close(newState: String = "idle") {
        pingJob?.cancel(); worker?.cancel(); ops.close()
        runCatching { gatt?.disconnect(); gatt?.close() }
        gatt = null; set(newState)
    }
}
