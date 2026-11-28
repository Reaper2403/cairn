package org.cairn.street.speech

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import org.cairn.street.L
import java.io.File
import java.util.Locale

/**
 * On-device STT + offline TTS (PHONE §6.6). Must be used on the main thread.
 */
class Speech(private val ctx: Context) {
    val onDeviceAvailable: Boolean = runCatching { SpeechRecognizer.isOnDeviceRecognitionAvailable(ctx) }.getOrDefault(false)
    private var rec: SpeechRecognizer? = null
    private var tts: TextToSpeech? = null
    @Volatile var ttsReady = false; private set

    init {
        tts = TextToSpeech(ctx) { s -> ttsReady = s == TextToSpeech.SUCCESS; L.i("tts ready=$ttsReady") }
    }

    fun speak(text: String, lang: String = "en") {
        val t = tts ?: return
        if (!ttsReady) return
        t.language = Locale.forLanguageTag(lang)
        t.speak(text, TextToSpeech.QUEUE_ADD, null, "cairn-${System.nanoTime()}")
    }

    /** English uses the phone's own variant (on-device packs are per region: this phone has en-GB, not en-US). */
    private fun locale(lang: String?) = when (lang) {
        "de" -> "de-DE"; "ar" -> "ar"
        else -> Locale.getDefault().takeIf { it.language == "en" }?.toLanguageTag() ?: "en-GB"
    }

    /**
     * Live mic recognition. [onPartial] gets partial text; [onFinal] gets the final transcript or null with an error.
     * If [wav] is given, tries EXTRA_AUDIO_SOURCE (best effort, PHONE §11b); the caller falls back to speaker→mic.
     */
    fun listen(lang: String?, onPartial: (String) -> Unit, onFinal: (String?, String?) -> Unit, wav: File? = null, onReady: () -> Unit = {}) {
        if (!onDeviceAvailable) { onFinal(null, "voice not understood offline"); return }
        stop()
        val r = SpeechRecognizer.createOnDeviceSpeechRecognizer(ctx); rec = r
        var pfd: ParcelFileDescriptor? = null
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, locale(lang))
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            if (wav != null) {
                // Raw 16 kHz mono PCM through a pipe (the recognizer expects raw audio, not a WAV header).
                val pipe = ParcelFileDescriptor.createPipe()
                pfd = pipe[0]
                Thread {
                    runCatching {
                        ParcelFileDescriptor.AutoCloseOutputStream(pipe[1]).use { out ->
                            wav.inputStream().use { it.skip(44); it.copyTo(out) }
                        }
                    }
                }.start()
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, pfd)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, android.media.AudioFormat.ENCODING_PCM_16BIT)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, 16000)
            }
        }
        r.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(p: Bundle?) { onReady() }
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(v: Float) {}
            override fun onBufferReceived(b: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onError(e: Int) { L.w("stt error $e"); runCatching { pfd?.close() }; onFinal(null, "stt error $e") }
            override fun onResults(b: Bundle?) {
                runCatching { pfd?.close() }
                val t = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.takeIf { it.isNotBlank() }
                L.i("stt result: ${t ?: "(empty)"}")
                onFinal(t, if (t == null) "empty result" else null)
            }
            override fun onPartialResults(b: Bundle?) { b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.let(onPartial) }
            override fun onEvent(t: Int, p: Bundle?) {}
        })
        r.startListening(i)
    }

    fun finish() { rec?.stopListening() }
    fun stop() { runCatching { rec?.destroy() }; rec = null }
    fun shutdown() { stop(); tts?.shutdown() }
}
