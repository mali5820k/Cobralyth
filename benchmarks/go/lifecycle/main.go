package main

import (
	"bufio"
	"fmt"
	"os"
	"strconv"
	"time"
)

func batch(seed int) bool {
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
	origin := time.Now()
	seed := 173
	out := bufio.NewWriter(os.Stdout)
	for sec := 1; sec <= secs; sec++ {
		var bins [256]int
		var elapsed int64
		for {
			start := time.Now()
			if !batch(seed) {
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
