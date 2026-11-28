package org.cairn.street

import org.cairn.street.ble.Cmd
import org.cairn.street.ble.PartAssembler
import org.cairn.street.ble.ProximityTracker
import org.cairn.street.logic.Activation
import org.cairn.street.logic.LineDedup
import org.cairn.street.model.Snapshot
import org.cairn.street.model.WatchLine
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class ProtocolTest {
    @Test fun hmacVector() {
        val key = ByteArray(16) { it.toByte() }
        val msg = Activation.message(Activation.ACTIVATE, 0x0001, 0xDEADBEEFL, 1795867200L)
        assertEquals("a10100efbeadde40c20a6b", Activation.hex(msg))
        assertEquals("87d107ff", Activation.hex(Activation.tag(key, msg)))
        assertEquals("ACTIVATE,0001,DEADBEEF,1795867200,87d107ff",
            Activation.command(key, Activation.ACTIVATE, 1, 0xDEADBEEFL, 1795867200L))
        assertEquals("4301a10100efbeadde40c20a6b87d107ff", Activation.hex(Activation.advert(key, 1, 0xDEADBEEFL, 1795867200L)))
        assertEquals(16, Activation.parseKey("000102030405060708090a0b0c0d0e0f")!!.size)
        assertNull(Activation.parseKey(""))
    }

    @Test fun partReassembly() {
        val p = PartAssembler()
        assertEquals("EVT,mode,LINKED,link", p.feed("EVT,mode,LINKED,link"))
        assertNull(p.feed("PART,1/3,SNAP,{\"a\""))
        assertNull(p.feed("PART,2/3,:1,\"b\""))
        assertEquals("SNAP,{\"a\":1,\"b\":2}", p.feed("PART,3/3,:2}"))
        // a new PART,1 drops the partial buffer
        assertNull(p.feed("PART,1/2,xx"))
        assertNull(p.feed("PART,1/2,ab"))
        assertEquals("abcd", p.feed("PART,2/2,cd"))
        // out of order part is dropped
        assertNull(p.feed("PART,2/2,zz"))
    }

    @Test fun commandFormatting() {
        assertEquals("ASK,ARE_YOU_TRAPPED,7", Cmd.ask("ARE_YOU_TRAPPED"))
        assertEquals("HELLO,P1", Cmd.hello())
        assertEquals("JOIN\nnet\npw", Cmd.join("net", "pw"))
        assertEquals("SHOW,OFFICIAL,Water rising, go up", Cmd.show("OFFICIAL", "Water rising,\ngo up"))
        assertEquals("PROX,near", Cmd.prox("near"))
        assertEquals("TIME,1795867200", Cmd.time(1795867200))
    }

    @Test fun snapshotFixtureAndNulls() {
        val f = File("../../laptop/fixtures/snapshot_v1.json")
        val s = Snapshot.parse(f.readText())!!
        assertEquals("4DD0", s.deviceId); assertEquals(118, s.hrBpm); assertEquals("ARE_YOU_TRAPPED", s.lastQuestionId)
        val n = Snapshot.parse("""{"schema":"cairn.watch.v1","device_id":"4DD0","seq":1,"vitals":{"hr_bpm":null},"device":null,"zz":{"new":1}}""")!!
        assertNull(n.hrBpm); assertNull(n.batteryPct); assertNull(n.lang)
        assertNull(Snapshot.parse("not json"))
    }

    @Test fun watchLines() {
        val e = WatchLine.parse("EVT,answer,ARE_YOU_TRAPPED,yes,wrist") as WatchLine.Evt
        assertEquals("answer", e.name); assertEquals(listOf("ARE_YOU_TRAPPED", "yes", "wrist"), e.args)
        assertEquals(WatchLine.Hello("4DD0", "192.168.1.5"), WatchLine.parse("HELLO,4DD0,192.168.1.5"))
        assertTrue(WatchLine.parse("SNAP,{\"seq\":3}") is WatchLine.Snap)
    }

    @Test fun dedup() {
        val d = LineDedup()
        assertTrue(d.snapshotIsNew("4DD0", 5)); assertFalse(d.snapshotIsNew("4DD0", 5)); assertTrue(d.snapshotIsNew("4DD0", 6))
        assertTrue(d.eventIsNew("4DD0", "EVT,x", 0)); assertFalse(d.eventIsNew("4DD0", "EVT,x", 500)); assertTrue(d.eventIsNew("4DD0", "EVT,x", 1600))
    }

    @Test fun proximityHysteresisAndTrend() {
        val p = ProximityTracker()
        var t = 0L
        repeat(10) { p.add(-80, t); t += 1000 }
        assertEquals("in_range", p.band)
        // strong signal: band changes only after 5 s hold
        repeat(4) { p.add(-55, t); t += 1000 }
        assertEquals("in_range", p.band)
        repeat(8) { p.add(-55, t); t += 1000 }
        assertEquals("very_close", p.band)
        assertEquals(1, ProximityTracker().also { var tt = 0L; repeat(6) { _ -> it.add(-85, tt); tt += 1000 }; repeat(6) { _ -> it.add(-65, tt); tt += 1000 } }.trend)
        // weaker transmitter shifts thresholds down
        assertEquals("near", ProximityTracker(-69).rawBand(-80))
        val first = ProximityTracker(); first.add(-40, 0)
        assertEquals("near", first.band) // never very_close on the first reading
        first.add(-40, 2000); assertEquals("near", first.band)
        first.add(-40, 5000); assertEquals("very_close", first.band)
        p.tick(t + 11_000); assertEquals("unknown", p.band)
    }
}
