package org.cairn.street.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.*
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import org.cairn.street.CairnApp
import org.cairn.street.StreetService
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val node get() = (application as CairnApp).node
    private val perms = arrayOf(
        Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_ADVERTISE,
        Manifest.permission.NEARBY_WIFI_DEVICES, Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS,
    )
    private val granted = mutableStateOf(false)
    private val ask = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { refresh() }
    private val askLoc = registerForActivityResult(ActivityResultContracts.RequestPermission()) { node.hotspot.start() }

    private fun refresh() {
        granted.value = perms.all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }
        if (granted.value) StreetService.start(this)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        refresh()
        // adb shell am start -n org.cairn.street/.ui.MainActivity --ez selftest true  → runs the S9 cases through the loaded Interpreter
        if (intent?.getBooleanExtra("selftest", false) == true) node.scope.launch { kotlinx.coroutines.delay(1000); while (node.status.value.modelState.startsWith("loading")) kotlinx.coroutines.delay(500); node.modelSelfTest() }
        intent?.getStringExtra("stt_clip")?.let { c -> org.cairn.street.L.i("debug stt_clip $c"); node.scope.launch { kotlinx.coroutines.delay(3000); node.debugTranscribe(c) } }
        setContent {
            CairnTheme {
                if (!granted.value) PermissionScreen { ask.launch(perms) }
                else App()
            }
        }
    }

    override fun onNewIntent(intent: android.content.Intent) {
        super.onNewIntent(intent)
        if (intent.getBooleanExtra("selftest", false)) node.modelSelfTest()
        intent.getStringExtra("stt_clip")?.let { org.cairn.street.L.i("debug stt_clip $it"); node.debugTranscribe(it) }
    }

    override fun onResume() { super.onResume(); if (granted.value) node.setForeground(true) }
    override fun onPause() { super.onPause(); if (granted.value) node.setForeground(false) }

    @Composable
    private fun App() {
        val nav = rememberNavController()
        val st by node.status.collectAsStateWithLifecycle()
        val hs by node.hotspot.state.collectAsStateWithLifecycle()
        LaunchedEffect(hs.error) { if (hs.error == "needs location permission") askLoc.launch(Manifest.permission.ACCESS_FINE_LOCATION) }
        NavHost(nav, startDestination = if (st.shiftStarted) "near" else "start") {
            composable("start") { StartScreen(node) { node.startShift(); nav.navigate("near") { popUpTo("start") { inclusive = true } } } }
            composable("near") { NearMeScreen(node, nav) }
            composable("finder/{id}") { FinderScreen(node, it.arguments!!.getString("id")!!, nav) }
            composable("victim/{id}") { VictimScreen(node, it.arguments!!.getString("id")!!, nav) }
            composable("link/{id}") { LinkingScreen(node, it.arguments!!.getString("id")!!, nav) }
            composable("talk/{id}") { TalkScreen(node, it.arguments!!.getString("id")!!, nav) }
            composable("report") { ReportScreen(node, nav) }
            composable("settings") { SettingsScreen(node, nav) }
        }
        // Full-screen interrupts: alerts override everything (UI S10), then tasks (S7)
        // A new task from command wins over a proximity alert: the operator's order is the newer, in-app update.
        val alert = st.alerts.firstOrNull()
        if (st.task?.state == "new") TaskOverlay(node, st.task!!, nav)
        else if (alert != null) AlertOverlay(node, alert, nav)
    }
}
