package org.cairn.street.ble

import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.bluetooth.le.*
import android.content.Context
import android.os.ParcelUuid
import org.cairn.street.L
import org.cairn.street.model.Advert

/** One long-running scan (Android throttles >5 starts/30 s). PHONE §6.1 filters. */
@SuppressLint("MissingPermission")
class Scanner(ctx: Context, private val onAdvert: (Advert, String, Int) -> Unit) {
    private val bt = ctx.getSystemService(BluetoothManager::class.java).adapter
    private var running = false
    private var lowLatency = true
    var ignoredVersions = 0; private set
    var lastResultMs = 0L; private set
    val ready get() = bt?.isEnabled == true

    private val cb = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, r: ScanResult) = handle(r)
        override fun onBatchScanResults(results: MutableList<ScanResult>) = results.forEach(::handle)
        override fun onScanFailed(errorCode: Int) { L.w("scan failed $errorCode"); running = false }
    }

    private fun handle(r: ScanResult) {
        lastResultMs = System.currentTimeMillis()
        val rec = r.scanRecord
        val mfg = rec?.getManufacturerSpecificData(0xFFFF)
        val name = rec?.deviceName ?: r.device.name
        val a = Advert.classify(name, mfg)
        if (a == null) { if (mfg != null && mfg.size >= 2 && mfg[0] == 0x43.toByte()) ignoredVersions++; return }
        onAdvert(a, r.device.address, r.rssi)
    }

    fun start(foreground: Boolean = true) {
        val s = bt?.bluetoothLeScanner ?: return
        if (running && lowLatency == foreground) return
        if (running) runCatching { s.stopScan(cb) }
        lowLatency = foreground
        val filters = listOf(
            ScanFilter.Builder().setManufacturerData(0xFFFF, byteArrayOf(0x43, 0x01), byteArrayOf(-1, -1)).build(),
            ScanFilter.Builder().setServiceUuid(ParcelUuid(Gatt.SERVICE)).build(),
            ScanFilter.Builder().setDeviceName(Advert.LEGACY_NAME).build(),
        )
        val settings = ScanSettings.Builder()
            .setScanMode(if (foreground) ScanSettings.SCAN_MODE_LOW_LATENCY else ScanSettings.SCAN_MODE_BALANCED)
            .setCallbackType(ScanSettings.CALLBACK_TYPE_ALL_MATCHES)
            .setLegacy(false).setPhy(ScanSettings.PHY_LE_ALL_SUPPORTED)
            .build()
        runCatching { s.startScan(filters, settings, cb); running = true; L.i("scan started fg=$foreground") }
            .onFailure { L.w("scan start", it) }
    }

    /** Force a fresh scan (stop + start); used by the watchdog when results stop arriving. */
    fun restart(foreground: Boolean) { stop(); start(foreground) }
    val isRunning get() = running

    fun stop() { if (running) runCatching { bt?.bluetoothLeScanner?.stopScan(cb) }; running = false }
}
