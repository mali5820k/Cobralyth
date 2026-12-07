// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package main

import (
	"fmt"
	"os"

	"github.com/mali5820k/clyth-lsp/internal/lsp"
)

func main() {
	if err := lsp.Serve(os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "clyth-lsp:", err)
		os.Exit(1)
	}
}
