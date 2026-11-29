package org.cairn.street.audio

import android.annotation.SuppressLint
import android.media.*
import kotlinx.coroutines.*
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** 16 kHz mono 16-bit WAV, ≤ 8 s (PHONE §6.5). */
object Wav {
    const val RATE = 16_000
    const val MAX_S = 8

    fun header(dataLen: Int): ByteArray = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).apply {
        put("RIFF".toByteArray()); putInt(36 + dataLen); put("WAVE".toByteArray())
        put("fmt ".toByteArray()); putInt(16); putShort(1); putShort(1); putInt(RATE); putInt(RATE * 2); putShort(2); putShort(16)
        put("data".toByteArray()); putInt(dataLen)
    }.array()

    /**
     * Make a rescuer voice note loud and clean for the watch speaker (like the Gradium phrases):
     * trim leading/trailing silence (keep 80 ms), gain to ~−16 dBFS RMS on the speech part (max ×30), soft limiter below −1 dBFS.
     */
    fun normalizeVoice(f: File) {
        val b = f.readBytes(); if (b.size <= 46) return
        val sb = ByteBuffer.wrap(b, 44, b.size - 44).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
        val x = ShortArray(sb.remaining()).also { sb.get(it) }
        val peak = x.maxOf { kotlin.math.abs(it.toInt()) }.coerceAtLeast(1)
        val thr = maxOf(300, peak / 20)   // silence threshold
        val first = x.indexOfFirst { kotlin.math.abs(it.toInt()) > thr }; val last = x.indexOfLast { kotlin.math.abs(it.toInt()) > thr }
        if (first < 0) return
        val pad = RATE * 80 / 1000
        val seg = x.copyOfRange(maxOf(0, first - pad), minOf(x.size, last + pad))
        // RMS over 20 ms frames that contain speech
        val fr = RATE / 50; var acc = 0.0; var n = 0
        for (i in 0 until seg.size / fr) {
            var e = 0.0; for (j in 0 until fr) { val v = seg[i * fr + j].toDouble(); e += v * v }
            val rms = kotlin.math.sqrt(e / fr); if (rms > thr / 2) { acc += e; n += fr }
        }
        val rms = if (n > 0) kotlin.math.sqrt(acc / n) else peak / 4.0
        val gain = (32767 * 0.158 / rms).coerceIn(1.0, 30.0)   // −16 dBFS RMS
        val lim = 32767 * 0.89; val top = 32767 * 0.89 + (32767 * 0.891 - 32767 * 0.89)   // ≈ −1 dBFS ceiling
        val out = ShortArray(seg.size) { i ->
            val v = seg[i] * gain; val a = kotlin.math.abs(v)
            val y = if (a <= lim * 0.7) a else { val k = lim * 0.7; k + (lim - k) * kotlin.math.tanh((a - k) / (lim - k)) }
            (kotlin.math.sign(v) * minOf(y, top)).toInt().toShort()
        }
        val ob = ByteBuffer.allocate(out.size * 2).order(ByteOrder.LITTLE_ENDIAN); out.forEach { ob.putShort(it) }
        f.writeBytes(header(out.size * 2) + ob.array())
    }

    fun durationS(f: File) = ((f.length() - 44).coerceAtLeast(0) / (RATE * 2.0))
}

class Recorder {
    private var job: Job? = null
    private var rec: AudioRecord? = null
    @Volatile var level = 0f; private set
    @Volatile var elapsedMs = 0L; private set

    @SuppressLint("MissingPermission")
    /** voiceNote = rescuer voice for the watch speaker: VOICE_COMMUNICATION + AGC/NS (louder); else raw VOICE_RECOGNITION (for STT). */
    fun start(scope: CoroutineScope, out: File, voiceNote: Boolean = false, onDone: (File?) -> Unit) {
        val min = AudioRecord.getMinBufferSize(Wav.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val src = if (voiceNote) MediaRecorder.AudioSource.VOICE_COMMUNICATION else MediaRecorder.AudioSource.VOICE_RECOGNITION
        val r = AudioRecord(src, Wav.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min, 4096))
        if (voiceNote) {
            if (android.media.audiofx.AutomaticGainControl.isAvailable()) runCatching { android.media.audiofx.AutomaticGainControl.create(r.audioSessionId)?.enabled = true }
            if (android.media.audiofx.NoiseSuppressor.isAvailable()) runCatching { android.media.audiofx.NoiseSuppressor.create(r.audioSessionId)?.enabled = true }
        }
        rec = r
        job = scope.launch(Dispatchers.IO) {
            val pcm = java.io.ByteArrayOutputStream()
            val buf = ShortArray(1024); val t0 = System.currentTimeMillis()
            r.startRecording()
            try {
                while (isActive && pcm.size() < Wav.RATE * 2 * Wav.MAX_S) {
                    val n = r.read(buf, 0, buf.size); if (n <= 0) continue
                    val bb = ByteBuffer.allocate(n * 2).order(ByteOrder.LITTLE_ENDIAN)
                    var peak = 0
                    for (i in 0 until n) { bb.putShort(buf[i]); peak = maxOf(peak, kotlin.math.abs(buf[i].toInt())) }
                    pcm.write(bb.array()); level = peak / 32768f; elapsedMs = System.currentTimeMillis() - t0
                }
            } finally {
                // stop() cancels this job: hand the result over in a non-cancellable block or onDone never runs
                withContext(NonCancellable) {
                    runCatching { r.stop(); r.release() }
                    val data = pcm.toByteArray()
                    if (cancelled || data.isEmpty()) withContext(Dispatchers.Main) { onDone(null) }
                    else { out.writeBytes(Wav.header(data.size) + data); withContext(Dispatchers.Main) { onDone(out) } }
                }
            }
        }
    }
    @Volatile private var cancelled = false
    fun stop() { job?.cancel() }
    fun cancel() { cancelled = true; job?.cancel() }
}

object Player {
    private var mp: MediaPlayer? = null
    fun play(f: File, onEnd: () -> Unit = {}) {
        stop()
        mp = MediaPlayer().apply {
            setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build())
            setDataSource(f.absolutePath); setOnCompletionListener { onEnd() }; prepare(); start()
        }
    }
    fun isPlaying() = runCatching { mp?.isPlaying == true }.getOrDefault(false)
    fun position() = mp?.let { runCatching { it.currentPosition to it.duration }.getOrNull() }
    fun stop() { runCatching { mp?.release() }; mp = null }
}
