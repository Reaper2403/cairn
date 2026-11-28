package org.cairn.street

import android.app.Application

class CairnApp : Application() {
    lateinit var node: Node
    override fun onCreate() { super.onCreate(); instance = this; node = Node(this) }
    companion object { lateinit var instance: CairnApp }
}
