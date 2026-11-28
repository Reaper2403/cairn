// CAIRN watch — constants (WATCH.md Appendix A). One block, nothing else.
#pragma once
#define DEMO_MODE 1
#define FW_VERSION "cairn-watch-0.2.0"

// pins (HARDWARE.md)
#define IIC_SDA 15
#define IIC_SCL 14
#define LCD_W 368
#define LCD_H 448
#define MCLKPIN 16
#define BCLKPIN 9
#define WSPIN 45
#define DOPIN 10
#define DIPIN 8
#define PA 46
#define BOOT_BTN 0

#define IMU_ODR_ACTIVE 0x07   // 62.5 Hz
#define IMU_ODR_DORMANT 0x09  // 15.6 Hz
#define IMU_PERIOD_ACTIVE_MS 16
#define IMU_PERIOD_DORMANT_MS 64
#define MOVE_ACC_G 0.08f
#define MOVE_GYRO_DPS 15.0f
#define IMPACT_G 2.8f
#define FALL_STILL_S 10
#if DEMO_MODE
#define STILL_CHECK_S 30
#define STILL_LONG_S 30
#else
#define STILL_CHECK_S 120
#define STILL_LONG_S 120
#endif
#define CHECK_TIMEOUT_S 20
#define HOLD_SOS_MS 3000
#define HOLD_CANCEL_MS 3000
#define BOOT_SOS_MS 2000

// wrist gestures (§6.4). Axis indices 0=x 1=y 2=z. W7 calibration 2026-11-28 (handkerchief mount, screen up,
// still accel 0.03/0.16/-0.91 g): twist energy x7.2k y41.8k z17.3k, up-down x5.4k y9.7k z0.3k. y carries both, so
// it is ignored; YES/NO = z vs x (user-approved rule change, WATCH.md §16).
#define WRIST_ROLL_AXIS 2
#define WRIST_PITCH_AXIS 0
#define SHAKE_MIN_REVERSALS 12   // on one axis within SHAKE_SOS_S (user-approved: 6 summed over axes fired on normal gestures)
#define WRIST_PEAK_DPS 60.0f
#define WRIST_QUIET_MS 400
#define WRIST_WINDOW_MS 2500
#define WRIST_MIN_REVERSALS 2
#define WRIST_AXIS_RATIO 2.0f
#define WRIST_REFRACTORY_MS 1500
#define SHAKE_SOS_S 3
#define GESTURE_IMPACT_SUPPRESS_MS 500

// audio sensing
#define VAD_FLOOR_ALPHA 0.01f
#define VAD_RATIO 3.0f
#define VAD_MIN_MS 300
#define LOUD_RMS 4000
#define HR_STALE_MS 5000
#define HR_TREND_BPM 5

// radio / link
#define ADV_INTERVAL_RESCUE_MS 1000
#define ADV_INTERVAL_DORMANT_MS 2000
#define DORMANT_SCAN_WINDOW_MS 100
#define DORMANT_SCAN_PERIOD_MS 5000
#define LINK_TIMEOUT_MS 15000
#define SNAP_PERIOD_MS 2000
#define UDP_PORT 4210
#define CONNECTING_TIMEOUT_MS 15000
#define CONNECTED_SHOW_MS 4000

// clips, history
#define CLIP_MAX_S 8
#define HISTORY_S 1800
#define SPEAKER_VOLUME 75

// scripted autonomy (§11)
#define AUTO_PHRASE_SOS_S 180
#define AUTO_MOVECHECK_S 300
#define MOVECHECK_WINDOW_S 20
#define RESCUER_QUIET_S 60

// UI timings (§5 / WATCH_UI.md)
#define ASK_REPEAT_S 20
#define ASK_TIMEOUT_S 60
#define ANSWER_SENT_MS 2000
#define ANSWER_MIN_PRESS_MS 150
#define MSG_AUTOCLOSE_S 120
#define TALK_IDLE_S 30
#define TALK_MIN_MS 500
#define VERYCLOSE_SHOW_MS 6000
#define BATTLOW_SHOW_MS 8000
#define SOS_DIM_S 30

// activation (App. F)
#define ACT_FRESH_S 600
#define ACT_NONCE_CACHE 16

// proximity (§6.5)
#define PROX_MEDIAN_N 7
#define PROX_TREND_DB 3
#define PROX_HOLD_S 5
#define PROX_VERY_CLOSE_DBM -60
#define PROX_NEAR_DBM -75
#define PROX_UNKNOWN_S 10
#define PROX_OVERRIDE_MS 15000
#define TX_POWER_1M_DEFAULT -59

// GATT
#define LINK_SVC "4c494645-0000-4000-8000-00000000aa00"
#define LINK_CMD "4c494645-0000-4000-8000-00000000aa01"
#define LINK_EVT "4c494645-0000-4000-8000-00000000aa02"
#define LINK_INFO "4c494645-0000-4000-8000-00000000aa03"
