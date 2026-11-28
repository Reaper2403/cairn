package org.cairn.street

import org.cairn.street.model.Advert
import org.cairn.street.model.BeaconV1
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class BeaconTest {
    private fun fixture(): ByteArray {
        val f = File("../../laptop/fixtures/beacon_v1.hex")
        val hex = if (f.exists()) f.readText().lines().first { it.isNotBlank() && !it.startsWith("#") }
                  else "ff ff 43 01 d0 4d 46 46 07 01 03 3c 76 01 0c 42 01 01 40 01 02 c5"
        return BeaconV1.hex(hex).drop(2).toByteArray() // Android strips the company id
    }

    @Test fun goldenVector() {
        val b = BeaconV1.decode(fixture())!!
        assertEquals("4DD0", b.id4); assertEquals(0x46464DD0L, b.deviceId)
        assertEquals(7, b.seq); assertEquals("RESCUE", b.mode)
        assertEquals("fall", b.bodyState); assertEquals(60, b.bodyConf)
        assertEquals(118, b.hrBpm); assertEquals(1, b.hrTrend); assertEquals(12, b.stillMin)
        assertTrue(b.sosActive); assertTrue(b.needsAttention); assertFalse(b.fallRecent); assertFalse(b.vad)
        assertEquals(1, b.motionLevel); assertEquals(1, b.sosCount); assertEquals(64, b.batteryPct)
        assertEquals("yes", b.lastAnswer); assertEquals(2, b.missedCheckins); assertEquals(-59, b.txPower1m)
    }

    @Test fun rejectsWrongVersionAndMagic() {
        val b = fixture().clone(); b[1] = 2
        assertNull(BeaconV1.decode(b))
        val c = fixture().clone(); c[0] = 0x42
        assertNull(BeaconV1.decode(c))
        assertNull(BeaconV1.decode(ByteArray(5)))
    }

    @Test fun unknownsAndBattery() {
        val b = fixture().clone(); b[10] = 0; b[16] = 0xFF.toByte()
        val d = BeaconV1.decode(b)!!
        assertNull(d.hrBpm); assertNull(d.batteryPct)
    }

    @Test fun classifyNames() {
        assertEquals(Advert.Legacy("17"), Advert.classify("Lifeline-17", null))
        assertEquals(Advert.Dormant("4DD0"), Advert.classify("CAIRN-D4DD0", null))
        assertTrue(Advert.classify("CAIRN-4DD0", fixture()) is Advert.V1)
        assertNull(Advert.classify("Galaxy Buds", null))
    }
}
