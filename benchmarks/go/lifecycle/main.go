package main

import (
	"bufio"
	"fmt"
	"os"
	"strconv"
	"time"
)

func batch(seed, kind int) bool {
	if kind == 2 {
		m := make(map[int32]int32)
		for i := 0; i < 16384; i++ {
			m[int32((i*40503+seed)&16383)] = int32(i + 1)
		}
		for i := 0; i < 16384; i++ {
			if m[int32((i*40503+seed)&16383)] != int32(i+1) {
				return false
			}
		}
		return true
	}
	if kind == 3 {
		s := make(map[int32]struct{})
		for i := 0; i < 16384; i++ {
			s[int32((i*40503+seed)&16383)] = struct{}{}
		}
		for i := 0; i < 16384; i++ {
			if _, ok := s[int32((i*40503+seed)&16383)]; !ok {
				return false
			}
		}
		return true
	}
	var v []int32
	for i := 0; i < 16384; i++ {
		v = append(v, int32((i*40503+seed)&16383))
	}
	for i, x := range v {
		if x != int32((i*40503+seed)&16383) {
			return false
		}
	}
	return true
}
func main() {
	secs, err := strconv.Atoi(os.Args[1])
	if err != nil {
		panic(err)
	}
	kind := 1
	if len(os.Args) > 2 {
		kind, err = strconv.Atoi(os.Args[2])
		if err != nil || kind < 1 || kind > 3 {
			panic("invalid collection")
		}
	}
	origin := time.Now()
	seed := 173
	out := bufio.NewWriter(os.Stdout)
	for sec := 1; sec <= secs; sec++ {
		var bins [256]int
		var elapsed int64
		for {
			start := time.Now()
			if !batch(seed, kind) {
				panic("checksum")
			}
			end := time.Now()
			ns := end.Sub(start).Nanoseconds()
			s := 0
			for ns >= 16 && s < 30 {
				ns /= 2
				s++
			}
			bins[min(255, s*8+int(ns))]++
			seed = (seed + 1) & 16383
			elapsed = end.Sub(origin).Nanoseconds()
			if elapsed >= int64(sec)*1000000000 {
				break
			}
		}
		fmt.Fprint(out, elapsed)
		for _, n := range bins {
			fmt.Fprint(out, " ", n)
		}
		fmt.Fprintln(out)
		out.Flush()
	}
}
