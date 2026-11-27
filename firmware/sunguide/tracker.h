/*
 * SunGuide tracking logic: plain C, no Arduino calls, so the same code runs
 * on the Uno and in the host-side tests and simulation.
 *
 * Four LDRs sit in the four corners of a cross-shaped shade on the panel.
 * When the panel points straight at the light, all four read the same.
 * When it is off, the shade covers the LDRs on the far side, and the
 * difference between the two halves says which way to turn.
 */
#ifndef SUNGUIDE_TRACKER_H
#define SUNGUIDE_TRACKER_H

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int top_left, top_right, bottom_left, bottom_right; /* raw ADC, 0..1023 */
} LdrReading;

typedef struct {
    int pan;           /* horizontal servo angle, degrees */
    int tilt;          /* vertical servo angle, degrees */
    long dark_updates; /* consecutive updates in the dark */
} TrackerState;

typedef struct {
    int pan_min, pan_max;   /* servo limits, degrees */
    int tilt_min, tilt_max;
    int step_deg;           /* degrees moved per update when off target */
    int deadband_pct;       /* ignore differences below this % of the two halves' average */
    int deadband_counts;    /* ...and below this many ADC counts (0 = off) */
    int min_light;          /* below this average reading (dark): hold position */
    int tilt_zenith;        /* tilt angle at which the panel faces straight up */
    long dark_home_updates; /* after this many dark updates, park at the home position */
    int home_pan, home_tilt;/* home: facing east, low, ready for sunrise */
} TrackerConfig;

/* Defaults used by the firmware. */
static const TrackerConfig TRACKER_DEFAULTS = {
    0, 180,    /* pan limits */
    10, 180,   /* tilt limits */
    3,         /* step */
    2,         /* dead band: 2 % */
    0,         /* no fixed-count dead band */
    40,        /* darkness threshold (ADC counts) */
    90,        /* tilt angle that points the panel straight up */
    3000,      /* 60 s of darkness at 50 updates/s */
    0, 20      /* home: pan 0 (east when pan 90 faces south), tilt 20 */
};

static inline int tracker_clamp(int v, int lo, int hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

/*
 * One axis: a and b are the averages of the two halves, a on the side the
 * axis moves towards when its angle increases. Returns -step, 0 or +step.
 */
static inline int tracker_axis_step(int a, int b, const TrackerConfig *c) {
    long diff = (long)a - (long)b;
    long adiff = diff < 0 ? -diff : diff;
    long avg2 = (long)a + (long)b;              /* = 2 x average */
    if (adiff * 200L <= (long)c->deadband_pct * avg2) return 0;   /* |diff| <= pct % of average */
    if (adiff <= c->deadband_counts) return 0;
    return diff > 0 ? c->step_deg : -c->step_deg;
}

/*
 * One control update. Returns a bit mask: 1 = pan changed, 2 = tilt changed.
 * Increasing tilt moves the panel towards its bottom LDRs; increasing pan
 * moves it towards its right LDRs (as mounted on the build). Once the tilt
 * passes the zenith the panel leans back over its own base, and the same pan
 * rotation then swings it the other way, so the pan direction is reversed.
 */
static inline int tracker_update(const LdrReading *r, TrackerState *ang, const TrackerConfig *c) {
    int top    = (r->top_left + r->top_right) / 2;
    int bottom = (r->bottom_left + r->bottom_right) / 2;
    int left   = (r->top_left + r->bottom_left) / 2;
    int right  = (r->top_right + r->bottom_right) / 2;
    int changed = 0;

    if ((top + bottom) / 2 < c->min_light) {           /* too dark to track */
        if (ang->dark_updates < c->dark_home_updates) {
            ang->dark_updates++;
            return 0;
        }
        int hp = tracker_clamp(c->home_pan, c->pan_min, c->pan_max);
        int ht = tracker_clamp(c->home_tilt, c->tilt_min, c->tilt_max);
        if (ang->pan != hp)  { ang->pan = hp;  changed |= 1; }
        if (ang->tilt != ht) { ang->tilt = ht; changed |= 2; }
        return changed;                                 /* park for the night */
    }
    ang->dark_updates = 0;

    int dt = tracker_axis_step(bottom, top, c);
    int dp = tracker_axis_step(right, left, c);
    if (ang->tilt > c->tilt_zenith) dp = -dp;

    int tilt = tracker_clamp(ang->tilt + dt, c->tilt_min, c->tilt_max);
    int pan  = tracker_clamp(ang->pan + dp, c->pan_min, c->pan_max);
    if (pan != ang->pan)   { ang->pan = pan;   changed |= 1; }
    if (tilt != ang->tilt) { ang->tilt = tilt; changed |= 2; }
    return changed;
}

#ifdef __cplusplus
}
#endif
#endif /* SUNGUIDE_TRACKER_H */
