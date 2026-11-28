package org.cairn.street

import org.cairn.street.logic.Parse
import org.cairn.street.logic.QwenChat
import org.junit.Assert.*
import org.junit.Test

class ModelParseTest {
    @Test fun victimValid() {
        val o = Parse.firstJsonObject("""{"answer": "yes", "trapped": "yes", "injury": ["leg"], "others_present": 0, "conscious": "yes", "distress": "high", "lang": "en", "needs_human": false}<|im_end|>""")!!
        val v = Parse.victim(o, "interp-s2")!!
        assertEquals("yes", v.trapped); assertEquals(listOf("leg"), v.injury); assertEquals("model", v.source); assertEquals("interp-s2", v.model_version)
    }

    @Test fun victimRejectsBadEnums() {
        val o = Parse.firstJsonObject("""{"answer": "maybe", "trapped": "yes", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "en", "needs_human": false}""")!!
        assertNull(Parse.victim(o, "x"))
        val o2 = Parse.firstJsonObject("""{"answer": "yes", "trapped": "yes", "injury": ["foot"], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "en", "needs_human": false}""")!!
        assertNull(Parse.victim(o2, "x"))
    }

    @Test fun rescuerValidAndWatchId() {
        val o = Parse.firstJsonObject("""<think></think>{"people": 2, "location_text": "basement of Linden 4", "conscious": ["no", "yes"], "injury": [], "hazards": ["water"], "needs": ["medical"], "urgency": "high", "mentions_watch": null, "needs_human": false}""")!!
        val r = Parse.rescuer(o, "v")!!
        assertEquals(2, r.people); assertEquals(listOf("no", "yes"), r.conscious); assertNull(r.mentions_watch)
        val bad = Parse.firstJsonObject("""{"people": 1, "location_text": null, "conscious": ["yes"], "injury": [], "hazards": [], "needs": [], "urgency": "low", "mentions_watch": "4DD", "needs_human": false}""")!!
        assertNull(Parse.rescuer(bad, "v"))
    }

    @Test fun garbageIsNull() {
        assertNull(Parse.firstJsonObject("sorry I cannot"))
        assertNull(Parse.firstJsonObject("{not json}"))
    }

    @Test fun chatFormat() {
        assertEquals("<|im_start|>user\nX<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", QwenChat.suffix("X"))
    }
}
