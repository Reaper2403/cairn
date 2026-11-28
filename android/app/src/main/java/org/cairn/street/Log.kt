package org.cairn.street

import android.util.Log

object L {
    const val TAG = "CAIRN"
    fun i(m: String) { Log.i(TAG, m) }
    fun w(m: String, t: Throwable? = null) { Log.w(TAG, m, t) }
}
