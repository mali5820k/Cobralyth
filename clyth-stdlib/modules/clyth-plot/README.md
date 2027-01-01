# clyth-plot

Plot a sampled function, draw pairs of observations or count measurements in bins. Use the Linux x86-64 Clyth 1.1.0 SDK with its bundled clyth-gui and clyth-math modules.

## Run the oscillator

With the SDK on PATH, run `clyth-gui --demo` to open the installed example. To build it yourself from this directory, use these commands.

```sh
clyth build examples/oscillator.clyth -o oscillator
clyth-gui ./oscillator
```

Select High to damp the oscillation more quickly. The signal contracts toward zero, the phase portrait spirals inward and more observations land near zero in the histogram. Select Light to change the theme. The window needs 700 by 580 logical pixels for all three charts. The display companion uses the available Wayland or X11 session and OpenGL driver. Running the binary alone starts a frame producer that expects the presenter on its standard streams.

## Draw a chart

Import clyth-gui, clyth-math and clyth-plot. Inside a GUI frame, draw a sine wave with 128 intervals.

~~~clyth
PlotSeries wave = plotFunction(mathSin, 0, mathPi(), 128);
PlotChart chart = new PlotChart();
chart.bounds(20, 20, 640, 360);
chart.range(0, mathPi(), 0, mathOne());
chart.axes(frame, 4, 4, 2);
chart.series(frame, wave, 0, false);
~~~

- Coordinates are Q16.16. Bounds take x, y, width and height in logical pixels. Set an increasing range for each axis. Axes take column and row divisions, then decimal places.
- For binary64 sampling, pass a struct with a `uint64 value(uint64 x)` method to `plotFunction64<Square64>(law, f64FromInt(-1), f64FromInt(1), 4)`. Only the finished samples are converted to Q16.16 for drawing. See [the working test](tests/check.clyth).
- Use `PlotSeries.add(x, y)` for paired data, `clear()` to reuse the series and `series(frame, data, ink, true)` for points. Ink is a theme palette index from 0 through 5. Out-of-range samples break lines.
- `plotHistogram(values, low, high, bins)` skips outliers and includes the upper endpoint in the last bin. Use `chart.bars(frame, counts, ink)` with zero as the y minimum and a maximum that covers all counts.
- Allow 220 by 130 pixels per chart, at least two horizontal pixels per bar and at most 1800 points per series. The GUI frame has a shared budget of 2048 controls, including labels, grid lines and marks. Sample densely enough to capture discontinuities. There is no automatic discontinuity detector.

## Tests

```sh
clyth build tests/check.clyth -o check && ./check
python3 -B tests/interactions.py ./oscillator
```

The interaction test drives the real frame producer without opening a window.

## Check a local development archive

```sh
python3 -B scripts/render-licenses.py --check
python3 -B build-release.py --cli "$(command -v clythp)" --out build-v1.1.0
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
