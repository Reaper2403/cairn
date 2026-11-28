package org.cairn.street.ui

import android.os.BatteryManager
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.cairn.street.net.CmdState
import org.cairn.street.wifi.HotspotState

/** PHONE_UI §2: top bar 72 dp + content + bottom action area. */
@Composable
fun Screen(
    title: String, sub: String?, cmd: CmdState, hs: HotspotState, onBack: (() -> Unit)? = null, onTitleLong: (() -> Unit)? = null,
    bottom: @Composable ColumnScope.() -> Unit = {}, content: @Composable ColumnScope.() -> Unit,
) {
    val ctx = LocalContext.current
    val batt = remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { while (true) { batt.intValue = ctx.getSystemService(BatteryManager::class.java).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY); kotlinx.coroutines.delay(30_000) } }
    Column(Modifier.fillMaxSize().background(C.bg).systemBarsPadding()) {
        Row(Modifier.fillMaxWidth().height(72.dp).padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            if (onBack != null) Text("‹", color = C.text, fontSize = 32.sp, modifier = Modifier.clickable(onClick = onBack).padding(end = 12.dp))
            Column(Modifier.weight(1f).let { m -> if (onTitleLong != null) m.clickable(onClick = onTitleLong) else m }) {
                Text(title, color = C.text, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (sub != null) Text(sub, color = C.dim, fontSize = 13.sp, maxLines = 1)
            }
            if (cmd.connected) Chip("CMD", C.interpBg, C.go) else Chip("OFFLINE", C.offlineBg, C.offline)
            Spacer(Modifier.width(6.dp))
            Chip("HOTSPOT", if (hs.on) C.surfaceHi else C.offlineBg, if (hs.on) C.radio else C.offline)
            Spacer(Modifier.width(6.dp))
            Text("${batt.intValue}%", color = C.dim, fontSize = 12.sp)
        }
        Box(Modifier.fillMaxWidth().height(1.dp).background(C.divider))
        Column(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 16.dp), content = content)
        Column(Modifier.fillMaxWidth().background(C.bg).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp), content = bottom)
    }
}
