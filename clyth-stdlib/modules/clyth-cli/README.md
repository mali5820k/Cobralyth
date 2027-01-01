# clyth-cli

Declare flags and named options once, then use the same declarations for parsing and help. The optional terminal list keeps its selection between commands. The v1.1.0 Linux SDK includes this module. No package setup is needed.

```clyth
import clyth-cli
int32 main() {
    CliParser args=new CliParser();
    args.option("name","n","Who to greet");
    args.flag("help","h","Print help");
    args.read(1);
    if (args.has("help")) { emitText(args.help("hello [OPTIONS]")); return 0; }
    emitText("Hello, "+args.value("name","world")+"!\n");
    return 0;
}
```

Save as `hello.clyth`. Run `clyth build hello.clyth -o hello` and `./hello -n Ada` to print `Hello, Ada!`.

## Parsing rules

- `read(1)` skips the executable. Use `read(2)` after selecting a subcommand. The process reader uses Linux `/proc/self/cmdline` so empty arguments survive. For supplied arguments, `parse(words)` starts at the first string in a vector. Each parse replaces the previous result. Discard partial results after an error.
- A long name begins with an ASCII letter and may contain letters, digits and hyphens. Give it a single short letter or `""`. Options take a separate value or use `=`, as in `--name=Ada`. Use `=` for a value beginning with a dash. Flags take no value. There are no combined short flags.
- Read `positionals` in order. A lone dash is positional. A double dash ends option processing. Unknown or duplicate options, missing values and invalid nonnegative int32 values in `number` raise `CliError.Usage`. Use `has` to distinguish an empty value from an absent one.

## Select a task

```sh
clyth build examples/tasks.clyth -o tasks
./tasks --at 1 --once build test deploy
./tasks build test deploy
```

The first command with `--once` marks `test` with `>`. In the interactive list, type `n`, `p`, `g`, `G` or `q` and press Enter to go forward, back, first, last or quit. `TerminalList(title,height)` exposes `rows`, `select(index)`, `index()`, `handle(key)` and `render(ansi)`. `run(true)` redraws with ANSI escapes. `run(false)` appends pages. It reads whole lines on Linux and requires reopenable standard streams. Use TerminalScreen for immediate key input, mouse events and responsive panels.

## Build an interactive picker

Run `clyth build examples/picker.clyth -o picker` and `./picker` in a Linux terminal. Use arrows or click, then press Enter. The selected task prints after the normal terminal returns. `q` cancels the picker.

`TerminalScreen.open()` acquires the terminal attached to standard input. It switches to the alternate screen, enables SGR mouse reports and requests terminal dimensions using a cursor position report. The initial fallback is 80 by 24. The screen checks again during idle periods. It supports up to 512 columns and 160 rows. This session owns the terminal while open and uses cooperative SIGINT and SIGTERM handling. Call `close()` before printing the result. Scope cleanup also attempts restoration. Do not run two event loops on one terminal.

- `TerminalPane.place(x,y,width,height)` uses one-based cells. Lay out the visible panes again on a size event.
- `TerminalCursor` keeps the selected row and top of the visible window. `screen.list` draws rows from a string vector. `screen.panel` and `screen.label` draw a heading and a clipped label.
- `TerminalTabs` shares hit testing between mouse input and the drawn tab widths. `TerminalInput` edits bounded, printable ASCII with Backspace.
- `screen.next(event)` waits for a key, click, wheel movement, resize or quit. `begin()` starts a frame and `show()` sends it to the terminal. Text uses fixed-width ASCII. Other bytes become question marks, including embedded terminal escapes. Use `TerminalList` for line-driven input.

## Build and test

```sh
clyth build tests/check.clyth -o check
./check
mkdir -p .build
clyth build-module . --name clyth-cli -o .build/cli.cmod
clyth build examples/tasks.clyth --module clyth-cli=.build/cli.cmod -o .build/tasks
```

## Check a local development archive

```sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/release
(cd .build/release && sha256sum --strict -c SHA256SUMS)
```

## Licensing & Implementation Provenance

| File | Description |
|---|---|
| [LICENSE](LICENSE) | MIT license covering original Clyth contributions, adaptations, and modifications. |
| [UPSTREAM_PROVENANCE.md](UPSTREAM_PROVENANCE.md) | Technical provenance, pinned upstream commits, original authors, applicable licenses, adapted components, and Clyth-specific modifications. |
| [ExternalLicenses.json](ExternalLicenses.json) | Canonical machine-readable external licensing records, including applicable license texts and copyright notices. |
| [ExternalLicenses.md](ExternalLicenses.md) | Generated human-readable representation of the external licensing records. |

Applicable upstream license terms and copyright notices remain in effect for their respective components. Retain original notices and the generated `.licenses.json` when redistributing compiled modules or applications. Run `python3 scripts/render-licenses.py --check` to verify the local inventory.


### Upstream Acknowledgment & Maintenance Responsibility

Clyth gratefully acknowledges the original developers, maintainers, and contributors whose open-source implementations have contributed to the development of its compiler, standard library, and package ecosystem.

Where an upstream implementation has been ported, translated, or adapted into Clyth, the resulting implementation is independently developed and maintained by the Clyth project. These adaptations are not official upstream releases and do not imply endorsement, affiliation, or maintenance responsibility on the part of the original developers.

Bug reports, feature requests, performance concerns, and support requests specific to Clyth implementations should be directed to the respective Clyth repository rather than to the original upstream maintainers.

All applicable upstream copyrights, licensing terms, and implementation provenance are preserved and acknowledged.
