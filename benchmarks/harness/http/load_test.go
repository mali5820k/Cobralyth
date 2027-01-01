// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package main

import (
	"reflect"
	"sync"
	"testing"
	"time"
)

func TestPublishedDurations(t *testing.T) {
	for _, d := range []time.Duration{500 * time.Millisecond, 4 * time.Second, 12 * time.Second, 60 * time.Second, 300 * time.Second, 900 * time.Second} {
		r := newReport(d)
		var w recorder
		if len(r.blocks) != 1 || r.last != int(d/time.Second) {
			t.Fatal(d, "unexpected report allocation or deadline")
		}
		// Exercise both recording and rollover, including 900 -> 900 clamping.
		if n := testing.AllocsPerRun(10, func() {
			for sec := 0; sec <= r.last+1; sec++ {
				w.record(r, sec, 125)
			}
			r.merge(&w)
			w.second = 0
		}); n != 0 {
			t.Fatalf("%v: %v allocations during collection", d, n)
		}
	}
}

func TestConcurrentRollover(t *testing.T) {
	const workers = 64
	r := newReport(902 * time.Second)
	var wg sync.WaitGroup
	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			var w recorder
			w.record(r, 0, 0)
			w.record(r, 0, 1)
			w.record(r, 60, 2)
			w.record(r, 900, 3)
			w.record(r, 901, 4)
			w.record(r, 902, 5)
			w.record(r, 904, 5000000000)
			r.merge(&w)
		}()
	}
	wg.Wait()
	rows, count := r.rows()
	if len(rows) != 903 || count != 7*workers {
		t.Fatal(len(rows), count)
	}
	want := map[int]map[int]uint64{
		0: {0: 2 * workers}, 60: {32: workers}, 900: {48: workers}, 901: {64: workers}, 902: {72: workers, 1023: workers},
	}
	for i, row := range rows {
		bins := want[i]
		if bins == nil {
			bins = map[int]uint64{}
		}
		var n uint64
		for _, x := range bins {
			n += x
		}
		if row["second"] != i || row["requests"] != n || !reflect.DeepEqual(row["latency_bins"], bins) {
			t.Fatalf("second %d: %v, expected %v", i, row, bins)
		}
	}
}
