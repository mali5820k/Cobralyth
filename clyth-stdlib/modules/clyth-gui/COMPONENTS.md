# Persistent components

The window owns its component instances. Each method that creates a component returns a stable integer handle scoped to that window. Pass the same handle to a setter whenever the application state changes. Component handles expire when their window is destroyed. Access the window from its event loop.

```clyth
GuiWindow window=new GuiWindow();
int32 root=window.root();
window.stack(root,false,16,8);
window.center(root,true);
int32 status=window.label(root,"Ready");
window.style(status,"heading");
window.setText(status,"Build finished");
```

Call `drive(events, display, event)` inside the application loop. It prepares the visible frame, waits for input from the presenter, and applies built-in editing, checkbox and list behavior. The return value identifies the changed or activated component. Zero indicates an event without an application action, and a negative value indicates window closure. The example handles a theme change with `window.theme(window.isChecked(theme))`.

## Layout and input

- `stack(panel,horizontal,padding,gap)` arranges children in creation order. Pass `false` for a vertical stack.
- `center(panel,true)` centers the group along the stack and centers each child across it.
- `size(id,width,height)` accepts fixed logical pixels, `guiFit()` or `guiFill()`. Fill children split leftover pixels. When the window shrinks, children clip against their parent's content area. Fit text width uses a byte-count estimate. Set a fixed or fill width for labels containing wide glyphs.
- `label`, `button`, `textField`, `checkbox`, `panel` and `list` create persistent instances. `addItem` appends list entries. Only visible rows enter the frame. Call `filter(id,query)` to show matching entries. ASCII letters match without case distinctions, and other UTF-8 bytes match exactly. Filtering clears the selection and starts the viewport at its first matching row. `selected` returns the selected absolute row, initially -1.
- `setText`, `setChecked`, `enable`, `style` and `theme` update the stored state. Multiple setters before the next frame produce one repaint. Unchanged preparation reuses the existing frame. Refreshes transmit a framed display list through the presenter protocol.
- The single-line field accepts Unicode scalar events and backspace deletes a complete UTF-8 scalar. The presenter handles pointer targeting, Tab focus, keyboard activation and pixel scaling. Font coverage depends on the presenter. The editing model has an end cursor. IME composition, clipboard, selection and grapheme-aware deletion remain open.
- A window holds at most 1,024 components. Each list holds up to 16,384 items, and individual captions accept up to 4,096 bytes. Keep the encoded visible scene below the protocol's 1 MiB ceiling. The presenter also has an implementation-specific visible control limit.

## Build and run

From this package checkout with the self-hosted SDK on PATH, run

```sh
python3 -B tests/components.py --compiler clythc --out .build/components
```

The command separately compiles the GUI module and its example, checks component state and exercises input, layout and rendering through the real client. Launch the resulting example with the installed v1.1.0 presenter.

```sh
sdk_bin=$(dirname "$(readlink -f -- "$(command -v cdb-desktop)")")
presenter="$sdk_bin/../lib/clyth/cdb-native"
"$presenter/run-presenter.sh" "$presenter" -- "$PWD/.build/components/components"
```

The presenter chooses the available platform. Select `--backend sdk-x11` before `--` for the bundled software driver, or `--backend wayland` for native Wayland with compatible musl EGL libraries. See the [example source](examples/gui/components.clyth), [screenshot](examples/gui/components.png) and [display companion](platform/README.md).
