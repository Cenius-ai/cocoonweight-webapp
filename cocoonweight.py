#!/usr/bin/env python3
"""CocoonWeight - track silkworm rearing batches, tray cocoon yields and climate notes.

Single file, standard library only. Every batch, tray, yield entry and climate note
lives in one pretty-printed JSON document (default ./cocoonweight_data.json, or the
path given with --data PATH). An optional local operator PIN gates the write commands.

Run `python3 cocoonweight.py --help` for the command index.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

PROG = "cocoonweight"
VERSION = "1.0.0"

DEFAULT_DATA_PATH = "cocoonweight_data.json"
STORE_VERSION = 1

TEMPERATURE_RANGE_C = (20.0, 30.0)
HUMIDITY_RANGE_PCT = (60.0, 90.0)
MAX_TRAYS_PER_GROUP = 500

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2

EXIT_CODE_HELP = "exit codes: 0 success, 1 validation or store error, 2 usage error"

WRITE_ACTIONS = frozenset(
    {("batch", "add"), ("tray", "add"), ("yield", "add"), ("climate", "add")}
)

# The committed accent, #b45f3d. CSS uses oklch(0.58 0.12 42); a terminal cannot
# parse oklch(), so the accent reaches the screen as 24-bit ANSI from this hex.
ACCENT_RGB = (180, 95, 61)

RULE = "\u2500"  # box-drawing light horizontal
BULLET = "\u00b7"  # middle dot


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #


class CocoonError(Exception):
    """An expected, user-facing failure: one line on stderr, exit code 1."""


class ValidationError(CocoonError):
    """Input did not satisfy the documented rules; nothing was written."""


class StoreError(CocoonError):
    """The JSON store could not be read, parsed or written; nothing was changed."""


# --------------------------------------------------------------------------- #
# Terminal styling
# --------------------------------------------------------------------------- #


class Palette:
    """One accent, no colour-only signal: the words carry the meaning."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    @classmethod
    def for_stream(cls, stream: object) -> Palette:
        if os.environ.get("NO_COLOR") is not None:
            return cls(False)
        if os.environ.get("TERM") == "dumb":
            return cls(False)
        is_tty = getattr(stream, "isatty", None)
        return cls(bool(is_tty and is_tty()))

    def accent(self, text: str) -> str:
        if not self.enabled:
            return text
        red, green, blue = ACCENT_RGB
        return f"\x1b[38;2;{red};{green};{blue}m{text}\x1b[0m"


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #


def utc_now() -> str:
    """ISO-8601 UTC timestamp with a trailing Z, second resolution."""
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return stamp.replace("+00:00", "Z")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def format_grams(value: float) -> str:
    return f"{value:.1f} g"


TABLE_GAP = "  "


