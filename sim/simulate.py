"""SunGuide simulation: the firmware's tracking logic (tracker.h, compiled with
gcc and called through ctypes) driving a model of the panel, the LDR sensor
and the sun over a clear day in Beirut.

    python sim/simulate.py      -> sim/results.json and media/*.png

Model (typical datasheet values, not measurements):
- Sun position from the standard declination / hour-angle formulas, solar time.
- Clear-sky light: direct beam DNI = 1000 * 0.7 ** (AM ** 0.678) W/m2 (Meinel),
  diffuse = 10 % of the beam on a horizontal surface; 110 lux per W/m2.
- LDR (GL5528 class): R = 15 kOhm * (lux / 10) ** -0.7, from 5 V to the pin,
  fixed resistor from the pin to ground, 10-bit ADC, +/-2 counts of noise,
  and the four sensors mismatched by up to 15 % (LDRs are not matched parts).
- Shade: a cross of walls twice as tall as the LDRs' distance from them, so a
  sensor on the far side of a wall loses direct light as the sun moves off-axis.
- Mount: pan 90 deg faces south; tilt is the angle of the panel's normal
  above the horizon towards the pan direction (over 90 deg it leans back).
"""
from __future__ import annotations

import ctypes
import json
import math
import pathlib
import subprocess

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIB = ROOT / "sim" / "build" / "libtracker.so"

LAT = 33.9          # Beirut
ADC_NOISE = 2
LUX_PER_WM2 = 110.0
SHADE_RATIO = 2.0   # wall height / LDR distance from the wall


def load_firmware():
    LIB.parent.mkdir(exist_ok=True)
    src = ROOT / "sim" / "tracker_lib.c"
    if not LIB.exists() or LIB.stat().st_mtime < max(src.stat().st_mtime,
                                                      (ROOT / "firmware/sunguide/tracker.h").stat().st_mtime):
        subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", str(LIB), str(src)], check=True)
    lib = ctypes.CDLL(str(LIB))
    lib.sim_update.restype = ctypes.c_int
    return lib


# ----------------------------------------------------------------- sky -----
def sun_vector(day_of_year: int, solar_hour: float):
    """Unit vector (east, north, up) to the sun, and its elevation in degrees."""
    decl = math.radians(23.44) * math.sin(2 * math.pi * (284 + day_of_year) / 365)
    h = math.radians(15 * (solar_hour - 12))
    lat = math.radians(LAT)
    sin_el = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(h)
    el = math.asin(max(-1.0, min(1.0, sin_el)))
    # azimuth from north, clockwise
    cos_az = (math.sin(decl) - math.sin(el) * math.sin(lat)) / (math.cos(el) * math.cos(lat) + 1e-12)
    az = math.acos(max(-1.0, min(1.0, cos_az)))
    if h > 0:
        az = 2 * math.pi - az
    return np.array([math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el)]), math.degrees(el)


def irradiance(el_deg: float):
    """Direct normal and diffuse horizontal irradiance (W/m2) under a clear sky."""
    if el_deg <= 0:
        return 0.0, 0.0
    am = 1 / math.sin(math.radians(el_deg))
    dni = 1000 * 0.7 ** (am ** 0.678)
    return dni, 0.10 * dni * math.sin(math.radians(el_deg))


# --------------------------------------------------------------- panel -----
def panel_frame(pan: float, tilt: float):
    """Normal, 'right' (+pan) and 'bottom' (+tilt) unit vectors of the panel."""
    az = math.radians(pan + 90)                  # pan 90 -> azimuth 180 (south)
    t = math.radians(tilt)
    u = np.array([math.sin(az), math.cos(az), 0.0])
    up = np.array([0.0, 0.0, 1.0])
    n = math.cos(t) * u + math.sin(t) * up
    right = np.array([math.cos(az), -math.sin(az), 0.0])
    bottom = -math.sin(t) * u + math.cos(t) * up
    return n, right, bottom


