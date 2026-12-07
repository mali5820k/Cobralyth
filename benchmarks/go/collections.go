package main

import (
	"container/list"
	"fmt"
	"os"
	"slices"
	"strings"
	"time"
)

func sample(op, n, seed int, a []int32) {
	key := func(i int) int32 { return int32((i*40503 + seed) & (n - 1)) }
	var v []int32
	var l list.List
	m := make(map[int32]int32)
	s := make(map[int32]struct{})
	text := [2]string{"ab\x00x", "ab\x00y"}
	for i := 0; i < n; i++ {
		switch op {
		case 4:
			m[key(i)] = 0
		case 5:
			s[key(i)] = struct{}{}
		case 8, 9, 15:
			a[i] = key(i)
		}
	}
	var copied []int32
	if op == 15 {
		copied = make([]int32, n)
	}
	var material [3]string
	if op == 16 {
		for i, name := range []string{"haystack.bin", "hit.bin", "miss.bin"} {
			b, err := os.ReadFile(name)
			if err != nil {
				panic(err)
			}
			material[i] = string(b)
		}
	}
	var cursor *list.Element
	if op == 11 {
		l.PushBack(-1)
		cursor = l.PushBack(-2)
		l.PushBack(-3)
	}
	real := float64(seed)
	var sum int64
	start := time.Now()
	switch op {
	case 1:
		for i := range n {
			a[key(i)] = int32(i)
		}
		for i := range n {
			sum += int64(a[key(i)])
		}
	case 2:
		for i := range n {
			v = append(v, key(i))
		}
	case 3:
		for i := range n {
			l.PushBack(key(i))
		}
	case 4:
		for i := range n {
			m[key(i)] = int32(i + 1)
		}
	case 5:
		for i := range n {
			if _, ok := s[key(i)+int32(n)]; !ok {
				sum++
			}
		}
	case 6:
		for i := range n {
			sum += int64(1 + strings.Index(text[key(i)&1], "\x00x"))
		}
	case 7:
		sum = int64(seed)
		for range n {
			sum = (sum*1664525 + 1013904223) % 2147483647
		}
	case 8:
		slices.Sort(a)
	case 9:
		copied = slices.Clone(a)
	case 10:
		for i := range n {
			l.PushFront(key(i))
		}
	case 11:
		for i := range n {
			e := l.InsertBefore(key(i), cursor)
			if e.Value.(int32) == key(i) {
				sum++
			}
			l.Remove(e)
		}
	case 13:
		for i := range n {
			real = (real + float64(key(i))) * 0.5
		}
	case 15:
		copy(copied, a)
	case 16:
		for i := range n {
			k := key(i)
			off := k & 31
			at := strings.Index(material[0][off:], material[1+(k&1)])
			if at >= 0 {
				sum += 1 + int64(off) + int64(at)
			}
		}
	default:
		panic("operation")
	}
	ns := time.Since(start).Nanoseconds()
	switch op {
	case 2:
		for i, x := range v {
			if x == key(i) {
				sum++
			}
		}
	case 3:
		i := 0
		for e := l.Front(); e != nil; e = e.Next() {
			if e.Value.(int32) == key(i) {
				sum++
			}
			i++
		}
	case 4:
		for i := range n {
			if m[key(i)] == int32(i+1) {
				sum++
			}
		}
	case 8:
		for i, x := range a {
			if x == int32(i) {
				sum++
			}
		}
	}
	if op == 9 || op == 15 {
		copied[0] = -1
		for i := range n {
			x := key(i)
			if i == 0 {
				x = -1
			}
			if a[i] == key(i) && copied[i] == x {
				sum++
			}
		}
	}
	if op == 10 {
		i := n - 1
		for e := l.Front(); e != nil; e = e.Next() {
			if e.Value.(int32) == key(i) {
				sum++
			}
			i--
		}
	}
	if op == 11 && (l.Len() != 3 || cursor.Value.(int) != -2) {
		panic("cursor")
	}
	if op == 13 {
		sum = int64(real * 1024)
	}
	count := n
	if op == 1 || op == 11 {
		count *= 2
	}
	fmt.Println(ns, count, sum)
}
func main() {
	f, err := os.Open("case.input")
	if err != nil {
		panic(err)
	}
	defer f.Close()
	var op, n, seed, repeat int
	if _, err = fmt.Fscan(f, &op, &n, &seed, &repeat); err != nil {
		panic(err)
	}
	for range repeat {
		switch n {
		case 1024:
			var a [1024]int32
			sample(op, n, seed, a[:])
		case 16384:
			var a [16384]int32
			sample(op, n, seed, a[:])
		default:
			panic("size")
		}
	}
}