def render_table(
    headers: list[str],
    rows: list[list[str]],
    right_align: frozenset[int] = frozenset(),
) -> list[str]:
    """Aligned terminal columns: header row, box-drawing rule, body rows."""
    widths = [len(head) for head in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def render_row(cells: list[str]) -> str:
        parts = [
            cell.rjust(widths[index]) if index in right_align else cell.ljust(widths[index])
            for index, cell in enumerate(cells)
        ]
        return TABLE_GAP.join(parts).rstrip()

    lines = [render_row(headers), TABLE_GAP.join(RULE * width for width in widths)]
    lines.extend(render_row(row) for row in rows)
    return lines


def print_lines(lines: list[str]) -> None:
    for line in lines:
        print(line)


# --------------------------------------------------------------------------- #
# Validation primitives
# --------------------------------------------------------------------------- #

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
INTEGER_PATTERN = re.compile(r"^[+-]?\d+$")


def require_text(raw: str, field: str) -> str:
    text = (raw or "").strip()
    if not text:
        raise ValidationError(f"{field} cannot be empty")
    if any(character in text for character in "\r\n\t"):
        raise ValidationError(f"{field} cannot contain tabs or line breaks")
    return text


def parse_start_date(raw: str) -> date:
    text = (raw or "").strip()
    if not DATE_PATTERN.match(text):
        raise ValidationError(f'start date must be YYYY-MM-DD (got "{raw}")')
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValidationError(
            f'start date must be a real calendar date in YYYY-MM-DD (got "{raw}")'
        ) from None


def parse_tray_count(raw: str) -> int:
    text = (raw or "").strip()
    if not INTEGER_PATTERN.match(text):
        raise ValidationError(
            f'tray count must be a positive whole number (got "{raw}")'
        )
    count = int(text)
    if count < 1:
        raise ValidationError(
            f'tray count must be a positive whole number (got "{raw}")'
        )
    if count > MAX_TRAYS_PER_GROUP:
        raise ValidationError(
            f"tray count must be {MAX_TRAYS_PER_GROUP} or fewer (got {count})"
        )
    return count


def parse_number(raw: str, field: str) -> float:
    text = (raw or "").strip()
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise ValidationError(f'{field} must be a number (got "{raw}")') from None
    if not math.isfinite(value):
        raise ValidationError(f'{field} must be a number (got "{raw}")')
    return value


def parse_weight(raw: str) -> float:
    weight = parse_number(raw, "weight")
    if weight < 0:
        raise ValidationError(f'weight cannot be negative (got "{raw}")')
    return weight


# --------------------------------------------------------------------------- #
# Store: one pretty-printed JSON document, written atomically
# --------------------------------------------------------------------------- #


def empty_document() -> dict:
    return {
        "store_version": STORE_VERSION,
        "settings": {},
        "batches": [],
        "trays": [],
        "yields": [],
        "climate": [],
    }


LIST_FIELDS = ("batches", "trays", "yields", "climate")


def resolve_data_path(raw: str) -> Path:
    return Path(os.path.expanduser(raw))


def _validate_document(raw: object, path: Path) -> dict:
    if not isinstance(raw, dict):
        raise StoreError(
            f"store {path} cannot be read: top level is not a JSON object "
            "(fix or remove the file)"
        )
    document = empty_document()
    for field in LIST_FIELDS:
        value = raw.get(field, [])
        if value is None:
            value = []
        if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
            raise StoreError(
                f'store {path} cannot be read: "{field}" is not a list of objects '
                "(fix or remove the file)"
            )
        document[field] = list(value)
    settings = raw.get("settings") or {}
    if not isinstance(settings, dict):
        raise StoreError(
            f'store {path} cannot be read: "settings" is not an object '
            "(fix or remove the file)"
        )
    document["settings"] = dict(settings)
    return document


def load_document(path: Path) -> dict:
    """A missing file is an empty store; unreadable or corrupt JSON is an error."""
    if not path.exists():
        return empty_document()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise StoreError(
            f"store {path} cannot be read: {exc.strerror or exc}"
        ) from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StoreError(
            f"store {path} cannot be read: it is not valid JSON "
            f"(line {exc.lineno}, column {exc.colno}) - fix or remove the file"
        ) from exc
    return _validate_document(raw, path)


def save_document(path: Path, document: dict) -> None:
    """Write to a temp file next to the target, then os.replace it into place."""
    payload = json.dumps(document, indent=2) + "\n"
    directory = path.parent if str(path.parent) else Path(".")
    tmp_name = ""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handle, tmp_name = tempfile.mkstemp(
            dir=str(directory), prefix=".cocoonweight-", suffix=".tmp"
        )
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, path)
    except OSError as exc:
        if tmp_name and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise StoreError(
            f"store {path} could not be written: {exc.strerror or exc}"
        ) from exc


# --------------------------------------------------------------------------- #
# Lookups
# --------------------------------------------------------------------------- #


def require_batch(document: dict, name: str) -> dict:
    wanted = (name or "").strip()
    if not document["batches"]:
        raise ValidationError(
            f"there are no batches yet - start with: {PROG} batch add "
            "--name Spring-A --start YYYY-MM-DD"
        )
    for batch in document["batches"]:
        if batch.get("name") == wanted:
            return batch
    raise ValidationError(
        f'batch "{wanted}" was not found - run `{PROG} batch list` to see the saved batches'
    )


