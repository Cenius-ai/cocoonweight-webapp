# Using CocoonWeight

Every example below is a real, copy-pasteable invocation. Hints printed by the tool
show the short form `cocoonweight ...`, which means `python3 cocoonweight.py ...`.

Throughout, `--data PATH` picks a store file for that invocation only; without it the
tool uses `./cocoonweight_data.json`.

---

## 1. Register a rearing batch

```console
$ python3 cocoonweight.py batch add --name Spring-A --start 2026-11-15
created batch "Spring-A" (start 2026-11-15)
next: cocoonweight tray add --batch "Spring-A" --label T1 --count 3
```

The name must be unique, and `--start` must be a real `YYYY-MM-DD` date. Both mistakes
print one line, exit 1 and write nothing:

```console
$ python3 cocoonweight.py batch add --name Spring-A --start 2026-11-20
error: batch "Spring-A" already exists - choose another name
$ echo $?
1

$ python3 cocoonweight.py batch add --name Spring-B --start 20/11/2026
error: start date must be YYYY-MM-DD (got "20/11/2026")
```

List what is registered, with the start date and how many trays each batch has:

```console
$ python3 cocoonweight.py batch list
batches (3)
BATCH     START       TRAYS
────────  ──────────  ─────
Spring-A  2026-11-15      5
Spring-B  2026-12-03      4
Summer-C  2026-12-11      0
```

---

## 2. Register trays

`--count` expands one label into individual trays, one row per physical tray:

```console
$ python3 cocoonweight.py tray add --batch Spring-A --label T1 --count 3
added 3 trays to batch "Spring-A": T1-1 T1-2 T1-3
next: cocoonweight yield add --batch "Spring-A" --tray T1-1 --weight 120
```

An omitted `--count` means one tray (`--label T2` creates `T2-1`). A label group can
only be created once per batch, and the count must be a whole number from 1 to 500:

```console
$ python3 cocoonweight.py tray add --batch Spring-A --label T1 --count 1
error: tray label group "T1" already exists in batch "Spring-A"

$ python3 cocoonweight.py tray add --batch Spring-A --label T2 --count 0
error: tray count must be a positive whole number (got "0")

$ python3 cocoonweight.py tray add --batch Spring-A --label T2 --count 2.5
error: tray count must be a positive whole number (got "2.5")
```

```console
$ python3 cocoonweight.py tray list --batch Spring-B
trays in batch "Spring-B" (4)
TRAY  GROUP  INDEX
────  ─────  ─────
L1-1  L1         1
L1-2  L1         2
L1-3  L1         3
L1-4  L1         4
```

Calling `tray list` before any tray exists tells you the exact next command:

```console
$ python3 cocoonweight.py tray list --batch Summer-C
no trays in batch "Summer-C" yet
next: cocoonweight tray add --batch "Summer-C" --label T1 --count 3
```

---

## 3. Record a cocoon harvest

Weights are grams only. Repeat the command as often as you harvest the same tray; the
entries are summed per tray.

```console
$ python3 cocoonweight.py yield add --batch Spring-A --tray T1-1 --weight 118.5
recorded 118.5 g against tray T1-1 in batch "Spring-A"
next: cocoonweight yield report --batch "Spring-A"

$ python3 cocoonweight.py yield add --batch Spring-A --tray T1-1 --weight 23
recorded 23.0 g against tray T1-1 in batch "Spring-A"
next: cocoonweight yield report --batch "Spring-A"
```

Refusals, each a single line with exit code 1 and nothing written:

```console
$ python3 cocoonweight.py yield add --batch Spring-A --tray T1-1 --weight abc
error: weight must be a number (got "abc")

$ python3 cocoonweight.py yield add --batch Spring-A --tray T1-1 --weight -5
error: weight cannot be negative (got "-5")

$ python3 cocoonweight.py yield add --batch Spring-A --tray TX-9 --weight 100
error: tray "TX-9" was not found in batch "Spring-A" - run `cocoonweight tray list --batch Spring-A` to see the tray labels
```

---

## 4. Read the batch report

```console
$ python3 cocoonweight.py yield report --batch Spring-A
batch "Spring-A" (start 2026-11-15)
TRAY   COCOON
────  ───────
T1-1  141.5 g
T1-2  132.0 g
T1-3    0.0 g
T2-1   96.5 g
T2-2    0.0 g

total cocoon weight: 370.0 g
average yield per tray: 74.0 g (370.0 g over 5 trays)
trays with a harvest: 3 of 5
```

Read the average carefully: it is the batch total divided by **every** tray in the
batch, so `T1-3` and `T2-2`, which have no harvest yet, count as zero. A batch that is
half harvested therefore reports a lower average rather than a flattering one. The
divisor (5 trays here) is printed next to the number so the arithmetic is checkable.

A batch with no trays says so instead of printing `0.0 g over 0 trays`:

```console
$ python3 cocoonweight.py yield report --batch Summer-C
batch "Summer-C" has no trays yet, so there is nothing to report
first step: cocoonweight tray add --batch "Summer-C" --label T1 --count 3
```

---

## 5. Log temperature and humidity

Normal rearing ranges are **20-30 C** and **60-90 %**. A reading outside them is still
saved — a heat spike is exactly what you want in the log — but it warns first:

