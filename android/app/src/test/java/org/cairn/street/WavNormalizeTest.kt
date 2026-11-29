package org.cairn.street

import org.cairn.street.audio.Wav
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

class WavNormalizeTest {
    @Test fun quietVoiceIsTrimmedAndBoosted() {
        val r = Wav.RATE
        val pcm = ShortArray(r * 3) { i -> if (i in r until 2 * r) (600 * kotlin.math.sin(2 * Math.PI * 220 * i / r)).toInt().toShort() else 0 }
        val bb = ByteBuffer.allocate(pcm.size * 2).order(ByteOrder.LITTLE_ENDIAN).also { b -> pcm.forEach { b.putShort(it) } }
        val f = File.createTempFile("voice", ".wav"); f.writeBytes(Wav.header(pcm.size * 2) + bb.array())
        Wav.normalizeVoice(f)
        val out = ByteBuffer.wrap(f.readBytes(), 44, (f.length() - 44).toInt()).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().let { s -> ShortArray(s.remaining()).also { s.get(it) } }
        val dur = out.size.toDouble() / r
        val rms = kotlin.math.sqrt(out.map { it.toDouble() * it }.average())
        val peak = out.maxOf { kotlin.math.abs(it.toInt()) }
        println("dur=$dur rms=${20 * kotlin.math.log10(rms / 32767)} dBFS peak=${20 * kotlin.math.log10(peak / 32767.0)} dBFS")
        assertTrue("trimmed", dur in 1.0..1.3)
        assertTrue("louder", rms > 3000)
        assertTrue("no clipping", peak < 32767 * 0.9)
    }
}
