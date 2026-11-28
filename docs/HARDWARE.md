# Hardware and firmware notes (hard-won, read before touching firmware)

## Board: Waveshare ESP32-S3-Touch-AMOLED-1.8
- ESP32-S3R8, **8 MB PSRAM, 16 MB flash**, BLE 5 + Wi-Fi 2.4 GHz. USB port `/dev/cu.usbmodem101` (USB-Serial/JTAG).
- **Display driver is CO5300, not SH8601** (the wiki is wrong for this revision; SH8601 gives a blank screen). Use `Arduino_CO5300(bus, -1, 0, 368, 448, 0,0,0,0)` on `Arduino_ESP32QSPI(12, 11, 4, 5, 6, 7)`.
- Before `gfx->begin()`: toggle the **TCA9554 IO expander (I2C 0x20)** pins P0–P2 low then high: `reg 0x03 = 0xF8`, `reg 0x01 = 0x00`, wait 20 ms, `reg 0x01 = 0x07`, wait 120 ms.
- I2C SDA 15 / SCL 14. IMU **QMI8658 @0x6B** (WHO_AM_I 0x05; ±8 g → /4096, ±512 dps → /64). Touch **FT3168 @0x38** (reg 0x02: count, 0x03–0x06: coordinates). Audio codec **ES8311 @0x18**, I2S MCLK 16, BCLK 9, WS 45, DOUT 10, DIN 8, speaker amp enable **GPIO 46** (keep LOW unless playing). BOOT button GPIO 0.
- Other parts: one mic, a speaker, PCF85063 RTC, AXP2101 PMU, microSD. **No vibration motor, no LoRa.**
- Use the full-screen canvas: `Arduino_Canvas(368,448,panel)` (framebuffer in PSRAM) and `flush()` at about 20 fps, which avoids flicker.
- The IMU and mic code came from the user's earlier **Amber** project (`Reaper2403/amber-tinyml-portfolio`, local `~/Documents/amber_firmware_ble_build`). Those trained int8 models (IMU 100 KB with 6 office classes, audio 31 KB with 4 classes) are **references only**. Their labels aren't emergency labels, so they need retraining.

## Build and flash
```bash
cd firmware
arduino-cli compile --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M,PartitionScheme=app3M_fat9M_16MB --library ~/Developer/Arduino/libraries/GFX_Library_for_Arduino lifeline_watch_ui
arduino-cli upload -p /dev/cu.usbmodem101 --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M,PartitionScheme=app3M_fat9M_16MB lifeline_watch_ui
```
- Sketchbook is local at ~/Developer/Arduino (export `ARDUINO_DIRECTORIES_USER=~/Developer/Arduino`); ~/Documents/Arduino is iCloud-offloaded and hangs the compile. esp32 core 3.3.3, NimBLE-Arduino 2.5.0, GFX Library 1.6.2, XPowersLib 0.3.3. Two copies of GFX are installed. Pass `--library` as above, and use `setBrightness()` (not `Display_Brightness`).
- `es8311.c/.h/_reg.h` are copied into each sketch folder (from Waveshare example 15_ES8311).
- In `.ino` files, Arduino's auto-generated prototypes break on enum parameters: pass `int` and cast.
- Don't name a variable `link` (clashes with POSIX `link()`).

## Gotchas that cost time
- **If the USB port disappears or flashing fails:** hold **BOOT**, replug USB, keep holding while flashing. Opening the serial port resets or re-enumerates the board, so start logging right after a reset.
- **zsh:** never use `path` as a shell variable name (it's tied to `$PATH`).
- **macOS Bluetooth from this Claude app is blocked (exit 134).** Bluetooth scripts (`laptop/rescuer.py`) must run in the macOS **Terminal** app, which prompts for Bluetooth permission. The ESP32 can be used as the scanner instead.
- Reading serial in a loop: use the scratchpad venv with pyserial. Don't let a logger hold the port while uploading (`pkill -f serlog.py`).
- The Garmin must have **heart-rate broadcast** switched on. It reconnects about 15–20 s after watch boot.
- Mic RMS is raw sample units, and the first reading after boot spikes.
- `firmware/display_probe` alternates SH8601/CO5300 per boot. Keep it for diagnosing the display.

## Sketches
| Folder | Purpose | State |
|---|---|---|
| `firmware/lifeline_watch_ui` | **Main firmware**: emergency UI, sensors, Garmin HR, BLE beacon + JOIN, Wi-Fi/UDP link | Working; flashed |
| `firmware/lifeline_sensor_test` | Raw sensor dashboard + CSV over serial (for data collection) | Working |
| `firmware/display_probe` | SH8601 vs CO5300 test | Diagnostic |