```console
$ python3 cocoonweight.py climate add --batch Spring-A --temp 24.5 --humidity 72 --note "morning check, leaf changed at 07:00"
recorded reading 24.5 C / 72.0 % for batch "Spring-A" at 2026-12-13T19:21:34Z
next: cocoonweight climate add --batch "Spring-A" --temp 24 --humidity 70 --note evening check

$ python3 cocoonweight.py climate add --batch Spring-A --temp 33.5 --humidity 54 --note "afternoon heat spike, window opened"
warning: temp 33.5 C / humidity 54.0 % is outside the normal ranges (temperature 20-30 C, humidity 60-90 %) - reading saved anyway
recorded reading 33.5 C / 54.0 % for batch "Spring-A" at 2026-12-12T19:21:34Z
next: cocoonweight climate add --batch "Spring-A" --temp 24 --humidity 70 --note evening check
```

Non-numeric input is refused before anything is written:

```console
$ python3 cocoonweight.py climate add --batch Spring-A --temp warm --humidity 70 --note test
error: temperature must be a number (got "warm")
```

The log itself is newest first and every line carries its ISO-8601 UTC timestamp plus
an explicit `RANGE` column, so the out-of-range marker never depends on colour:

```console
$ python3 cocoonweight.py climate list --batch Spring-A
climate log for batch "Spring-A" (3 readings, newest first)
RECORDED (UTC)          TEMP  HUMIDITY  NOTE                                  RANGE
────────────────────  ──────  ────────  ────────────────────────────────────  ────────────
2026-12-13T19:21:34Z  24.5 C    72.0 %  morning check, leaf changed at 07:00  in range
2026-12-13T13:21:34Z  26.0 C    66.0 %  mulberry leaf top-up, trays rotated   in range
2026-12-12T19:21:34Z  33.5 C    54.0 %  afternoon heat spike, window opened   out of range
```

---

## 6. Turn the PIN gate on

```console
$ python3 cocoonweight.py auth init --pin 4321
write gate is on - PIN set for this store (cocoonweight_data.json)
write commands now require --pin; batch list, tray list, yield report and climate list stay open
```

From then on the four write commands refuse to run without a matching `--pin`. A
missing PIN and a wrong PIN produce the same one-line message and write nothing:

```console
$ python3 cocoonweight.py tray add --batch Spring-A --label T2 --count 1
error: write commands need a valid --pin - pass --pin <digits> (set or replace it with `cocoonweight auth init --pin <digits>`)

$ python3 cocoonweight.py tray add --batch Spring-A --label T2 --count 1 --pin 0000
error: write commands need a valid --pin - pass --pin <digits> (set or replace it with `cocoonweight auth init --pin <digits>`)

$ python3 cocoonweight.py tray add --batch Spring-A --label T2 --count 1 --pin 4321
added 1 tray to batch "Spring-A": T2-1
next: cocoonweight yield add --batch "Spring-A" --tray T2-1 --weight 120
```

Reads never ask for the PIN:

```console
$ python3 cocoonweight.py batch list
batches (1)
BATCH     START       TRAYS
────────  ──────────  ─────
Spring-A  2026-11-15      4
```

The store keeps only a salted SHA-256 hash (`settings.pin_salt`, `settings.pin_hash`);
the digits are never stored and never echoed back. Re-running `auth init --pin`
replaces the PIN.

---

## 7. Use a different store, or the sample data

```console
$ python3 cocoonweight.py --data examples/sample_store.json batch list
batches (3)
BATCH     START       TRAYS
────────  ──────────  ─────
Spring-A  2026-11-15      5
Spring-B  2026-12-03      4
Summer-C  2026-12-11      0
```

`--data` also works after the subcommand, so `... batch list --data /tmp/other.json`
is the same invocation. A missing file is an empty store (exit 0); a corrupt file is
one line and exit 1 with the file left untouched:

```console
$ printf '{not json' > /tmp/bad.json
$ python3 cocoonweight.py --data /tmp/bad.json batch list
error: store /tmp/bad.json cannot be read: it is not valid JSON (line 1, column 2) - fix or remove the file
$ echo $?
1
```

---

## 8. Help and exit codes

```console
$ python3 cocoonweight.py --help          # command index, examples, global flags
$ python3 cocoonweight.py tray add -h     # usage + every argument of one command
$ python3 cocoonweight.py frobnicate
error: unknown command "frobnicate" - run `cocoonweight --help` to list the commands
$ echo $?
2
```

| Exit code | Meaning |
| --- | --- |
| `0` | the command succeeded (including the "nothing here yet" messages) |
| `1` | validation refused the input, or the store could not be read/written — nothing was changed |
| `2` | usage error: unknown command, missing required flag (a `--help` hint is printed) |

Every expected mistake prints exactly one line on stderr; a traceback means a bug, not
a user error. Results go to stdout, so `python3 cocoonweight.py yield report --batch
Spring-A > report.txt` captures the report alone.

---

## 9. Run the whole loop non-interactively

```console
$ bash demo.sh
...
transcript: demo_output.txt
store: /tmp/tmp.dUNDF6Fzyi/cocoonweight_demo.json (temp directory, safe to delete)
DEMO OK
```

The transcript in `demo_output.txt` is the full session: batch, trays, harvests, the
report, the climate log with its warning, the PIN gate refusing two writes and then
accepting one, and every command's real output.
