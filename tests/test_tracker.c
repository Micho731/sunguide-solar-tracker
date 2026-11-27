/* Host-side tests for firmware/sunguide/tracker.h:  make test */
#include <stdio.h>
#include <stdlib.h>
#include "../firmware/sunguide/tracker.h"

static int failures = 0;
#define CHECK(cond) do { if (!(cond)) { printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond); failures++; } } while (0)

static LdrReading R(int tl, int tr, int bl, int br) { LdrReading r = {tl, tr, bl, br}; return r; }

static void test_balanced_light_holds(void) {
    TrackerConfig c = TRACKER_DEFAULTS; TrackerState a = {90, 45, 0};
    LdrReading r = R(600, 600, 600, 600);
    CHECK(tracker_update(&r, &a, &c) == 0);
    CHECK(a.pan == 90 && a.tilt == 45);
}

static void test_moves_towards_brighter_side(void) {
    TrackerConfig c = TRACKER_DEFAULTS; TrackerState a = {90, 45, 0};
    LdrReading bottom = R(400, 400, 700, 700);       /* light below: tilt up */
    tracker_update(&bottom, &a, &c);
    CHECK(a.tilt == 48 && a.pan == 90);
    LdrReading left = R(700, 400, 700, 400);         /* light on the left: pan down */
    tracker_update(&left, &a, &c);
    CHECK(a.pan == 87 && a.tilt == 48);
    LdrReading corner = R(300, 800, 300, 800);       /* right only */
    tracker_update(&corner, &a, &c);
    CHECK(a.pan == 90);
}

static void test_dead_band_is_relative(void) {
    TrackerConfig c = TRACKER_DEFAULTS; TrackerState a = {90, 60, 0};
    /* 1.5 % difference: inside the 2 % dead band, in bright and in dim light */
    LdrReading bright = R(1000, 1000, 1015, 1015);
    LdrReading dim    = R(200, 200, 203, 203);
    CHECK(tracker_update(&bright, &a, &c) == 0);
    CHECK(tracker_update(&dim, &a, &c) == 0);
    /* 10 % difference: moves in both, although dim is only 20 counts */
    LdrReading dim10 = R(200, 200, 220, 220);
    CHECK(tracker_update(&dim10, &a, &c) == 2);
}

static void test_fixed_count_dead_band(void) {
    TrackerConfig c = TRACKER_DEFAULTS; TrackerState a = {90, 90, 0};
    c.deadband_pct = 0; c.deadband_counts = 90;        /* "difference must exceed 90 counts" */
    LdrReading dim = R(100, 100, 180, 180);            /* 80 counts: ignored */
    CHECK(tracker_update(&dim, &a, &c) == 0);
    LdrReading bright = R(500, 500, 600, 600);         /* 100 counts: moves */
    CHECK(tracker_update(&bright, &a, &c) == 2);
}

static void test_limits(void) {
    TrackerConfig c = TRACKER_DEFAULTS; TrackerState a = {11, 60, 0};
    LdrReading r = R(900, 100, 900, 100);   /* light far left */
    for (int i = 0; i < 10; i++) tracker_update(&r, &a, &c);
    CHECK(a.pan == c.pan_min);
    LdrReading b = R(100, 100, 900, 900);   /* light far below */
    for (int i = 0; i < 50; i++) tracker_update(&b, &a, &c);
    CHECK(a.tilt == c.tilt_max);
    /* at a limit nothing changes, so the servo is not rewritten */
    CHECK(tracker_update(&b, &a, &c) == 0);
}

static void test_pan_reverses_past_zenith(void) {
    TrackerConfig c = TRACKER_DEFAULTS; TrackerState a = {90, 135, 0};   /* leaning back */
    LdrReading r = R(400, 700, 400, 700);                             /* brighter on the right */
    tracker_update(&r, &a, &c);
    CHECK(a.pan == 87);
    a.tilt = 60;
    tracker_update(&r, &a, &c);
    CHECK(a.pan == 90);
}

static void test_dark_holds_then_parks(void) {
    TrackerConfig c = TRACKER_DEFAULTS; TrackerState a = {90, 45, 0};
    LdrReading r = R(10, 10, 30, 30);       /* night: big ratio, tiny light */
    CHECK(tracker_update(&r, &a, &c) == 0); /* a passing shadow: hold */
    for (long i = 0; i < c.dark_home_updates; i++) tracker_update(&r, &a, &c);
    CHECK(a.pan == c.home_pan && a.tilt == c.home_tilt);   /* night: parked facing east */
    LdrReading day = R(600, 600, 600, 600);
    tracker_update(&day, &a, &c);
    CHECK(a.dark_updates == 0);
}

static void test_converges_on_a_fixed_light(void) {
    /* simple sensor: each half's reading falls off with the angle error */
    TrackerConfig c = TRACKER_DEFAULTS; TrackerState a = {30, 150, 0};
    int target_pan = 100, target_tilt = 60;
    for (int i = 0; i < 200; i++) {
        int ep = target_pan - a.pan, et = target_tilt - a.tilt;
        int right = 600 + 8 * ep, left = 600 - 8 * ep, bottom = 600 + 8 * et, top = 600 - 8 * et;
        LdrReading r = R((top + left) / 2, (top + right) / 2, (bottom + left) / 2, (bottom + right) / 2);
        tracker_update(&r, &a, &c);
    }
    CHECK(abs(a.pan - target_pan) <= 6);
    CHECK(abs(a.tilt - target_tilt) <= 6);
}

int main(void) {
    test_balanced_light_holds();
    test_moves_towards_brighter_side();
    test_dead_band_is_relative();
    test_fixed_count_dead_band();
    test_limits();
    test_pan_reverses_past_zenith();
    test_dark_holds_then_parks();
    test_converges_on_a_fixed_light();
    if (failures) { printf("%d check(s) failed\n", failures); return 1; }
    printf("all tracker tests passed\n");
    return 0;
}
