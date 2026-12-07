// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Closed-loop, validated HTTP/1.1 and prior-knowledge HTTP/2 client.
// One Transport per configured connection prevents accidental pooling across connections.
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math/bits"
	"net"
	"net/http"
	"os"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

type endpoint struct {
	client  *http.Client
	address string
	dials   atomic.Int64
}

func newEndpoint(port string, h2 bool) *endpoint {
	ep := &endpoint{address: "http://127.0.0.1:" + port + "/"}
	p := new(http.Protocols)
	p.SetHTTP1(!h2)
	p.SetUnencryptedHTTP2(h2)
	t := &http.Transport{Protocols: p, DisableCompression: true, MaxConnsPerHost: 1, MaxIdleConnsPerHost: 1,
		DialContext: func(ctx context.Context, network, address string) (net.Conn, error) {
			c, err := (&net.Dialer{Timeout: 3 * time.Second}).DialContext(ctx, network, address)
			if err == nil {
				ep.dials.Add(1)
			}
			return c, err
		}}
	ep.client = &http.Client{Transport: t, Timeout: 5 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	return ep
}
func (ep *endpoint) get(major int) error {
	req, err := http.NewRequest("GET", ep.address, nil)
	if err != nil {
		return err
	}
	req.Host = "localhost"
	req.Header.Set("User-Agent", "clyth-benchmark/1")
	r, err := ep.client.Do(req)
	if err != nil {
		return err
	}
	b, err := io.ReadAll(io.LimitReader(r.Body, 14))
	closeErr := r.Body.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	if r.StatusCode != 200 || r.ProtoMajor != major || (major == 1 && r.ProtoMinor != 1) || r.Close || string(b) != "Hello, World!" {
		return fmt.Errorf("invalid response %s %s close=%v body=%q", r.Proto, r.Status, r.Close, b)
	}
	return nil
}

type frame struct {
	H     [1024]uint32
	Count int
}
type samples struct {
	series   []frame
	lat      []int64
	windows  [4]int
	failures int
	first    string
}

func phase(eps []*endpoint, streams, major int, duration time.Duration, timeline bool) map[string]any {
	var ready, finish sync.WaitGroup
	ready.Add(len(eps) * streams)
	finish.Add(len(eps) * streams)
	start := make(chan struct{})
	var t0, timeLimit time.Time
	sets := make([]samples, len(eps)*streams)
	for i := range sets {
		go func(i int) {
			defer finish.Done()
			ep := eps[i/streams]
			s := &sets[i]
			if timeline {
				s.series = make([]frame, int(duration.Seconds())+1)
			}
			ready.Done()
			<-start
			for {
				t := time.Now()
				if !t.Before(timeLimit) {
					break
				}
				err := ep.get(major)
				end := time.Now()
				if err != nil {
					s.failures++
					s.first = err.Error()
					break
				}
				ns := end.Sub(t).Nanoseconds()
				if timeline {
					sec := int(end.Sub(t0) / time.Second)
					if sec >= len(s.series) {
						sec = len(s.series) - 1
					}
					e := bits.Len64(uint64(ns)) - 1
					b := e*32 + int(((uint64(ns)-(uint64(1)<<e))*32)>>e)
					if b >= 1024 {
						b = 1023
					}
					s.series[sec].H[b]++
					s.series[sec].Count++
				} else {
					s.lat = append(s.lat, ns)
				}
				w := int(end.Sub(t0) * 4 / duration)
				if w >= 0 && w < 4 {
					s.windows[w]++
				}
			}
		}(i)
	}
	ready.Wait()
	t0 = time.Now()
	timeLimit = t0.Add(duration)
	close(start)
	finish.Wait()
	elapsed := time.Since(t0)
	var lat []int64
	var win [4]int
	failures := 0
	first := ""
	for _, s := range sets {
		lat = append(lat, s.lat...)
		failures += s.failures
		if s.first != "" {
			first = s.first
		}
		for i, n := range s.windows {
			win[i] += n
		}
	}
	sort.Slice(lat, func(i, j int) bool { return lat[i] < lat[j] })
	pct := func(x int) float64 {
		if len(lat) == 0 {
			return 0
		}
		return float64(lat[(len(lat)*x+999)/1000-1]) / 1000
	}
	var dials int64
	for _, ep := range eps {
		dials += ep.dials.Load()
	}
	out := map[string]any{"requests": len(lat), "duration_ns": elapsed.Nanoseconds(), "target_ns": duration.Nanoseconds(), "window_counts": win,
		"failures": failures, "first_error": first, "total_dials": dials, "p50_us": pct(500), "p95_us": pct(950), "p99_us": pct(990), "p999_us": pct(999)}
	if len(lat) >= 100000 {
		out["p9999_us"] = float64(lat[(len(lat)*9999+9999)/10000-1]) / 1000
	}
	if timeline {
		rows := make([]map[string]any, len(sets[0].series))
		count := 0
		for sec := range rows {
			h := map[int]uint64{}
			n := 0
			for i := range sets {
				f := &sets[i].series[sec]
				n += f.Count
				for b, x := range f.H {
					if x > 0 {
						h[b] += uint64(x)
					}
				}
			}
			rows[sec] = map[string]any{"second": sec, "requests": n, "latency_bins": h}
			count += n
		}
		out["requests"] = count
		out["seconds"] = rows
		for _, k := range []string{"p50_us", "p95_us", "p99_us", "p999_us", "p9999_us"} {
			delete(out, k)
		}
	}
	return out
}
func main() {
	timeline := flag.Bool("timeline", false, "retain per-second latency histograms")
	ports := flag.String("ports", "", "comma-separated")
	h2 := flag.Bool("h2", false, "prior knowledge")
	conns := flag.Int("connections", 1, "connections")
	streams := flag.Int("streams", 1, "per connection")
	warm := flag.Duration("warm", time.Second, "warmup")
	run := flag.Duration("time", time.Second, "measurement")
	flag.Parse()
	if *conns < 1 || *streams < 1 || (!*h2 && *streams != 1) || *warm <= 0 || *run <= 0 {
		os.Exit(2)
	}
	major := 1
	if *h2 {
		major = 2
	}
	a := strings.Split(*ports, ",")
	eps := make([]*endpoint, *conns)
	for i := range eps {
		eps[i] = newEndpoint(a[i%len(a)], *h2)
		if err := eps[i].get(major); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
	}
	enc := json.NewEncoder(os.Stdout)
	enc.Encode(phase(eps, *streams, major, *warm, false))
	in := bufio.NewScanner(os.Stdin)
	if !in.Scan() || in.Text() != "start" {
		os.Exit(2)
	}
	enc.Encode(phase(eps, *streams, major, *run, *timeline))
	if !in.Scan() {
		os.Exit(2)
	}
}
