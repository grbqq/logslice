"""logslice testleri."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from logslice.readers import read_json_lines, xml_to_event
from logslice.transform import extract, find_time, flatten, get_path, parse_timestamp


# ---- düzleştirme -----------------------------------------------------------
def test_flatten_nested():
    assert flatten({"a": {"b": 1}, "c": 2}) == {"a.b": 1, "c": 2}


def test_flatten_list_of_dicts():
    out = flatten({"xs": [{"k": 1}, {"k": 2}]})
    assert out["xs.0.k"] == 1
    assert out["xs.1.k"] == 2


def test_get_path_tail_match():
    flat = {"EventData.CommandLine": "ls -la"}
    assert get_path(flat, "CommandLine") == "ls -la"
    assert get_path(flat, "yok") is None


# ---- zaman -----------------------------------------------------------------
def test_parse_timestamp_iso_z():
    dt = parse_timestamp("2026-11-29T01:20:00Z")
    assert dt is not None and dt.year == 2026 and dt.hour == 1


def test_parse_timestamp_epoch():
    dt = parse_timestamp(1700000000)
    assert dt is not None and dt.tzinfo is not None


def test_parse_timestamp_epoch_ms():
    dt = parse_timestamp(1700000000000)
    assert dt is not None and dt.year >= 2023


def test_parse_timestamp_invalid():
    assert parse_timestamp("bu bir tarih değil") is None
    assert parse_timestamp(None) is None


def test_find_time_falls_back_to_any_time_key():
    flat = {"System.TimeCreated": {"@attributes": {"SystemTime": "2026-11-29T00:00:00Z"}}}
    assert find_time(flatten(flat)) is not None


# ---- EVTX XML --------------------------------------------------------------
def test_xml_to_event():
    xml = (
        '<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">'
        '<System><EventID>1</EventID>'
        '<TimeCreated SystemTime="2026-11-29 01:20:00"/>'
        '<Channel>Sysmon</Channel></System>'
        '<EventData><Data Name="Image">C:\\x.exe</Data>'
        '<Data Name="CommandLine">x -y</Data></EventData></Event>'
    )
    ev = xml_to_event(xml)
    assert ev["System"]["EventID"] == "1"
    assert ev["EventData"]["Image"] == "C:\\x.exe"


# ---- çıkarma ---------------------------------------------------------------
def test_extract_fields():
    rec = {"Event": {"System": {"EventID": 1},
                     "EventData": {"Image": "C:\\a.exe", "CommandLine": "a"}}}
    out = extract(rec, ["Image", "EventID"])
    assert out["Image"] == "C:\\a.exe"
    assert out["EventID"] == 1


def test_read_json_lines(tmp_path):
    p = tmp_path / "x.jsonl"
    p.write_text('{"a":1}\n\n{"a":2}\nbozuk\n', encoding="utf-8")
    rows = list(read_json_lines(str(p)))
    assert len(rows) == 3
    assert rows[0]["a"] == 1
    assert rows[2].get("_parse_error") == "json"


# ---- CLI -------------------------------------------------------------------
def test_cli_slice_jsonl(tmp_path):
    src = tmp_path / "in.jsonl"
    src.write_text(
        '{"timestamp":"2026-11-29T01:00:00Z","Image":"/bin/ls","CommandLine":"ls"}\n',
        encoding="utf-8")
    out = tmp_path / "out.jsonl"
    from logslice.cli import main
    code = main(["slice", "--in", str(src), "--fields", "Image,CommandLine",
                 "--out", str(out)])
    assert code == 0
    row = json.loads(out.read_text().strip())
    assert row["Image"] == "/bin/ls"
    assert row["_ts"].startswith("2026-11-29")


def test_cli_fields(tmp_path, capsys):
    src = tmp_path / "in.jsonl"
    src.write_text('{"a":1,"b":{"c":2}}\n', encoding="utf-8")
    from logslice.cli import main
    assert main(["fields", "--in", str(src)]) == 0
    captured = capsys.readouterr().out
    assert "b.c" in captured
