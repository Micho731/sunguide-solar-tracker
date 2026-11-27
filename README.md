# SunGuide: Dual-Axis Solar Tracker (Arduino)

A small solar panel that turns to face the brightest light, on two axes. Four light sensors (LDRs) on the panel compare light levels, and an Arduino Uno moves a pan servo and a tilt servo until all four sensors see the same light.

**Built:** May 2024 · Microprocessors Lab course project

<p align="center">
  <img src="media/sunguide_outdoor.jpg" width="75%" alt="SunGuide outdoors: the panel tilted towards the sun, the four-LDR sensor with its cross-shaped shade on top, servos and the 3D-printed base">
</p>

**Demo video:** In a dark room, a torch is moved around the tracker and the panel turns to follow it.



https://github.com/user-attachments/assets/511dcada-90a4-4ab4-8f9a-1858916a0514



| | |
| --- | --- |
| <img src="media/model_3d.png" alt="3D model of the tracker: base enclosure, pan servo, tilt servo on a bracket and the panel"> | <img src="media/wiring_tinkercad.jpg" alt="Wiring in Tinkercad: Arduino Uno, two servos, four LDR voltage dividers on a breadboard"> |
| 3D model of the mount and enclosure (Tinkercad) | Wiring, drawn in Tinkercad |

## How it works

```mermaid
flowchart LR
  L[4 LDRs<br>behind a cross-shaped shade] --> A[Uno: read A0–A3<br>every 20 ms]
  A --> C{top vs bottom<br>left vs right}
  C -- differ by more than 2 % --> M[step the servo 3°<br>towards the brighter side]
  C -- within 2 % --> H[hold]
  A -- dark for 60 s --> P[park facing east<br>for sunrise]
```

- **Sensor.** The four LDRs sit in the four corners of a cross-shaped shade on the panel. When the panel points straight at the light, all four get the same light. When it is off, the shade covers the LDRs on the far side.
- **Decision.** The firmware averages the top pair against the bottom pair (tilt axis) and the left pair against the right pair (pan axis). If one side is brighter by more than 2 %, that servo steps 3° towards it. Within 2 % it holds, so the servos don't buzz around the target.
- **Timing.** One update every 20 ms (the servo's 50 Hz frame rate), set by `millis()`, so the tracking speed (up to 150°/s) doesn't depend on how much is printed on the serial port.
- **Past the zenith.** Tilt runs from 10° to 180°, so the panel can lean back over its base to face the evening sun. Leaning back reverses what a pan rotation does, so past 90° tilt the firmware reverses the pan direction.
- **Night.** After 60 s of darkness the panel parks facing east, low, so it sees the sun as soon as it rises.

<p align="center"><img src="media/schematic.png" width="100%" alt="Schematic: four LDR dividers into A0–A3, servos on D9 and D10 powered from a separate 5 V supply with a 470 µF capacitor"></p>

The tracking decision is written in plain C in [`tracker.h`](firmware/sunguide/tracker.h), with no Arduino calls. The sketch only reads the pins and writes the servos, and the same file is compiled for the Uno, for the unit tests and for the simulation.

## Design notes

**LDR divider resistor: 220 Ω, not 10 kΩ.** An LDR's resistance falls to tens of ohms in direct sun.
- With the usual 10 kΩ resistor, a sunlit and a shaded LDR both read near the top of the ADC: 1021 and 1011 counts, a 0.9 % difference, smaller than any useful dead band.
- With 220 Ω they read 923 and 664 (33 %), and indoors under a torch the difference is still 97 %.
- Each divider then draws up to 20 mA, within the resistor's ¼ W rating.

<p align="center"><img src="media/sensor_resistor.png" width="80%" alt="Difference between a sunlit and a shaded LDR for divider resistors from 100 Ω to 22 kΩ, in full sun, under a torch and in dim light"></p>

**Pan range: the servo's full 0–180°.** Tilting past the zenith adds the half of the sky behind the panel, so 0–180° of pan plus 10–180° of tilt reaches every sun position. With pan limited to 10–120°, the simulated summer morning sun (rising in the east-north-east) is out of reach.

**Servo power.** Two SG90 servos can draw over 1 A together when they start or stall. That is more than the Uno's 5 V pin can give from USB, and a supply dip resets the board. They get their own 5 V, 2 A supply with a 470 µF capacitor across it, and its ground is shared with the Uno.

## Results

**Firmware:** builds for the Uno at 6,042 bytes of flash (18 %) and 319 bytes of RAM (16 %).

**Unit tests:** `make test` runs 8 host-side tests of `tracker.h`:
- holding in balanced light
- the direction of each axis
- the relative dead band
- the servo limits
- the pan reversal past the zenith
- night parking
- converging on a fixed light

**Simulation:** `python sim/simulate.py` runs the firmware logic (compiled with gcc, called through ctypes) against a model of the sun, the shade and the LDRs over a clear day in Beirut. The model assumes typical datasheet values (GL5528-class LDRs mismatched by up to 15 %, clear-sky sunlight), so these numbers are simulated, not measured:

| Clear day, Beirut | Median pointing error | Within 5° | Energy vs a fixed panel (south, 34° tilt) |
| --- | --- | --- | --- |
| 21 June | 5.9° | 27 % of daylight | **+61 %** |
| 21 December | 3.4° | 87 % of daylight | **+29 %** |
| 21 June, 10 kΩ dividers | 71° | 0 % | −34 % (the tracker loses the sun) |
| 21 June, pan limited to 10–120° | 21° | 13 % | +43 % |

<p align="center"><img src="media/tracking_day.png" width="85%" alt="Angle between the panel and the sun over 21 June for the firmware defaults, for 10 kΩ dividers and for a limited pan range"></p>

The gain is larger in summer because the sun crosses more of the sky (rising in the north-east, setting in the north-west), where a fixed south-facing panel catches it at a steep angle. The error grows near sunset, when the light is weak and the sensor mismatch matters more.

## Repository layout

```
firmware/sunguide/
  sunguide.ino        Arduino sketch: read the LDRs, update every 20 ms, drive the servos, log
  tracker.h           tracking logic in plain C (shared by the sketch, tests and simulation)
tests/test_tracker.c  host-side unit tests (make test)
sim/
  simulate.py         sun, shade and LDR model driving the compiled firmware logic
  tracker_lib.c       shared-library wrapper around tracker.h
  results.json        simulated results
schematics/draw.py    draws media/schematic.png (schemdraw)
media/                photo, 3D model, demo video, wiring, schematic, plots
```

## Run it

- **Firmware:** open `firmware/sunguide/sunguide.ino` in the Arduino IDE (Servo library included), board *Arduino Uno*, upload. The serial monitor at 115200 baud shows the four readings and both angles 4 times a second.
- **Calibration on a new build:** set `tilt_zenith` in `tracker.h` to the tilt angle at which the panel faces straight up, and check that the pan and tilt limits clear the cables.
- **Tests and simulation** (gcc and Python 3.10+):
  ```
  make test
  pip install -r requirements.txt
  python sim/simulate.py
  ```

GitHub Actions runs the unit tests and the simulation, and compiles the sketch for the Uno on every push.

## Limitations and next steps

- The tracking numbers come from a model, not from measurements on the build; the demo shows it following a torch indoors.
- The LDRs are not matched, so the panel settles slightly off the light. Next: a one-time calibration that stores each sensor's gain in EEPROM.
- Next: log the panel's output voltage alongside the angles to measure the real energy gain against a fixed panel.

## Author

**Michel Salame** — [LinkedIn](https://www.linkedin.com/in/michel-salame)