def ldr_lux(sun, dni, dhi, pan, tilt):
    """Light on the four LDRs (TL, TR, BL, BR) in lux."""
    n, right, bottom = panel_frame(pan, tilt)
    sn = float(sun @ n)
    diffuse = dhi * LUX_PER_WM2
    if sn <= 0.02:
        return [diffuse] * 4
    sx, sy = float(sun @ right) / sn, float(sun @ bottom) / sn     # tangents off-axis
    shade_x = min(1.0, SHADE_RATIO * abs(sx))
    shade_y = min(1.0, SHADE_RATIO * abs(sy))
    lit_left, lit_right = (1 - shade_x, 1.0) if sx > 0 else (1.0, 1 - shade_x)
    lit_top, lit_bottom = (1 - shade_y, 1.0) if sy > 0 else (1.0, 1 - shade_y)
    beam = dni * sn * LUX_PER_WM2
    return [beam * lit_top * lit_left + diffuse, beam * lit_top * lit_right + diffuse,
            beam * lit_bottom * lit_left + diffuse, beam * lit_bottom * lit_right + diffuse]


LDR_SPREAD = (1.15, 0.90, 0.95, 1.10)   # per-sensor resistance factor (TL, TR, BL, BR): unmatched LDRs


def adc(lux: float, r_fixed: float, rng, spread: float = 1.0) -> int:
    r_ldr = spread * 15e3 * (max(lux, 0.01) / 10) ** -0.7
    v = 1023 * r_fixed / (r_fixed + r_ldr)
    return int(min(1023, max(0, round(v + rng.integers(-ADC_NOISE, ADC_NOISE + 1)))))


def angle_between(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, float(a @ b)))))


# ----------------------------------------------------------------- runs -----
def run_day(lib, day: int, r_fixed: float = 220, deadband_pct=2, deadband_counts=0, pan_lim=(0, 180),
            spread=LDR_SPREAD, seed=1, dt_s=10):
    """Track one day; returns time series and daily energy for tracker vs fixed panel."""
    rng = np.random.default_rng(seed)
    pan, tilt = ctypes.c_int(90), ctypes.c_int(45)          # firmware start position
    for _ in range(3001):                                   # the night before: dark readings, firmware parks
        lib.sim_update(0, 0, 0, 0, ctypes.byref(pan), ctypes.byref(tilt),
                       deadband_pct, deadband_counts, pan_lim[0], pan_lim[1])
    n_fixed = panel_frame(90, 90 - LAT)[0]                  # fixed: south, tilted at the latitude
    t, err, e_track, e_fixed, e_flat = [], [], 0.0, 0.0, 0.0
    moves = 0
    hour = 4.0
    while hour <= 20.0:
        sun, el = sun_vector(day, hour)
        dni, dhi = irradiance(el)
        if el > 0:
            # the firmware updates every 20 ms; run updates until it stops moving (or 10 s pass)
            for _ in range(int(dt_s / 0.02)):
                tl, tr, bl, br = (adc(x, r_fixed, rng, k) for x, k in
                                  zip(ldr_lux(sun, dni, dhi, pan.value, tilt.value), spread))
                ch = lib.sim_update(tl, tr, bl, br, ctypes.byref(pan), ctypes.byref(tilt),
                                    deadband_pct, deadband_counts, pan_lim[0], pan_lim[1])
                if ch == 0:
                    break
                moves += (ch & 1) + (ch >> 1 & 1)
            n = panel_frame(pan.value, tilt.value)[0]
            g_track = dni * max(0.0, float(sun @ n)) + dhi * (1 + n[2]) / 2
            g_fixed = dni * max(0.0, float(sun @ n_fixed)) + dhi * (1 + n_fixed[2]) / 2
            g_flat = dni * max(0.0, sun[2]) + dhi
            e_track += g_track * dt_s / 3600
            e_fixed += g_fixed * dt_s / 3600
            e_flat += g_flat * dt_s / 3600
            t.append(hour)
            err.append(angle_between(n, sun))
        hour += dt_s / 3600
    err = np.array(err)
    return {"t": t, "err": err.tolist(), "pan_final": pan.value, "tilt_final": tilt.value,
            "energy_Wh_m2": {"tracker": round(e_track), "fixed_south_34deg": round(e_fixed),
                             "flat": round(e_flat)},
            "servo_moves": moves,
            "median_error_deg": round(float(np.median(err)), 1),
            "share_within_5deg": round(float(np.mean(err <= 5)), 3)}


