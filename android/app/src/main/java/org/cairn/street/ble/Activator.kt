package org.cairn.street.ble

import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.bluetooth.le.*
import android.content.Context
import kotlinx.coroutines.*
import org.cairn.street.L
import org.cairn.street.logic.Activation
import java.security.SecureRandom

/** Activation target path: a 30 s legacy, non-connectable advert (PHONE §6.4). */
@SuppressLint("MissingPermission")
class Activator(ctx: Context, private val scope: CoroutineScope) {
    private val adv = ctx.getSystemService(BluetoothManager::class.java).adapter?.bluetoothLeAdvertiser
    private val rnd = SecureRandom()
    private var job: Job? = null
    private val cb = object : AdvertiseCallback() {
        override fun onStartSuccess(s: AdvertiseSettings) { L.i("activation advert on") }
        override fun onStartFailure(e: Int) { L.w("activation advert failed $e") }
    }

    fun nonce() = rnd.nextInt().toLong() and 0xFFFFFFFFL

    fun advertise(key: ByteArray, area: Int = 1) {
        val a = adv ?: return
        job?.cancel(); runCatching { a.stopAdvertising(cb) }
        val bytes = Activation.advert(key, area, nonce(), System.currentTimeMillis() / 1000)
        val settings = AdvertiseSettings.Builder().setAdvertiseMode(AdvertiseSettings.ADVERTISE_MODE_LOW_LATENCY)
            .setTxPowerLevel(AdvertiseSettings.ADVERTISE_TX_POWER_HIGH).setConnectable(false).setTimeout(0).build()
        val data = AdvertiseData.Builder().addManufacturerData(0xFFFF, bytes).setIncludeDeviceName(false).build()
        runCatching { a.startAdvertising(settings, data, cb) }.onFailure { L.w("advertise", it) }
        job = scope.launch { delay(30_000); runCatching { a.stopAdvertising(cb) }; L.i("activation advert off") }
    }
}
