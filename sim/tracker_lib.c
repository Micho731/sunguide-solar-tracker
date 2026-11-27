/* Shared-library wrapper so the simulation runs the exact firmware logic. */
#include "../firmware/sunguide/tracker.h"

static TrackerState state = {90, 45, 0};   /* keeps the dark counter between calls */

int sim_update(int tl, int tr, int bl, int br, int *pan, int *tilt,
               int deadband_pct, int deadband_counts, int pan_min, int pan_max) {
    TrackerConfig c = TRACKER_DEFAULTS;
    c.deadband_pct = deadband_pct;
    c.deadband_counts = deadband_counts;
    c.pan_min = pan_min;
    c.pan_max = pan_max;
    LdrReading r = {tl, tr, bl, br};
    state.pan = *pan; state.tilt = *tilt;
    int changed = tracker_update(&r, &state, &c);
    *pan = state.pan; *tilt = state.tilt;
    return changed;
}
