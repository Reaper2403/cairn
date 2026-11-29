package org.cairn.street

import android.app.*
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.IBinder
import android.os.VibrationEffect
import android.os.VibratorManager
import kotlinx.coroutines.*
import org.cairn.street.ui.MainActivity

/** Foreground service: connectedDevice always, + microphone only while recording (PHONE §11b). */
class StreetService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val node get() = (application as CairnApp).node

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH_ONGOING, "CAIRN active", NotificationManager.IMPORTANCE_LOW))
        nm.createNotificationChannel(NotificationChannel(CH_ALERT, "CAIRN alerts", NotificationManager.IMPORTANCE_HIGH).apply {
            setBypassDnd(true); enableVibration(true); vibrationPattern = longArrayOf(0, 300, 200, 300, 200, 300)
            setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM),
                AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build())
        })
        startFg(false)
        node.start()
        node.alertSound = ::buzz
        node.notify = { t, b -> nm.notify((System.currentTimeMillis() % 100000).toInt(), Notification.Builder(this, CH_ALERT)
            .setSmallIcon(android.R.drawable.stat_sys_warning).setContentTitle(t).setContentText(b).setContentIntent(open()).setAutoCancel(true).build()) }
        node.setMic = { on -> startFg(on) }
        node.clearNotifications = { nm.activeNotifications.filter { it.id != ID }.forEach { nm.cancel(it.id) } }
        // Keep the CPU (and so BLE scan callbacks, beacon forwarding, WS) alive with the screen off during a shift.
        wake = getSystemService(android.os.PowerManager::class.java)
            .newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK, "cairn:shift").apply { setReferenceCounted(false) }
        scope.launch { node.status.collect { st -> if (st.shiftStarted) { if (wake?.isHeld == false) { wake?.acquire(); L.i("wake lock on (shift)") } } else wake?.takeIf { it.isHeld }?.release() } }
        // Watchdog: if the scanner stopped delivering results (OS throttled/stopped it), restart it.
        scope.launch { while (isActive) { delay(20_000); node.scanWatchdog() } }
        scope.launch {
            while (isActive) {
                delay(3000)
                val n = node.store.cases.value.values.count { !it.lost }
                nm.notify(ID, ongoing("CAIRN active: $n victims nearby"))
            }
        }
    }

    private fun open() = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
    private fun ongoing(text: String) = Notification.Builder(this, CH_ONGOING).setSmallIcon(android.R.drawable.ic_dialog_map)
        .setContentTitle("CAIRN Street Node").setContentText(text).setOngoing(true).setContentIntent(open()).build()

    private fun startFg(mic: Boolean) {
        val type = ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE or (if (mic) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0)
        runCatching { startForeground(ID, ongoing("CAIRN active"), type) }.onFailure { L.w("startForeground mic=$mic", it) }
    }

    private fun buzz() {
        val v = getSystemService(VibratorManager::class.java).defaultVibrator
        v.vibrate(VibrationEffect.createWaveform(longArrayOf(0, 300, 200, 300, 200, 300), -1))
        runCatching {
            RingtoneManager.getRingtone(this, RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION))
                ?.apply { audioAttributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build() }?.play()
        }
    }

    private var wake: android.os.PowerManager.WakeLock? = null
    override fun onDestroy() { wake?.takeIf { it.isHeld }?.release(); scope.cancel(); super.onDestroy() }

    companion object {
        const val ID = 1; const val CH_ONGOING = "ongoing"; const val CH_ALERT = "alerts"
        fun start(ctx: Context) = ctx.startForegroundService(Intent(ctx, StreetService::class.java))
    }
}
