# logslice

**Turn raw logs and Windows EVTX into clean JSONL/CSV — pick the fields you need, normalise timestamps, and never guess a date again.**

[![CI](https://github.com/grbqq/logslice/actions/workflows/ci.yml/badge.svg)](https://github.com/grbqq/logslice/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%20%7C%203.11%20%7C%203.12-blue.svg)](pyproject.toml)

Türkçe: [README.tr.md](README.tr.md)

## Why?

You have an EVTX file, a pile of JSONL, or a log dump. You want five fields out of
it and you want to load them into Wazuh, Elastic or Splunk. What you do not want:

- writing an `xml.etree` script for the fifth time, because EVTX is XML in a
  binary wrapper;
- discovering halfway through an investigation that `03/04/2026` was parsed as
  April 3rd while your teammate read it as March 4th;
- silently shifting timestamps by three hours because the log had no timezone
  and your parser assumed UTC.

`logslice` is a small, dependency-free CLI that does exactly that job.

### Before / after

| Without logslice | With logslice |
|---|---|
| 40-line Python script per log format | `logslice slice --in events.evtx --fields Image,CommandLine` |
| `03/04/2026` silently means one thing | `uyarı: 1 kayıtta belirsiz tarih (GG/AA vs AA/GG) …` |
| Naive timestamps silently treated as UTC | `--assume-tz +03:00` documented and explicit |

## Quick start

```bash
pip install .
logslice check --in events.evtx
logslice slice --in events.evtx --fields Image,CommandLine --format jsonl
```

`python -m logslice.cli ...` keeps working exactly the same.

## What it does

```bash
# which fields does this input have?
logslice fields --in events.evtx --top 15

# input health + ambiguity report
logslice check --in events.evtx

# pick fields, write JSONL (stdout by default)
logslice slice --in events.evtx --fields Image,CommandLine,User

# CSV to a file, capped
logslice slice --in events.jsonl --fields Image,CommandLine \
    --format csv --out selected.csv --limit 1000
```

### Real output (real Windows EVTX, 7 records)

`logslice check` on an actual Sysmon file-event sample:

```
kayıt       : 7
ayrıştırma h: 0
zamanı olan : 7 (100.0%)
belirsiz tarih: 0
saat dilimi : UTC (saat dilimi yoksa)
```

`logslice slice --fields Image,TargetFilename,EventID`:

```json
{"_ts": "2026-04-08T10:58:04.850+00:00", "Image": "C:\\Users\\xodih\\Downloads\\nxc-windows-latest\\nxc.exe", "TargetFilename": "C:\\Users\\xodih\\AppData\\Local\\Temp\\_MEI121842\\nxc\\data\\keepass_trigger_module\\RestartKeePass.ps1", "EventID": "11"}
```

A second real sample (6 records) produced:

```
kayıt       : 6
ayrıştırma h: 0
zamanı olan : 6 (100.0%)
belirsiz tarih: 5 (DMY yorumlandı)
```

Five of six real records had ambiguous numeric dates — the warning is not
theoretical.

## Date ambiguity: `--date-order dmy|mdy`

`03/04/2026` is April 3rd in most of Europe and March 4th in the US. Windows
event logs use ISO 8601, but third-party logs frequently do not.

- Default is **`dmy`** (day first), matching the previous behaviour.
- `--date-order mdy` switches to month-first.
- Ambiguous records are counted and reported on stderr:

```
uyarı: 1 kayıtta belirsiz tarih (GG/AA vs AA/GG); GG/AA varsayıldı.
       Farklıysa --date-order mdy kullanın.
```

A date like `25/04/2026` is unambiguous (25 cannot be a month) and is parsed
identically under both orders.

## Timezones: `--assume-tz`

Timestamps without an explicit offset are naive. `logslice` labels them with
`--assume-tz` and converts to UTC.

| Flag | Effect |
|---|---|
| *(default)* | naive timestamps are treated as **UTC** |
| `--assume-tz UTC` | same as default, explicit |
| `--assume-tz +03:00` | `10:00` becomes `07:00Z` |
| `--assume-tz Europe/Istanbul` | IANA zone via `zoneinfo` |

Timestamps that already carry `Z` or an offset are **never** shifted by
`--assume-tz`.

Every record gets a `_ts` field (UTC, ISO 8601). Recognised inputs:
`UtcTime`, `SystemTime`, `TimeCreated`, `timestamp`, `ts`, `time`,
`@timestamp`; ISO 8601 (with `Z`), epoch seconds/milliseconds,
`YYYY-MM-DD HH:MM:SS`, `DD/MM/YYYY`, `MM/DD/YYYY` (with `--date-order mdy`).

## Supported inputs

| Extension | Format |
|---|---|
| `.evtx` | Windows event log (needs `python-evtx`) |
| `.jsonl`, `.ndjson`, `.log`, `.txt` | one JSON object per line |
| `.json` | single object or array of objects |

Field paths are flattened with dots, and a short name matches the last path
segment:

```json
{"a": {"b": 1}}  →  {"a.b": 1}
```

So `EventData.Image` and `Image` both work.

## Tests

```bash
python -m pytest tests/ -q          # 30 passed, 1 skipped
```

The skipped test needs real EVTX files, which are **not redistributed** in this
repository (they come from third-party corpora under their own licences). Point
it at a directory of real logs to enable it:

```bash
LOGSLICE_EVTX_DIR=/path/to/sigma/regression_data python -m pytest tests/ -q
# 31 passed
```

With fixtures present, the suite verifies **multiple real, multi-record EVTX
files**: every record parses, `System` is present, and at least one timestamp is
extracted per file. The 7-record and 6-record samples quoted above came from
that run.

Everything else is covered by self-contained tests: flattening, field lookup,
timestamp formats, epoch seconds/ms, date order, timezone resolution, ambiguous
date detection, multi-record XML parsing, and the CLI flags.

## Limitations

- **EVTX needs `python-evtx`.** Without it, `.evtx` input cannot be read
  (stdlib alone cannot parse the binary format). JSONL/CSV paths stay
  dependency-free.
- **Corrupted EVTX records are skipped silently** to keep a malformed record from
  aborting the whole file. `check` reports only parse errors at the record level
  it can see; it does not verify the file container.
- **No streaming for huge CSV output** — rows are accumulated before writing, so
  very large inputs use memory proportional to the output.
- **Date heuristics are heuristics.** `--date-order` covers the common
  `DD/MM` vs `MM/DD` conflict; exotic formats (e.g. two-digit years, locale
  month names) are not parsed at all and yield `_ts: null`.
- `--assume-tz` applies to *all* naive timestamps in the file. Mixed-timezone
  inputs need pre-splitting.
- Enrichment beyond time normalisation (GeoIP, user resolution, ECS mapping) is
  out of scope.

## License

MIT
