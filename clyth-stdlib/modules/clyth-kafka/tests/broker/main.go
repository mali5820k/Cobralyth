// SPDX-License-Identifier: MIT
package main

import (
	"fmt"
	"github.com/twmb/franz-go/pkg/kfake"
	"os"
)

func main() {
	n := 1
	if len(os.Args) > 1 && os.Args[1] == "--cluster" {
		n = 3
	}
	c, err := kfake.NewCluster(kfake.NumBrokers(n), kfake.SeedTopics(int32(n), "events"))
	if err != nil {
		panic(err)
	}
	defer c.Close()
	if n == 3 {
		for i := int32(0); i < 3; i++ {
			if err := c.MoveTopicPartition("events", i, i); err != nil {
				panic(err)
			}
		}
	}
	fmt.Println(c.ListenAddrs()[0])
	var b [1]byte
	os.Stdin.Read(b[:])
}
