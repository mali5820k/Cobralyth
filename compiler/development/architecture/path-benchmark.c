// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

extern int32_t path_sample(int32_t) __asm__("f.pathSample");

static uint64_t phase_time[3], last;
static unsigned next_phase;

static uint64_t now(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC_RAW, &ts)) abort();
    return (uint64_t)ts.tv_sec * UINT64_C(1000000000) + (uint64_t)ts.tv_nsec;
}

static void pathBenchMark(int32_t phase) {
    uint64_t stamp = now();
    if ((unsigned)phase != next_phase) abort();
    if (phase) phase_time[phase - 1] += stamp - last;
    next_phase = (unsigned)(phase + 1) % 4;
    last = stamp;
}

// Bench-only entry point and timing markers.
uint64_t pathBenchTick(void) {
    pathBenchMark((int32_t)next_phase);
    return last;
}

#ifdef CLYTH_PATH_BENCH_AUDIT
extern void clyth_arch_path_audit_before_release(void);
#endif

static int32_t sample(int seed, int32_t count, int32_t phased) {
    if (phased) pathBenchMark(0);
    int32_t result = path_sample(seed);
    if (phased) pathBenchMark(3);
    if (result != count * (seed + 11)) abort();
    return result;
}

int32_t pathBenchRun(void) {
    const char *batch = getenv("CLYTH_PATH_TRIAL_BATCH");
    const char *phases = getenv("CLYTH_PATH_TRIAL_PHASES");
    if (!batch || !phases) abort();
    int32_t count = atoi(batch);
    int32_t phased = atoi(phases);
    const char *setting = getenv("CLYTH_PATH_TRIAL_ROUNDS");
    int rounds = setting ? atoi(setting) : 50000;
    if (rounds < 1 || rounds > 1000000) abort();
    if (rounds > 1000) {
        for (int i = 0; i < 512; i++) sample(i % 19, count, phased);
        for (unsigned i = 0; i < 3; i++) phase_time[i] = 0;
    }
    uint64_t checksum = 0;
    uint64_t start = now();
    for (int i = 0; i < rounds; i++) {
        checksum += (uint32_t)sample(i % 19, count, phased);
    }
    uint64_t elapsed = now() - start;
#ifdef CLYTH_PATH_BENCH_AUDIT
    // The arena hook checks before block release; the ordinary control
    // checks immediately after its sole sample has finished.
    clyth_arch_path_audit_before_release();
#endif
    printf("%d %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
           rounds, checksum, elapsed, phase_time[0], phase_time[1], phase_time[2]);
    return 0;
}
