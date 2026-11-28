// CAIRN watch — screen strings (WATCH.md Appendix B). English only for now; every on-screen text comes from here.
#pragma once
#define S_HOLD_FOR_HELP "HOLD FOR HELP"
#define S_ARE_YOU_OK "ARE YOU OK?"
#define S_IM_OK "I'M OK"
#define S_NO_MOVEMENT "NO MOVEMENT"
#define S_IMPACT "IMPACT DETECTED"
#define S_SENDING_HELP_IN "Sending help in %d"
#define S_HELP_REQUESTED "HELP REQUESTED"
#define S_STAY "Stay where you are"
#define S_HOLD_CANCEL "hold 3s to cancel"
#define S_BEACON "BEACON ON"
#define S_RESCUER_NEAR "RESCUER NEAR"
#define S_RESCUER_LINKED "RESCUER LINKED"
#define S_CONNECTING "Rescuer nearby. Connecting..."
#define S_CONNECTED "Rescue team connected"
#define S_YES "YES"
#define S_NO "NO"
#define S_HOLD_TO_TALK "HOLD TO TALK"
#define S_FROM_TEAM "FROM RESCUE TEAM"
#define S_OFFICIAL "OFFICIAL UPDATE"
#define S_PROX_IN_RANGE "RESCUE TEAM IN RANGE"
#define S_PROX_NEAR "RESCUE TEAM NEARBY"
#define S_PROX_VERY_CLOSE "RESCUERS VERY CLOSE"
#define S_YOUR_SIGNAL_ON "YOUR SIGNAL IS ON"
#define S_NOT_ALONE "YOU ARE NOT ALONE"
#define S_SENT_AGO "SENT %s AGO"
#define S_SENT_JUST_NOW "SENT JUST NOW"
#define S_HELP "HELP"
#define S_HOLD_3S "HOLD 3 s"
#define S_NEED_HELP_HINT "NEED HELP? HOLD BELOW"
#define S_KEEP "KEEP"
#define S_HOLDING "HOLDING"
#define S_S_LEFT "%d s LEFT"
#define S_KEEP_HOLDING_CANCEL "KEEP HOLDING TO CANCEL"
#define S_TWIST_OK "TWIST WRIST = OK"
#define S_UPDOWN_HELP "HAND UP-DOWN = HELP"
#define S_TAP_OR_TWIST "TAP  or  TWIST WRIST"
#define S_TAP_CLOSE "TAP TO CLOSE"
#define S_ANSWER_SENT "ANSWER SENT"
#define S_THANK_YOU "thank you"
#define S_QUESTION "QUESTION"
#define S_ASK_HINT "tap, or move your wrist"
#define S_TWIST "twist"
#define S_UPDOWN "up-down"
#define S_RECORDING "RECORDING"
#define S_SENT "SENT"
#define S_THEY_LISTEN "They will listen"
#define S_TO_YOUR_MSG "to your message"
#define S_PLAYING "PLAYING"
#define S_HOLD_REPLY "HOLD TO REPLY"
#define S_TAP_X "tap X to close"
#define S_LET_GO "%d s left - let go to send"
#define S_KNOCK_SHOUT "KNOCK OR SHOUT"
#define S_WHEN_HEAR "when you hear them"
#define S_RESCUERS "RESCUERS"
#define S_VERY_CLOSE "VERY CLOSE"
#define S_BATTERY_LOW "BATTERY LOW"
#define S_SIGNAL_STAYS_ON "YOUR SIGNAL STAYS ON"
#define S_SCREEN_DIM "screen will dim"
#define S_SOS_ACTIVE "SOS ACTIVE  %s"
#define S_SOS "SOS"
#define S_BPM "BPM"
#define S_MOVING "MOVING"
#define S_STILL "STILL %s"
#define S_RESCUER_NEARBY "RESCUER NEARBY"
#define S_CONNECTING2 "CONNECTING..."
#define S_KEEP_STILL "keep still, all is ok"
#define S_RESCUE_TEAM "RESCUE TEAM"
#define S_CONNECTED2 "CONNECTED"
#define S_WRIST_HINT "twist wrist = yes, up-down = no"

// Phrase text shown while PLAY,<id> runs (WATCH.md §10 English text; Arabic falls back to en)
static const char *P_STRINGS[][2] = {
  {"HELP_COMING", "Help is coming. You are not alone."}, {"STAY_STILL", "Stay where you are if it is safe."},
  {"MOVE_IF_HEAR", "If you can hear me, move your wrist."}, {"ARE_YOU_OK", "Are you okay?"}, {"ARE_YOU_TRAPPED", "Are you trapped?"},
  {"ARE_YOU_HURT", "Are you hurt?"}, {"CAN_YOU_MOVE", "Can you move?"}, {"ANYONE_WITH_YOU", "Is anyone with you?"},
  {"BREATHING_OK", "Are you breathing normally?"}, {"RESCUERS_CLOSE", "Rescuers are close. Knock or shout when you hear them."},
  {"RESCUERS_MINUTES", "Rescuers are on their way."}, {"COVER_MOUTH", "Cover your mouth and nose from dust."},
  {"GO_UP", "If water is rising and you can move, go upstairs."}, {"SAVE_ENERGY", "Rest and save your energy. We are checking on you."},
  {"WE_HEARD_YOU", "We heard you. Help is on the way."}, {"SPEAK_NOW", "Speak after the tone."}, {"CHECKING_AGAIN", "We will check on you again soon."},
};
static const char *phraseText(const String &id) { for (auto &p : P_STRINGS) if (id == p[0]) return p[1]; return nullptr; }
struct QStr { const char *id; const char *text; };
static const QStr Q_STRINGS[] = {
  {"ARE_YOU_OK", "ARE YOU OK?"}, {"ARE_YOU_TRAPPED", "ARE YOU TRAPPED?"}, {"ARE_YOU_HURT", "ARE YOU HURT?"},
  {"CAN_YOU_MOVE", "CAN YOU MOVE?"}, {"ANYONE_WITH_YOU", "IS ANYONE WITH YOU?"}, {"BREATHING_OK", "BREATHING NORMALLY?"},
  {"MOVE_IF_HEAR", "CAN YOU HEAR ME?"},
};
