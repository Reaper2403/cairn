package org.cairn.street.logic

import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/** WATCH App. F: 11-byte message type|area|nonce|ts (LE), tag = HMAC-SHA256[0..4]. */
object Activation {
    const val ACTIVATE = 0xA1
    const val DISARM = 0xA0

    fun message(type: Int, area: Int, nonce: Long, ts: Long): ByteArray {
        val m = ByteArray(11)
        m[0] = type.toByte()
        m[1] = area.toByte(); m[2] = (area shr 8).toByte()
        for (i in 0..3) m[3 + i] = (nonce shr (8 * i)).toByte()
        for (i in 0..3) m[7 + i] = (ts shr (8 * i)).toByte()
        return m
    }

    fun tag(key: ByteArray, msg: ByteArray): ByteArray {
        val mac = Mac.getInstance("HmacSHA256"); mac.init(SecretKeySpec(key, "HmacSHA256"))
        return mac.doFinal(msg).copyOf(4)
    }

    /** Text command for the GATT demo path: ACTIVATE,0001,DEADBEEF,1795867200,87d107ff */
    fun command(key: ByteArray, type: Int, area: Int, nonce: Long, ts: Long): String {
        val t = tag(key, message(type, area, nonce, ts))
        val name = if (type == ACTIVATE) "ACTIVATE" else "DISARM"
        return "$name,%04X,%08X,%d,%s".format(area, nonce, ts, hex(t))
    }

    /** Manufacturer data for AdvertiseData.addManufacturerData(0xFFFF, …): 43 01 + msg + tag. */
    fun advert(key: ByteArray, area: Int, nonce: Long, ts: Long): ByteArray {
        val m = message(ACTIVATE, area, nonce, ts)
        return byteArrayOf(0x43, 0x01) + m + tag(key, m)
    }

    fun hex(b: ByteArray) = b.joinToString("") { "%02x".format(it) }
    fun parseKey(hex: String): ByteArray? =
        hex.trim().takeIf { it.length == 32 && it.all { c -> c.isDigit() || c.lowercaseChar() in 'a'..'f' } }
            ?.chunked(2)?.map { it.toInt(16).toByte() }?.toByteArray()
}
