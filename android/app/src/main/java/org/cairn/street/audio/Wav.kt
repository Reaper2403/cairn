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

    fun durationS(f: File) = ((f.length() - 44).coerceAtLeast(0) / (RATE * 2.0))
}

class Recorder {
    private var job: Job? = null
    private var rec: AudioRecord? = null
    @Volatile var level = 0f; private set
    @Volatile var elapsedMs = 0L; private set

    @SuppressLint("MissingPermission")
    fun start(scope: CoroutineScope, out: File, onDone: (File?) -> Unit) {
        val min = AudioRecord.getMinBufferSize(Wav.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val r = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, Wav.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min, 4096))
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
