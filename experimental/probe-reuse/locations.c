// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include <inttypes.h>
#include <stdio.h>

static uintptr_t last_record, last_text;
static unsigned visits, record_pages, text_pages, record_lines;

void observe_location(uintptr_t record, uintptr_t text) {
    if (visits == 262144) return;
    if (visits > 0) {
        record_pages += record / 4096 != last_record / 4096;
        text_pages += text / 4096 != last_text / 4096;
        record_lines += record / 64 != last_record / 64;
    }
    ++visits;
    last_record = record;
    last_text = text;
}
__attribute__((destructor)) static void report(void) {
    fprintf(stderr, "%u %u %u %u\n", visits, record_pages, text_pages, record_lines);
}
