"""Tests for CocoonWeight, driven through the real command line.

Every test runs `python3 cocoonweight.py ...` in a subprocess against a throwaway
store, so exit codes, stdout/stderr and the JSON file on disk are all asserted the
way a user (or a script) would see them. No network, no fixtures from outside.
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLI = ROOT / "cocoonweight.py"
ISO_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

sys.path.insert(0, str(ROOT))
import cocoonweight  # noqa: E402  (path set above, import order is deliberate)


def run_cli(*args: str, cwd: pathlib.Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        cwd=str(cwd or ROOT),
        check=False,
    )


@pytest.fixture()
def store(tmp_path: pathlib.Path) -> str:
    return str(tmp_path / "cocoonweight_test.json")


@pytest.fixture()
def batch_a(store: str) -> str:
    result = run_cli("--data", store, "batch", "add", "--name", "Batch-A", "--start", "2025-04-01")
    assert result.returncode == 0, result.stderr
    return store


def read_store(path: str) -> dict:
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- #
# F1 - batch and tray registration
# --------------------------------------------------------------------------- #


def test_batch_add_writes_only_the_selected_store(tmp_path: pathlib.Path, store: str) -> None:
    result = run_cli("--data", store, "batch", "add", "--name", "Batch-A", "--start", "2025-04-01", cwd=tmp_path)

    assert result.returncode == 0
    assert "Batch-A" in result.stdout and "2025-04-01" in result.stdout
    document = read_store(store)
    assert [batch["name"] for batch in document["batches"]] == ["Batch-A"]
    assert document["batches"][0]["start_date"] == "2025-04-01"
    assert not (tmp_path / "cocoonweight_data.json").exists()


def test_batch_list_shows_name_and_start_date(batch_a: str) -> None:
    result = run_cli("--data", batch_a, "batch", "list")

    assert result.returncode == 0
    assert "Batch-A" in result.stdout
    assert "2025-04-01" in result.stdout


def test_duplicate_batch_name_is_rejected_and_not_written(batch_a: str) -> None:
    before = pathlib.Path(batch_a).read_text(encoding="utf-8")
    result = run_cli("--data", batch_a, "batch", "add", "--name", "Batch-A", "--start", "2025-04-05")

    assert result.returncode == 1
    assert "already exists" in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert pathlib.Path(batch_a).read_text(encoding="utf-8") == before
    assert [b["name"] for b in read_store(batch_a)["batches"]] == ["Batch-A"]


@pytest.mark.parametrize("start", ["01/04/2025", "2025-13-01", "20250401", ""])
def test_malformed_start_date_is_rejected(store: str, start: str) -> None:
    result = run_cli("--data", store, "batch", "add", "--name", "Batch-B", "--start", start)

    assert result.returncode == 1
    assert "YYYY-MM-DD" in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert not pathlib.Path(store).exists()


def test_missing_store_reads_as_empty_not_an_error(store: str) -> None:
    result = run_cli("--data", store, "batch", "list")

    assert result.returncode == 0
    assert "no batches yet" in result.stdout
    assert not pathlib.Path(store).exists()


def test_corrupt_store_reports_one_line_and_is_left_untouched(tmp_path: pathlib.Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")

    result = run_cli("--data", str(bad), "batch", "list")

    assert result.returncode == 1
    assert "cannot be read" in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert bad.read_text(encoding="utf-8") == "{not json"


def test_tray_add_expands_count_into_individual_trays(batch_a: str) -> None:
    result = run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", "3")

    assert result.returncode == 0
    for label in ("T1-1", "T1-2", "T1-3"):
        assert label in result.stdout
    listing = run_cli("--data", batch_a, "tray", "list", "--batch", "Batch-A")
    assert listing.returncode == 0
    assert [tray["label"] for tray in read_store(batch_a)["trays"]] == ["T1-1", "T1-2", "T1-3"]


def test_tray_add_without_count_creates_one_tray(batch_a: str) -> None:
    result = run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1")

    assert result.returncode == 0
    assert [tray["label"] for tray in read_store(batch_a)["trays"]] == ["T1-1"]


@pytest.mark.parametrize("count", ["0", "-2", "abc", "2.5"])
def test_invalid_tray_count_is_rejected(batch_a: str, count: str) -> None:
    result = run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", count)

    assert result.returncode == 1
    assert "positive whole number" in result.stderr
    assert read_store(batch_a)["trays"] == []


def test_repeated_label_group_is_rejected(batch_a: str) -> None:
    run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", "2")
    result = run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", "1")

    assert result.returncode == 1
    assert "already exists" in result.stderr
    assert len(read_store(batch_a)["trays"]) == 2


def test_first_tray_add_without_any_batch_invites_batch_add(store: str) -> None:
    result = run_cli("--data", store, "tray", "add", "--batch", "Nope", "--label", "T1", "--count", "1")

    assert result.returncode == 1
    assert "no batches yet" in result.stderr
    assert "batch add" in result.stderr
    assert not pathlib.Path(store).exists()


def test_unknown_batch_is_rejected(batch_a: str) -> None:
    result = run_cli("--data", batch_a, "tray", "add", "--batch", "Nope", "--label", "T1", "--count", "1")

    assert result.returncode == 1
    assert "Nope" in result.stderr
    assert read_store(batch_a)["trays"] == []


def test_label_with_a_line_break_is_rejected(batch_a: str) -> None:
    result = run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1\nT2", "--count", "1")

    assert result.returncode == 1
    assert "line breaks" in result.stderr
    assert read_store(batch_a)["trays"] == []


# --------------------------------------------------------------------------- #
# F2 - cocoon yield per tray and the batch report
# --------------------------------------------------------------------------- #


def _batch_with_three_trays(store: str) -> str:
    assert run_cli("--data", store, "batch", "add", "--name", "Batch-A", "--start", "2025-04-01").returncode == 0
    assert run_cli("--data", store, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", "3").returncode == 0
    return store


def test_yield_add_confirms_the_recorded_grams(store: str) -> None:
    _batch_with_three_trays(store)
    result = run_cli("--data", store, "yield", "add", "--batch", "Batch-A", "--tray", "T1-1", "--weight", "120")

    assert result.returncode == 0
    assert "120.0 g" in result.stdout
    assert "T1-1" in result.stdout
    record = read_store(store)["yields"][0]
    assert record["weight_g"] == 120.0
    assert ISO_STAMP.match(record["recorded_at"])


@pytest.mark.parametrize("weight", ["abc", "-5", "nan"])
def test_bad_weight_is_rejected_and_not_written(store: str, weight: str) -> None:
    _batch_with_three_trays(store)
    result = run_cli("--data", store, "yield", "add", "--batch", "Batch-A", "--tray", "T1-1", "--weight", weight)

    assert result.returncode == 1
    assert "weight" in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert read_store(store)["yields"] == []


def test_unknown_tray_label_is_rejected(store: str) -> None:
    _batch_with_three_trays(store)
    result = run_cli("--data", store, "yield", "add", "--batch", "Batch-A", "--tray", "TX-9", "--weight", "100")

    assert result.returncode == 1
    assert "TX-9" in result.stderr
    assert read_store(store)["yields"] == []


def test_yield_report_sums_per_tray_and_divides_by_every_tray(store: str) -> None:
    _batch_with_three_trays(store)
    for tray, weight in (("T1-1", "100"), ("T1-1", "50"), ("T1-2", "150")):
        assert run_cli("--data", store, "yield", "add", "--batch", "Batch-A", "--tray", tray, "--weight", weight).returncode == 0

    result = run_cli("--data", store, "yield", "report", "--batch", "Batch-A")

    assert result.returncode == 0
    lines = result.stdout.splitlines()
    assert any("T1-1" in line and "150.0 g" in line for line in lines)
    assert any("T1-2" in line and "150.0 g" in line for line in lines)
    assert any("T1-3" in line and "0.0 g" in line for line in lines)
    assert "total cocoon weight: 300.0 g" in result.stdout
    assert "average yield per tray: 100.0 g (300.0 g over 3 trays)" in result.stdout


def test_yield_report_without_trays_invites_tray_add(batch_a: str) -> None:
    result = run_cli("--data", batch_a, "yield", "report", "--batch", "Batch-A")

    assert result.returncode == 0
    assert "no trays" in result.stdout
    assert "tray add" in result.stdout


# --------------------------------------------------------------------------- #
# F3 - temperature and humidity notes
# --------------------------------------------------------------------------- #


def test_out_of_range_climate_warns_but_is_still_saved(batch_a: str) -> None:
    result = run_cli(
        "--data", batch_a, "climate", "add",
        "--batch", "Batch-A", "--temp", "55", "--humidity", "12", "--note", "heat spike",
    )

    assert result.returncode == 0
    assert "warning" in result.stdout
    assert "20-30 C" in result.stdout
    assert "60-90 %" in result.stdout
    note = read_store(batch_a)["climate"][0]
    assert note["temp_c"] == 55.0 and note["humidity_pct"] == 12.0
    assert note["out_of_range"] is True
    assert ISO_STAMP.match(note["recorded_at"])

    listing = run_cli("--data", batch_a, "climate", "list", "--batch", "Batch-A")
    assert "55.0 C" in listing.stdout and "12.0 %" in listing.stdout


def test_in_range_climate_has_no_warning(batch_a: str) -> None:
    result = run_cli(
        "--data", batch_a, "climate", "add",
        "--batch", "Batch-A", "--temp", "24", "--humidity", "70", "--note", "morning check",
    )

    assert result.returncode == 0
    assert "warning" not in result.stdout
    assert read_store(batch_a)["climate"][0]["out_of_range"] is False


@pytest.mark.parametrize("field,value", [("--temp", "warm"), ("--humidity", "damp")])
def test_non_numeric_climate_is_rejected(batch_a: str, field: str, value: str) -> None:
    args = ["--data", batch_a, "climate", "add", "--batch", "Batch-A", "--temp", "24", "--humidity", "70", "--note", "test"]
    args[args.index(field) + 1] = value

    result = run_cli(*args)

    assert result.returncode == 1
    expected_field = "temperature" if field == "--temp" else "humidity"
    assert f"{expected_field} must be a number" in result.stderr
    assert read_store(batch_a)["climate"] == []


def test_climate_list_is_newest_first_with_timestamps(batch_a: str) -> None:
    first = run_cli("--data", batch_a, "climate", "add", "--batch", "Batch-A", "--temp", "22", "--humidity", "65", "--note", "first reading")
    second = run_cli("--data", batch_a, "climate", "add", "--batch", "Batch-A", "--temp", "25", "--humidity", "71", "--note", "evening")
    assert first.returncode == 0 and second.returncode == 0

    listing = run_cli("--data", batch_a, "climate", "list", "--batch", "Batch-A")

    assert listing.returncode == 0
    lines = [line for line in listing.stdout.splitlines() if ISO_STAMP.search(line)]
    assert len(lines) == 2
    assert "evening" in lines[0]
    assert "first reading" in lines[1]


def test_climate_list_empty_invites_climate_add(batch_a: str) -> None:
    result = run_cli("--data", batch_a, "climate", "list", "--batch", "Batch-A")

    assert result.returncode == 0
    assert "no climate readings" in result.stdout
    assert "climate add" in result.stdout


# --------------------------------------------------------------------------- #
# F4 - single-file JSON persistence and --data
# --------------------------------------------------------------------------- #


def test_store_is_pretty_printed_json(batch_a: str) -> None:
    text = pathlib.Path(batch_a).read_text(encoding="utf-8")

    assert text.startswith("{\n  ")
    assert text.endswith("\n")
    assert set(read_store(batch_a)) >= {"settings", "batches", "trays", "yields", "climate"}


def test_data_flag_is_accepted_after_the_subcommand(tmp_path: pathlib.Path) -> None:
    first = tmp_path / "one.json"
    second = tmp_path / "two.json"

    assert run_cli("batch", "add", "--name", "Batch-A", "--start", "2025-04-01", "--data", str(first)).returncode == 0
    assert run_cli("--data", str(second), "batch", "add", "--name", "Batch-B", "--start", "2025-04-02").returncode == 0

    assert [b["name"] for b in read_store(str(first))["batches"]] == ["Batch-A"]
    assert [b["name"] for b in read_store(str(second))["batches"]] == ["Batch-B"]


def test_failed_validation_leaves_the_store_byte_identical(batch_a: str) -> None:
    before = pathlib.Path(batch_a).read_text(encoding="utf-8")

    assert run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", "0").returncode == 1
    assert run_cli("--data", batch_a, "yield", "add", "--batch", "Batch-A", "--tray", "T1-1", "--weight", "x").returncode == 1
    assert run_cli("--data", batch_a, "climate", "add", "--batch", "Batch-A", "--temp", "x", "--humidity", "1", "--note", "n").returncode == 1

    assert pathlib.Path(batch_a).read_text(encoding="utf-8") == before


# --------------------------------------------------------------------------- #
# F5 - local operator PIN gate
# --------------------------------------------------------------------------- #


def test_pin_init_stores_a_hash_and_never_echoes_the_pin(batch_a: str) -> None:
    result = run_cli("--data", batch_a, "auth", "init", "--pin", "4321")

    assert result.returncode == 0
    assert "write gate is on" in result.stdout
    assert "4321" not in result.stdout and "4321" not in result.stderr
    settings = read_store(batch_a)["settings"]
    assert settings["pin_hash"] and settings["pin_hash"] != "4321"
    assert len(settings["pin_hash"]) == 64
    assert settings["pin_salt"]
    assert "4321" not in pathlib.Path(batch_a).read_text(encoding="utf-8")


def test_pin_is_required_for_writes(batch_a: str) -> None:
    run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", "3")
    run_cli("--data", batch_a, "auth", "init", "--pin", "4321")

    missing = run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T9", "--count", "1")
    wrong = run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T9", "--count", "1", "--pin", "0000")

    assert missing.returncode == 1 and wrong.returncode == 1
    assert missing.stderr == wrong.stderr
    assert "pin" in missing.stderr.lower()
    assert [tray["label"] for tray in read_store(batch_a)["trays"]] == ["T1-1", "T1-2", "T1-3"]


def test_correct_pin_allows_the_write(batch_a: str) -> None:
    run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", "3")
    run_cli("--data", batch_a, "auth", "init", "--pin", "4321")

    result = run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T9", "--count", "1", "--pin", "4321")

    assert result.returncode == 0
    assert "T9-1" in run_cli("--data", batch_a, "tray", "list", "--batch", "Batch-A").stdout


def test_read_commands_stay_open_when_a_pin_is_set(batch_a: str) -> None:
    run_cli("--data", batch_a, "tray", "add", "--batch", "Batch-A", "--label", "T1", "--count", "2")
    run_cli("--data", batch_a, "yield", "add", "--batch", "Batch-A", "--tray", "T1-1", "--weight", "90")
    run_cli("--data", batch_a, "auth", "init", "--pin", "4321")

    for args in (("batch", "list"), ("tray", "list", "--batch", "Batch-A"),
                 ("yield", "report", "--batch", "Batch-A"), ("climate", "list", "--batch", "Batch-A")):
        result = run_cli("--data", batch_a, *args)
        assert result.returncode == 0, (args, result.stderr)
        assert result.stdout.strip()


# --------------------------------------------------------------------------- #
# T5 - help, exit codes, demo transcript
# --------------------------------------------------------------------------- #


def test_help_lists_every_command_and_the_global_flags() -> None:
    result = run_cli("--help")

    assert result.returncode == 0
    for command in ("batch", "tray", "yield", "climate", "auth"):
        assert command in result.stdout
    assert "--data" in result.stdout
    assert "--pin" in result.stdout
    assert "exit codes" in result.stdout


@pytest.mark.parametrize("args", [("batch", "-h"), ("tray", "add", "-h"), ("climate", "add", "-h")])
def test_per_command_help_works(args: tuple[str, ...]) -> None:
    result = run_cli(*args)

    assert result.returncode == 0
    assert "usage:" in result.stdout


def test_unknown_command_exits_2_with_one_line_and_a_help_hint() -> None:
    result = run_cli("frobnicate")

    assert result.returncode == 2
    assert len(result.stderr.strip().splitlines()) == 1
    assert "--help" in result.stderr


def test_usage_error_exits_2() -> None:
    result = run_cli("batch", "add", "--name", "Only-A-Name")

    assert result.returncode == 2
    assert "--help" in result.stderr


def test_version_flag() -> None:
    result = run_cli("--version")

    assert result.returncode == 0
    assert cocoonweight.VERSION in result.stdout


def test_demo_script_runs_end_to_end(tmp_path: pathlib.Path) -> None:
    script = ROOT / "demo.sh"
    result = subprocess.run(
        ["bash", str(script)], capture_output=True, text=True, cwd=str(ROOT), check=False
    )

    assert result.returncode == 0, result.stderr
    assert "DEMO OK" in result.stdout
    transcript = ROOT / "demo_output.txt"
    assert transcript.exists()
    text = transcript.read_text(encoding="utf-8")
    assert "DEMO OK" in text
    assert "total cocoon weight" in text
    assert "average yield per tray" in text
    assert "climate log for batch" in text
    assert "write gate is on" in text


# --------------------------------------------------------------------------- #
# Unit level: the parsing primitives the CLI relies on
# --------------------------------------------------------------------------- #


def test_parse_tray_count_accepts_positive_integers() -> None:
    assert cocoonweight.parse_tray_count("3") == 3
    assert cocoonweight.parse_tray_count("1") == 1


@pytest.mark.parametrize("raw", ["0", "-1", "abc", "1.5", ""])
def test_parse_tray_count_rejects_everything_else(raw: str) -> None:
    with pytest.raises(cocoonweight.ValidationError):
        cocoonweight.parse_tray_count(raw)


def test_parse_weight_rejects_negative_and_non_finite() -> None:
    assert cocoonweight.parse_weight("0") == 0.0
    for raw in ("-0.1", "nan", "inf", "x"):
        with pytest.raises(cocoonweight.ValidationError):
            cocoonweight.parse_weight(raw)


def test_average_counts_trays_without_a_harvest() -> None:
    document = cocoonweight.empty_document()
    document["batches"].append({"id": "b1", "name": "Batch-A", "start_date": "2025-04-01"})
    for index, tray_label in enumerate(("T1-1", "T1-2", "T1-3"), start=1):
        document["trays"].append({"id": f"t{index}", "batch_id": "b1", "label": tray_label})
    document["yields"].append({"id": "y1", "tray_id": "t1", "weight_g": 300.0})

    totals = cocoonweight.tray_weights(document)
    total = sum(totals.get(tray["id"], 0.0) for tray in document["trays"])

    assert total == 300.0
    assert total / len(document["trays"]) == 100.0
