// SunGuide: dual-axis solar tracker (Arduino Uno, 4 LDRs, 2 SG90 servos)
//
// The tracking decision lives in tracker.h (plain C), so it is the same code
// that the host tests and the simulation run.

#include <Servo.h>
#include "tracker.h"

// LDR inputs, named by where each sensor sits on the panel.
// Each LDR goes from 5 V to the pin, with a fixed resistor from the pin to GND.
const int LDR_BOTTOM_LEFT  = A0;
const int LDR_TOP_LEFT     = A1;
const int LDR_BOTTOM_RIGHT = A2;
const int LDR_TOP_RIGHT    = A3;

const int PAN_SERVO_PIN  = 9;   // horizontal axis
const int TILT_SERVO_PIN = 10;  // vertical axis

const unsigned long UPDATE_MS = 20;   // control update every 20 ms (50 Hz, the servo frame rate)
const unsigned long LOG_MS    = 250;  // serial log 4 times a second

Servo panServo;
Servo tiltServo;
TrackerConfig cfg = TRACKER_DEFAULTS;
TrackerState state = {90, 45, 0};   // start: pan centred, tilt 45 degrees

unsigned long lastUpdate = 0;
unsigned long lastLog = 0;

void setup() {
  Serial.begin(115200);
  panServo.attach(PAN_SERVO_PIN);
  tiltServo.attach(TILT_SERVO_PIN);
  panServo.write(state.pan);
  tiltServo.write(state.tilt);
  delay(1000);                        // let both servos reach the start position
}

void loop() {
  unsigned long now = millis();
  if (now - lastUpdate < UPDATE_MS) return;
  lastUpdate = now;

  LdrReading r;
  r.top_left     = analogRead(LDR_TOP_LEFT);
  r.top_right    = analogRead(LDR_TOP_RIGHT);
  r.bottom_left  = analogRead(LDR_BOTTOM_LEFT);
  r.bottom_right = analogRead(LDR_BOTTOM_RIGHT);

  int changed = tracker_update(&r, &state, &cfg);
  if (changed & 1) panServo.write(state.pan);
  if (changed & 2) tiltServo.write(state.tilt);

  if (now - lastLog >= LOG_MS) {
    lastLog = now;
    Serial.print("TL "); Serial.print(r.top_left);
    Serial.print(" TR "); Serial.print(r.top_right);
    Serial.print(" BL "); Serial.print(r.bottom_left);
    Serial.print(" BR "); Serial.print(r.bottom_right);
    Serial.print("  pan "); Serial.print(state.pan);
    Serial.print(" tilt "); Serial.println(state.tilt);
  }
}
