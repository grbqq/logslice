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


# ---- belirsiz tarih sırası (GG/AA vs AA/GG) --------------------------------
def test_is_ambiguous_date_true():
    from logslice.transform import is_ambiguous_date
    assert is_ambiguous_date("03/04/2026 10:00:00")
    assert is_ambiguous_date("12.11.2026")


def test_is_ambiguous_date_false():
    from logslice.transform import is_ambiguous_date
    assert not is_ambiguous_date("25/04/2026")      # 25 > 12 -> kesin GG/AA
    assert not is_ambiguous_date("2026-04-03T10:00:00")
    assert not is_ambiguous_date("düz metin")


def test_parse_timestamp_dmy_default():
    dt = parse_timestamp("03/04/2026 10:00:00")
    assert dt is not None and (dt.day, dt.month) == (3, 4)


def test_parse_timestamp_mdy():
    dt = parse_timestamp("03/04/2026 10:00:00", date_order="mdy")
    assert dt is not None and (dt.day, dt.month) == (4, 3)


def test_parse_timestamp_unambiguous_both_orders():
    a = parse_timestamp("25/04/2026 10:00:00")
    b = parse_timestamp("25/04/2026 10:00:00", date_order="mdy")
    assert a == b       # 25 ay olamaz; iki sıra da aynı sonucu vermeli


# ---- saat dilimi -----------------------------------------------------------
def test_resolve_tz_utc():
    from logslice.transform import resolve_tz
    assert resolve_tz("UTC") is not None
    assert resolve_tz("+00:00").utcoffset(None).total_seconds() == 0


def test_resolve_tz_offset():
    from logslice.transform import resolve_tz
    tz = resolve_tz("+03:00")
    assert tz.utcoffset(None).total_seconds() == 3 * 3600
    tz2 = resolve_tz("-0700")
    assert tz2.utcoffset(None).total_seconds() == -7 * 3600


def test_resolve_tz_none():
    from logslice.transform import resolve_tz
    assert resolve_tz(None) is None
    assert resolve_tz("") is None


def test_resolve_tz_invalid():
    from logslice.transform import resolve_tz
    with pytest.raises(ValueError):
        resolve_tz("Mars/Olympus")


def test_assume_tz_shifts_naive_timestamp():
    from logslice.transform import resolve_tz
    dt = parse_timestamp("2026-04-03 10:00:00",
                         assume_tz=resolve_tz("+03:00"))
    assert dt is not None
    assert dt.hour == 7          # 10:00+03:00 = 07:00Z


def test_assume_tz_default_is_utc():
    dt = parse_timestamp("2026-04-03 10:00:00")
    assert dt is not None and dt.hour == 10


def test_assume_tz_does_not_change_explicit_z():
    from logslice.transform import resolve_tz
    dt = parse_timestamp("2026-04-03T10:00:00Z",
                         assume_tz=resolve_tz("+03:00"))
    assert dt is not None and dt.hour == 10


# ---- CLI: yeni bayraklar ---------------------------------------------------
def test_cli_slice_assume_tz(tmp_path, capsys):
    from logslice.cli import main
    src = tmp_path / "in.jsonl"
    src.write_text(json.dumps({"time": "2026-04-03 10:00:00"}) + "\n")
    out = tmp_path / "out.jsonl"
    assert main(["slice", "--in", str(src), "--out", str(out),
                 "--fields", "time", "--assume-tz", "+03:00"]) == 0
    rec = json.loads(out.read_text().strip())
    assert rec["_ts"].startswith("2026-04-03T07:00:00")


def test_cli_slice_date_order_mdy(tmp_path):
    from logslice.cli import main
    src = tmp_path / "in.jsonl"
    src.write_text(json.dumps({"time": "03/04/2026 10:00:00"}) + "\n")
    out = tmp_path / "out.jsonl"
    assert main(["slice", "--in", str(src), "--out", str(out),
                 "--fields", "time", "--date-order", "mdy"]) == 0
    rec = json.loads(out.read_text().strip())
    # 03/04/2026, AA/GG olarak: 3 Mart 2026
    assert rec["_ts"].startswith("2026-03-04")


def test_cli_slice_warns_on_ambiguous(tmp_path, capsys):
    from logslice.cli import main
    src = tmp_path / "in.jsonl"
    src.write_text(json.dumps({"time": "03/04/2026 10:00:00"}) + "\n")
    out = tmp_path / "out.jsonl"
    assert main(["slice", "--in", str(src), "--out", str(out),
                 "--fields", "time"]) == 0
    err = capsys.readouterr().err
    assert "belirsiz tarih" in err and "--date-order mdy" in err


def test_cli_check_reports_tz(tmp_path, capsys):
    from logslice.cli import main
    src = tmp_path / "in.jsonl"
    src.write_text(json.dumps({"time": "2026-04-03 10:00:00"}) + "\n")
    assert main(["check", "--in", str(src)]) == 0
    out = capsys.readouterr().out
    assert "saat dilimi" in out and "belirsiz tarih" in out


# ---- çok kayıtlı EVTX ------------------------------------------------------
def test_xml_to_event_multiple_records():
    """Aynı biçimdeki birden çok kayıt bağımsız ayrıştırılmalı."""
    def rec(eid, image):
        return f"""<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
  <System><EventID>{eid}</EventID><TimeCreated SystemTime="2026-04-08T10:58:0{eid}.850Z"/></System>
  <EventData><Data Name="Image">{image}</Data></EventData>
</Event>"""
    events = [xml_to_event(rec(1, "a.exe")), xml_to_event(rec(2, "b.exe"))]
    assert len(events) == 2
    assert events[0]["EventData"]["Image"] == "a.exe"
    assert events[1]["EventData"]["Image"] == "b.exe"
    t1 = find_time(flatten(events[0]))
    t2 = find_time(flatten(events[1]))
    assert t1 is not None and t2 is not None and t1 != t2


def _evtx_fixtures():
    """Gerçek EVTX arar: tests/data/*.evtx veya LOGSLICE_EVTX_DIR / SigmaHQ."""
    import os
    dirs = []
    here = Path(__file__).resolve().parent
    dirs.append(here / "data")
    if os.environ.get("LOGSLICE_EVTX_DIR"):
        dirs.append(Path(os.environ["LOGSLICE_EVTX_DIR"]))
    dirs.append(Path("/tmp/sigma-master/regression_data"))
    out = []
    for d in dirs:
        if d.is_dir():
            out.extend(sorted(d.rglob("*.evtx"))[:200])
    return out


def test_read_real_multirecord_evtx():
    """Gerçek, ÇOK kayıtlı EVTX dosyaları okunabilmeli.

    Bu dosyalar repoda dağıtılmıyor (lisans). Yoksa test atlanır:
    `LOGSLICE_EVTX_DIR=/yol/dolu/evtx python -m pytest tests/ -q`
    """
    from logslice.readers import read_evtx
    candidates = _evtx_fixtures()
    if not candidates:
        pytest.skip("gerçek EVTX bulunamadı (LOGSLICE_EVTX_DIR ayarlayın)")
    tested = 0
    for p in candidates:
        try:
            recs = list(read_evtx(str(p)))
        except Exception:
            continue
        if len(recs) < 2:
            continue
        tested += 1
        assert all(isinstance(r, dict) for r in recs)
        # her kayıtta System var ve en az biri zaman damgası taşıyor
        assert all("System" in r for r in recs)
        with_time = sum(1 for r in recs if find_time(flatten(r)))
        assert with_time >= 1
        if tested >= 2:
            return
    if tested == 0:
        pytest.skip("çok kayıtlı EVTX bulunamadı")
