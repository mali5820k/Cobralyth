# clyth-gui

Persistent controls, layout, drawing, raycore primitives and a separate renderer entry point. The Linux SDK includes the display companion. Native Wayland can use the bundled software renderer. Set `CLYTH_GUI_BACKEND=sdk-wayland` to select it explicitly. See [presentation and acceleration](platform/README.md).

See `examples/gui/components.clyth`, `examples/raycore/specimen.clyth` and `tools/renderer`. The renderer exchanges frames with the presenter. The headless test does not open a window.

## Desktop windows

On Wayland the presenter supplies a title bar with minimize, maximize, restore and close buttons. Drag the title bar to move a window, double-click to toggle maximization or drag an edge to resize. The compositor handles these requests and can impose its own window policy. On X11 the window manager decorates the window. Text fields request the text cursor only while the pointer is over them.

## Drawing and input

The presenter combines consecutive pointer movements. It delivers clicks and key events in order. Glyphs use a common baseline. On the bundled X11 softpipe renderer, the presenter keeps the previous frame and redraws the changed rectangles, including the area a moving control leaves behind. Set `CLYTH_GUI_FULL_REDRAW=1` to compare with a full redraw. Use `CLYTH_GPU_TRACE=1` to check the renderer and event counts. Hardware rendering follows the usual GPU path.

## Install and test

Run from this module directory with the Linux x86-64 v1.1.0 SDK on your PATH. The compiler resolves imports offline.

```sh
clythc build tests/check.clyth -o check
./check
```

Use `import clyth-gui` in application source. Direct dependencies: none. The source archive is named `clyth-gui.tar.gz`. For manual builds use the same module names with `build-module --name` and `--module`. The standard library is a compiler target.

## Style components from a file

Keep layout and events in Clyth. Change the theme or a control’s appearance in [dashboard.style](examples/gui/dashboard.style) and restart the program. No rebuild is needed for a style edit.

```css
window { theme: light; }
.workspace { appearance: surface; }
.heading { appearance: heading; }
.confirm { appearance: primary; }
```

The [working dashboard](examples/gui/stylesheet.clyth) loads the sheet once. Pass a class name without the leading dot. Several buttons can use the same class.

```clyth
GuiStyleSheet sheet = new GuiStyleSheet("examples/gui/dashboard.style");
GuiWindow window = new GuiWindow();
int32 save = window.button(window.root(), "Save");
sheet.applyTheme(window);
sheet.apply(window, save, "confirm");
```

Each call sets the component’s appearance immediately. The next frame uses that state. The window retains no link to the file or sheet. To reload, create another sheet and reapply the rules. The renderer controls the palette, font metrics and interaction states.

| Selector | Property | Values |
|---|---|---|
| `window` | `theme` | `dark`, `light` |
| Panel class | `appearance` | `panel`, `surface`, `toolbar`, `status` |
| Label class | `appearance` | `label`, `muted`, `heading`, `title`, `eyebrow`, `mono` |
| Button class | `appearance` | `button`, `primary` |

The last rule for a name wins. Use one declaration per rule and end the value with a semicolon. Names are case-sensitive, start with an ASCII letter or underscore and may also contain digits and hyphens. The limits are 64 characters per name, 256 class rules and 64 KiB per sheet. Unknown classes, invalid rules and applying a style to the wrong kind of control raise `GuiError`. A missing theme leaves the window theme unchanged. Browser selectors, comments, custom RGB values and layout properties are outside this format.

From this module directory, try the dashboard or check the two frames without a display. The window command uses the presenter in the Linux SDK.

```sh
mkdir -p .build
clythc build examples/gui/stylesheet.clyth -o .build/dashboard
python3 -B tests/stylesheet.py .build/dashboard
presenter="$(dirname "$(command -v cdb-desktop)")/../lib/clyth/cdb-native"
"$presenter/run-presenter.sh" "$presenter" --title Dashboard -- "$PWD/.build/dashboard"
```

## Check a local development archive

```sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/local
(cd .build/local && sha256sum --strict -c SHA256SUMS)
```

## Chart primitives

Use `guiSegment(frame, x0, y0, x1, y1, ink)` for a line, `guiPoint(frame, x, y, ink)` for a marker or `guiSwatch(frame, x, y, width, height, ink)` for a filled rectangle. Coordinates are logical pixels. Pass a palette index from 0 through 5 and check the boolean result. The SDK renderer draws each segment as two triangles. See clyth-plot for axes and data scaling.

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
