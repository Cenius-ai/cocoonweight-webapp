# CocoonWeight — design source of truth

CocoonWeight is a terminal product, so the design system is expressed in the output
layer of `cocoonweight.py` (the `Palette` class and `render_table`) rather than in a
stylesheet. This file is the committed direction every screen/command consumes; do not
introduce a second palette, a second type personality or a second shape language.

## Tokens

| Token | Value | Where it lives |
| --- | --- | --- |
| Accent (CSS form) | `oklch(0.58 0.12 42)` | documented here; CSS is not shipped (there is no web surface) |
| Accent (hex) | `#b45f3d` | `ACCENT_RGB = (180, 95, 61)` in `cocoonweight.py` — emitted as 24-bit ANSI, because a terminal cannot parse `oklch()` |
| Surface / mode | terminal dark — the only honest CLI surface; no background colour is painted, the terminal's dark default is the surface | `Palette` never sets a background |
| Neutral ramp | the terminal's own text colour plus the box-drawing rule (`─`, U+2500) and middle dot (`·`, U+00B7); no second foreground colour | `RULE`, `BULLET` |
| Type personality | monospace only, one family (the terminal's default mono); no font loading, no fallback stack to manage | n/a |
| Density | compact: one blank line between blocks, two-space column gap, no vertical padding | `TABLE_GAP = "  "` |
| Shape language | no chrome, no boxes with corners — header row, `─` rule, aligned columns, indented confirmations | `render_table()` |

`#b45f3d` is the same accent as `oklch(0.58 0.12 42)`; the hex is the form used
wherever a renderer cannot parse OKLCH (here: ANSI escape sequences).

## Rules the output follows

1. **Aligned columns.** Every table is header row → `─` rule → rows, left-aligned text
   and right-aligned numbers, two-space gap. Numbers right-align so gram totals can be
   compared by eye down the column.
2. **One accent, primary status only.** The accent marks the verb of a successful
   write (`created`, `added`, `recorded`), a `warning:` prefix and the `write gate is
   on` line. Nothing else is coloured.
3. **No colour-only signal.** Every coloured word also reads correctly as plain text
   (`warning:`, `out of range`, `in range`), and colour is disabled entirely when
   stdout is not a TTY or when `NO_COLOR` is set — so pipes, files and the recorded
   demo transcript are identical to what a colour terminal shows, minus the escapes.
4. **Help first.** A bare `cocoonweight` prints the command index; every error line
   ends with the next command to run (`- run \`cocoonweight --help\``), and every
   "nothing here yet" message names the exact command that fills it.
5. **Compact, one screen at a time.** No banners, no splash, no progress indicators:
   the local JSON read is synchronous, so first paint is always seeded content.

## Reading a transcript

```
$ cocoonweight yield report --batch Spring-A
batch "Spring-A" (start 2026-11-15)      <- context line, plain
TRAY   COCOON                            <- header row
────  ───────                             <- box-drawing rule
T1-1  141.5 g                            <- right-aligned weights
T1-3    0.0 g                            <- the empty tray is still a row
total cocoon weight: 370.0 g             <- plain
average yield per tray: 74.0 g (370.0 g over 5 trays)   <- the divisor is shown
```