def sensor_sweep():
    """ADC difference between a sunlit and a shaded LDR for several fixed resistors."""
    cases = {"full sun (100 klx lit, 10 klx shaded)": (100e3, 10e3),
             "bright indoor torch (5 klx lit, 500 lx shaded)": (5e3, 500.0),
             "dim (500 lx lit, 50 lx shaded)": (500.0, 50.0)}
    resistors = [100, 220, 330, 470, 680, 1e3, 2.2e3, 4.7e3, 10e3, 22e3]
    rng = np.random.default_rng(0)
    out = {}
    for name, (lit, shaded) in cases.items():
        rows = []
        for r in resistors:
            a = 1023 * r / (r + 15e3 * (lit / 10) ** -0.7)
            b = 1023 * r / (r + 15e3 * (shaded / 10) ** -0.7)
            rows.append({"r_ohm": r, "lit": round(a), "shaded": round(b), "diff_counts": round(a - b),
                         "diff_pct_of_avg": round(200 * (a - b) / (a + b), 1)})
        out[name] = rows
    return out


def main():
    lib = load_firmware()
    sweep = sensor_sweep()
    summer, winter = 172, 355
    runs = {
        "summer": run_day(lib, summer),
        "winter": run_day(lib, winter),
        "summer_10k_divider": run_day(lib, summer, r_fixed=10e3),
        "summer_pan_10_120": run_day(lib, summer, pan_lim=(10, 120)),
    }
    res = {"model": "clear sky, Beirut (33.9 N), solar time; see the docstring of sim/simulate.py",
           "sensor_sweep": sweep,
           "days": {k: {kk: vv for kk, vv in v.items() if kk not in ("t", "err")} for k, v in runs.items()}}
    for k, v in res["days"].items():
        e = v["energy_Wh_m2"]
        v["gain_vs_fixed_pct"] = round(100 * (e["tracker"] / e["fixed_south_34deg"] - 1), 1)
    (ROOT / "sim" / "results.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res["days"], indent=2))
    plot(runs, sweep)


def plot(runs, sweep):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted = "#1f2328", "#59636e"
    c1, c2, c3 = "#2a6fdb", "#e0782f", "#2f9e6b"
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": muted, "axes.labelcolor": ink,
                         "xtick.color": muted, "ytick.color": muted,
                         "figure.facecolor": "white", "savefig.facecolor": "white"})

    # 1. sensor resistor
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    for (name, rows), col in zip(sweep.items(), (c2, c1, c3)):
        ax.plot([r["r_ohm"] for r in rows], [r["diff_pct_of_avg"] for r in rows], "o-", color=col, label=name)
    ax.axhline(2, color=muted, lw=1, ls="--")
    ax.text(105, 2.6, "firmware dead band (2 %)", color=muted, fontsize=9)
    ax.axvline(220, color=c1, lw=1, alpha=0.4)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("fixed resistor in the LDR divider (Ω)")
    ax.set_ylabel("sunlit vs shaded LDR (% of average)")
    ax.set_title("Divider resistor: 10 kΩ saturates in full sun, 220 Ω does not", loc="left", color=ink)
    ax.legend(frameon=False, fontsize=9, loc="lower left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(ROOT / "media" / "sensor_resistor.png", dpi=150)
    plt.close(fig)

    # 2. pointing error over a summer day
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    for k, col, lab in (("summer_10k_divider", c2, "10 kΩ divider"),
                        ("summer_pan_10_120", c3, "220 Ω, pan limited to 10–120°"),
                        ("summer", c1, "220 Ω, pan 0–180° (firmware defaults)")):
        ax.plot(runs[k]["t"], runs[k]["err"], color=col, lw=1.6, label=lab)
    ax.set_xlabel("solar time (hours), 21 June, Beirut")
    ax.set_ylabel("angle between panel and sun (°)")
    ax.set_title("Pointing error over a clear summer day (simulated)", loc="left", color=ink)
    ax.legend(frameon=False, fontsize=9)
    ax.set_ylim(0, 180)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(ROOT / "media" / "tracking_day.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