def batch_trays(document: dict, batch: dict) -> list[dict]:
    return [tray for tray in document["trays"] if tray.get("batch_id") == batch["id"]]


def require_tray(document: dict, batch: dict, label: str) -> dict:
    wanted = (label or "").strip()
    for tray in batch_trays(document, batch):
        if tray.get("label") == wanted:
            return tray
    raise ValidationError(
        f'tray "{wanted}" was not found in batch "{batch["name"]}" '
        f"- run `{PROG} tray list --batch {batch['name']}` to see the tray labels"
    )


# --------------------------------------------------------------------------- #
# Operator PIN gate
# --------------------------------------------------------------------------- #


def hash_pin(salt: str, pin: str) -> str:
    return hashlib.sha256(f"{salt}{pin}".encode("utf-8")).hexdigest()


def require_pin(document: dict, supplied: str | None) -> None:
    """Write commands need the stored PIN; missing and wrong read the same."""
    settings = document.get("settings") or {}
    stored_hash = settings.get("pin_hash")
    if not stored_hash:
        return
    salt = settings.get("pin_salt") or ""
    if supplied is None or not hmac.compare_digest(hash_pin(salt, supplied), stored_hash):
        # Missing and wrong PIN read identically: the gate never says which one it saw.
        raise ValidationError(
            f"write commands need a valid --pin - pass --pin <digits> "
            f"(set or replace it with `{PROG} auth init --pin <digits>`)"
        )


# --------------------------------------------------------------------------- #
# batch commands
# --------------------------------------------------------------------------- #


def cmd_batch_add(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    name = require_text(args.name, "batch name")
    if any(batch.get("name") == name for batch in document["batches"]):
        raise ValidationError(f'batch "{name}" already exists - choose another name')
    start = parse_start_date(args.start)
    document["batches"].append(
        {
            "id": new_id("batch"),
            "name": name,
            "start_date": start.isoformat(),
            "created_at": utc_now(),
        }
    )
    save_document(path, document)
    print(f'{palette.accent("created")} batch "{name}" (start {start.isoformat()})')
    print(
        f'next: {PROG} tray add --batch "{name}" --label T1 --count 3'
    )
    return EXIT_OK


def cmd_batch_list(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    batches = document["batches"]
    if not batches:
        print("no batches yet")
        print(f"first step: {PROG} batch add --name Spring-A --start 2025-04-01")
        return EXIT_OK
    rows = [
        [
            str(batch.get("name", "")),
            str(batch.get("start_date", "")),
            str(len(batch_trays(document, batch))),
        ]
        for batch in batches
    ]
    print(f"batches ({len(rows)})")
    print_lines(render_table(["BATCH", "START", "TRAYS"], rows, frozenset({2})))
    return EXIT_OK


# --------------------------------------------------------------------------- #
# tray commands
# --------------------------------------------------------------------------- #


def cmd_tray_add(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    batch = require_batch(document, args.batch)
    label = require_text(args.label, "tray label")
    count = parse_tray_count(args.count)
    existing = batch_trays(document, batch)
    if any(tray.get("group_label") == label for tray in existing):
        raise ValidationError(
            f'tray label group "{label}" already exists in batch "{batch["name"]}"'
        )
    known_labels = {tray.get("label") for tray in existing}
    created: list[str] = []
    for index in range(1, count + 1):
        tray_label = f"{label}-{index}"
        if tray_label in known_labels:
            raise ValidationError(
                f'tray "{tray_label}" already exists in batch "{batch["name"]}"'
            )
        created.append(tray_label)
    for index, tray_label in enumerate(created, start=1):
        document["trays"].append(
            {
                "id": new_id("tray"),
                "batch_id": batch["id"],
                "label": tray_label,
                "group_label": label,
                "count_index": index,
                "created_at": utc_now(),
            }
        )
    save_document(path, document)
    print(
        f'{palette.accent("added")} {len(created)} '
        f'{"tray" if len(created) == 1 else "trays"} to batch "{batch["name"]}": '
        f'{" ".join(created)}'
    )
    print(f"next: {PROG} yield add --batch \"{batch['name']}\" --tray {created[0]} --weight 120")
    return EXIT_OK


def cmd_tray_list(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    batch = require_batch(document, args.batch)
    trays = batch_trays(document, batch)
    if not trays:
        print(f'no trays in batch "{batch["name"]}" yet')
        print(
            f'next: {PROG} tray add --batch "{batch["name"]}" --label T1 --count 3'
        )
        return EXIT_OK
    rows = [
        [str(tray.get("label", "")), str(tray.get("group_label", "")), str(tray.get("count_index", ""))]
        for tray in trays
    ]
    print(f'trays in batch "{batch["name"]}" ({len(rows)})')
    print_lines(render_table(["TRAY", "GROUP", "INDEX"], rows, frozenset({2})))
    return EXIT_OK


# --------------------------------------------------------------------------- #
# yield commands
# --------------------------------------------------------------------------- #


def tray_weights(document: dict) -> dict:
    totals: dict = {}
    for record in document["yields"]:
        tray_id = record.get("tray_id")
        totals[tray_id] = totals.get(tray_id, 0.0) + float(record.get("weight_g") or 0.0)
    return totals


def cmd_yield_add(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    batch = require_batch(document, args.batch)
    tray = require_tray(document, batch, args.tray)
    weight = parse_weight(args.weight)
    document["yields"].append(
        {
            "id": new_id("yield"),
            "tray_id": tray["id"],
            "weight_g": weight,
            "recorded_at": utc_now(),
        }
    )
    save_document(path, document)
    print(
        f'{palette.accent("recorded")} {format_grams(weight)} against tray '
        f'{tray["label"]} in batch "{batch["name"]}"'
    )
    print(f"next: {PROG} yield report --batch \"{batch['name']}\"")
    return EXIT_OK


def cmd_yield_report(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    batch = require_batch(document, args.batch)
    trays = batch_trays(document, batch)
    if not trays:
        print(f'batch "{batch["name"]}" has no trays yet, so there is nothing to report')
        print(f'first step: {PROG} tray add --batch "{batch["name"]}" --label T1 --count 3')
        return EXIT_OK
    totals = tray_weights(document)
    rows = [[str(tray.get("label", "")), format_grams(totals.get(tray["id"], 0.0))] for tray in trays]
    total = sum(totals.get(tray["id"], 0.0) for tray in trays)
    average = total / len(trays)
    print(f'batch "{batch["name"]}" (start {batch.get("start_date", "")})')
    print_lines(render_table(["TRAY", "COCOON"], rows, frozenset({1})))
    print()
    print(f"total cocoon weight: {format_grams(total)}")
    print(
        f"average yield per tray: {format_grams(average)} "
        f"({format_grams(total)} over {len(trays)} trays)"
    )
    harvested = sum(1 for tray in trays if totals.get(tray["id"], 0.0) > 0)
    print(f"trays with a harvest: {harvested} of {len(trays)}")
    return EXIT_OK


# --------------------------------------------------------------------------- #
# climate commands
# --------------------------------------------------------------------------- #


def climate_out_of_range(temp_c: float, humidity_pct: float) -> bool:
    low_t, high_t = TEMPERATURE_RANGE_C
    low_h, high_h = HUMIDITY_RANGE_PCT
    return temp_c < low_t or temp_c > high_t or humidity_pct < low_h or humidity_pct > high_h


def warn_if_out_of_range(temp_c: float, humidity_pct: float, palette: Palette) -> None:
    if not climate_out_of_range(temp_c, humidity_pct):
        return
    low_t, high_t = TEMPERATURE_RANGE_C
    low_h, high_h = HUMIDITY_RANGE_PCT
    heading = palette.accent("warning:")
    print(
        f"{heading} temp {temp_c:.1f} C / humidity {humidity_pct:.1f} % is outside the "
        f"normal ranges (temperature {low_t:.0f}-{high_t:.0f} C, humidity "
        f"{low_h:.0f}-{high_h:.0f} %) - reading saved anyway"
    )


def cmd_climate_add(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    batch = require_batch(document, args.batch)
    temp_c = parse_number(args.temp, "temperature")
    humidity_pct = parse_number(args.humidity, "humidity")
    temperature_ok = TEMPERATURE_RANGE_C[0] <= temp_c <= TEMPERATURE_RANGE_C[1]
    humidity_ok = HUMIDITY_RANGE_PCT[0] <= humidity_pct <= HUMIDITY_RANGE_PCT[1]
    out_of_range = not (temperature_ok and humidity_ok)
    recorded_at = utc_now()
    note_text = (args.note or "").strip()
    if not note_text:
        raise ValidationError("note cannot be empty")
    document["climate"].append(
        {
            "id": new_id("climate"),
            "batch_id": batch["id"],
            "temp_c": temp_c,
            "humidity_pct": humidity_pct,
            "note": note_text,
            "out_of_range": out_of_range,
            "recorded_at": recorded_at,
        }
    )
    save_document(path, document)
    warn_if_out_of_range(temp_c, humidity_pct, palette)
    print(
        f'{palette.accent("recorded")} reading {temp_c:.1f} C / {humidity_pct:.1f} % '
        f'for batch "{batch["name"]}" at {recorded_at}'
    )
    print(f"next: {PROG} climate add --batch \"{batch['name']}\" --temp 24 --humidity 70 --note evening check")
    return EXIT_OK


def cmd_climate_list(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    batch = require_batch(document, args.batch)
    notes = [note for note in document["climate"] if note.get("batch_id") == batch["id"]]
    if not notes:
        print(f'no climate readings for batch "{batch["name"]}" yet')
        print(
            f'next: {PROG} climate add --batch "{batch["name"]}" '
            '--temp 24 --humidity 70 --note "morning check"'
        )
        return EXIT_OK
    # Newest first: sort by recorded_at, ties broken by insertion order (later wins).
    ordered = sorted(
        enumerate(notes), key=lambda pair: (pair[1].get("recorded_at", ""), pair[0]), reverse=True
    )
    rows = []
    for _, note in ordered:
        rows.append(
            [
                str(note.get("recorded_at", "")),
                f'{float(note.get("temp_c") or 0.0):.1f} C',
                f'{float(note.get("humidity_pct") or 0.0):.1f} %',
                str(note.get("note", "")),
                "out of range" if note.get("out_of_range") else "in range",
            ]
        )
    print(f'climate log for batch "{batch["name"]}" ({len(rows)} readings, newest first)')
    print_lines(
        render_table(
            ["RECORDED (UTC)", "TEMP", "HUMIDITY", "NOTE", "RANGE"],
            rows,
            frozenset({1, 2}),
        )
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
# auth command
# --------------------------------------------------------------------------- #


def cmd_auth_init(args: argparse.Namespace, document: dict, path: Path, palette: Palette) -> int:
    pin = (args.pin or "").strip()
    if not pin or not pin.isdigit():
        raise ValidationError("--pin must be one or more digits (for example --pin 4321)")
    salt = secrets.token_hex(16)
    already_set = bool((document.get("settings") or {}).get("pin_hash"))
    document["settings"] = {
        "pin_salt": salt,
        "pin_hash": hash_pin(salt, pin),
        "updated_at": utc_now(),
    }
    save_document(path, document)
    verb = "updated" if already_set else "set"
    print(f'{palette.accent("write gate is on")} - PIN {verb} for this store ({path})')
    print("write commands now require --pin; batch list, tray list, yield report and climate list stay open")
    return EXIT_OK


# --------------------------------------------------------------------------- #
# Command line surface
# --------------------------------------------------------------------------- #

EPILOG = f"""\
examples:
  {PROG} batch add --name Spring-A --start 2025-04-01
  {PROG} tray add --batch Spring-A --label T1 --count 3
  {PROG} yield add --batch Spring-A --tray T1-1 --weight 120
  {PROG} yield report --batch Spring-A
  {PROG} climate add --batch Spring-A --temp 24 --humidity 70 --note "morning check"
  {PROG} climate list --batch Spring-A
  {PROG} auth init --pin 4321

store: one pretty-printed JSON file, default ./{DEFAULT_DATA_PATH};
       --data PATH selects a different file for that invocation only.
{EXIT_CODE_HELP}
"""


class CommandParser(argparse.ArgumentParser):
    """Usage errors become one line plus a --help hint, exit code 2."""

    def error(self, message: str) -> None:  # type: ignore[override]
        print(f"error: {message} - run `{PROG} --help` for usage", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def build_parser() -> argparse.ArgumentParser:
    parser = CommandParser(
        prog=PROG,
        description=(
            "CocoonWeight - silkworm rearing batch tracker: "
            "trays, cocoon yield per tray and temperature/humidity notes."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"{PROG} {VERSION}")
    parser.add_argument(
        "--data",
        metavar="PATH",
        default=DEFAULT_DATA_PATH,
        help=f"JSON store file for this invocation (default ./{DEFAULT_DATA_PATH})",
    )
    parser.add_argument(
        "--pin",
        metavar="DIGITS",
        default=None,
        help="operator PIN, required by write commands once `auth init --pin` has run",
    )

    # Global flags are also accepted after the subcommand; SUPPRESS keeps the
    # top-level value when the subcommand copy is not used.
    common = CommandParser(add_help=False)
    common.add_argument(
        "--data",
        metavar="PATH",
        default=argparse.SUPPRESS,
        help=f"JSON store file for this invocation (default ./{DEFAULT_DATA_PATH})",
    )
    common.add_argument(
        "--pin",
        metavar="DIGITS",
        default=argparse.SUPPRESS,
        help="operator PIN, required by write commands once `auth init --pin` has run",
    )

    # `auth init --pin` owns the --pin flag, so it inherits --data only.
    data_only = CommandParser(add_help=False)
    data_only.add_argument(
        "--data",
        metavar="PATH",
        default=argparse.SUPPRESS,
        help=f"JSON store file for this invocation (default ./{DEFAULT_DATA_PATH})",
    )

    groups = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    batch = groups.add_parser(
        "batch", parents=[common], help="register and list rearing batches"
    )
    batch_actions = batch.add_subparsers(dest="action", metavar="ACTION", required=True)
    batch_add = batch_actions.add_parser(
        "add", parents=[common], help="create a batch: add --name <name> --start YYYY-MM-DD"
    )
    batch_add.add_argument("--name", required=True, help="batch name, unique in the store")
    batch_add.add_argument("--start", required=True, help="rearing start date, YYYY-MM-DD")
    batch_actions.add_parser("list", parents=[common], help="print every saved batch")

    tray = groups.add_parser("tray", parents=[common], help="register and list trays in a batch")
    tray_actions = tray.add_subparsers(dest="action", metavar="ACTION", required=True)
    tray_add = tray_actions.add_parser(
        "add",
        parents=[common],
        help="create trays: add --batch <name> --label <label> [--count N]",
    )
    tray_add.add_argument("--batch", required=True, help="batch name the trays belong to")
    tray_add.add_argument("--label", required=True, help="tray group label, expanded to <label>-1..N")
    tray_add.add_argument(
        "--count",
        default="1",
        help=f"how many trays in the group (1-{MAX_TRAYS_PER_GROUP}, default 1)",
    )
    tray_list = tray_actions.add_parser(
        "list", parents=[common], help="print the trays of one batch: list --batch <name>"
    )
    tray_list.add_argument("--batch", required=True, help="batch name")

    yield_cmd = groups.add_parser("yield", parents=[common], help="record cocoon weights and report")
    yield_actions = yield_cmd.add_subparsers(dest="action", metavar="ACTION", required=True)
    yield_add = yield_actions.add_parser(
        "add",
        parents=[common],
        help="record a harvest: add --batch <name> --tray <label> --weight <grams>",
    )
    yield_add.add_argument("--batch", required=True, help="batch name")
    yield_add.add_argument("--tray", required=True, help="generated tray label, for example T1-1")
    yield_add.add_argument("--weight", required=True, help="cocoon weight in grams (0 or more)")
    yield_report = yield_actions.add_parser(
        "report", parents=[common], help="totals and per-tray average: report --batch <name>"
    )
    yield_report.add_argument("--batch", required=True, help="batch name")

    climate = groups.add_parser(
        "climate", parents=[common], help="log and list temperature/humidity notes"
    )
    climate_actions = climate.add_subparsers(dest="action", metavar="ACTION", required=True)
    climate_add = climate_actions.add_parser(
        "add",
        parents=[common],
        help="log a reading: add --batch <name> --temp <c> --humidity <pct> --note <text>",
    )
    climate_add.add_argument("--batch", required=True, help="batch name")
    climate_add.add_argument("--temp", required=True, help="temperature in celsius")
    climate_add.add_argument("--humidity", required=True, help="relative humidity in percent")
    climate_add.add_argument("--note", required=True, help="free-text note, for example 'evening check'")
    climate_list = climate_actions.add_parser(
        "list", parents=[common], help="newest-first readings: list --batch <name>"
    )
    climate_list.add_argument("--batch", required=True, help="batch name")

    auth = groups.add_parser("auth", parents=[data_only], help="local operator PIN")
    auth_actions = auth.add_subparsers(dest="action", metavar="ACTION", required=True)
    auth_init = auth_actions.add_parser(
        "init", parents=[data_only], help="turn the write gate on: init --pin <digits>"
    )
    auth_init.add_argument(
        "--pin", dest="pin_value", metavar="DIGITS", required=True, help="digits only, never echoed"
    )

    return parser


HANDLERS = {
    ("batch", "add"): cmd_batch_add,
    ("batch", "list"): cmd_batch_list,
    ("tray", "add"): cmd_tray_add,
    ("tray", "list"): cmd_tray_list,
    ("yield", "add"): cmd_yield_add,
    ("yield", "report"): cmd_yield_report,
    ("climate", "add"): cmd_climate_add,
    ("climate", "list"): cmd_climate_list,
    ("auth", "init"): cmd_auth_init,
}

KNOWN_COMMANDS = ("batch", "tray", "yield", "climate", "auth")


def find_unknown_command(argv: list[str]) -> str | None:
    """The first bare token is the command; report it when it is not one of ours."""
    skip_next = False
    for token in argv:
        if skip_next:
            skip_next = False
            continue
        if token in ("--data", "--pin"):
            skip_next = True
            continue
        if token.startswith("-"):
            continue
        return None if token in KNOWN_COMMANDS else token
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    palette = Palette.for_stream(sys.stdout)

    if not argv:
        build_parser().print_help()
        return EXIT_OK

    unknown = find_unknown_command(argv)
    if unknown is not None:
        print(
            f'error: unknown command "{unknown}" - run `{PROG} --help` to list the commands',
            file=sys.stderr,
        )
        return EXIT_USAGE

    args = build_parser().parse_args(argv)
    if args.command == "auth":
        pin = getattr(args, "pin_value", None)
        if pin is not None:
            args.pin = pin

    handler = HANDLERS[(args.command, args.action)]
    path = resolve_data_path(args.data)

    try:
        document = load_document(path)
        if (args.command, args.action) in WRITE_ACTIONS:
            require_pin(document, getattr(args, "pin", None))
        return handler(args, document, path, palette)
    except CocoonError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        print("error: interrupted", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
