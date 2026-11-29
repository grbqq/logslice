"""logslice komut satırı.

Örnek:
    logslice slice --in olay.jsonl --fields Image,CommandLine,Username
    logslice slice --in olay.evtx --fields Image,CommandLine --format csv --out olay.csv
    logslice fields --in olay.jsonl          # hangi alanlar var?
    logslice check --in olay.jsonl           # sağlık raporu
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

from .readers import read_any
from .transform import (
    extract,
    find_time,
    flatten,
    is_ambiguous_date,
    resolve_tz,
)
from .writers import CSVWriter, JSONLWriter


def _fields_arg(text: str) -> List[str]:
    if not text:
        return []
    return [f.strip() for f in text.split(",") if f.strip()]


def cmd_slice(args) -> int:
    fields = _fields_arg(args.fields)
    tz = resolve_tz(args.assume_tz)
    rows: List[Dict] = []
    errors = 0
    ambiguous = 0
    for rec in read_any(args.inp):
        if "_parse_error" in rec:
            errors += 1
            continue
        flat = flatten(rec)
        for v in flat.values():
            if is_ambiguous_date(v):
                ambiguous += 1
                break
        rows.append(extract(rec, fields, date_order=args.date_order,
                            assume_tz=tz))
        if args.limit and len(rows) >= args.limit:
            break

    columns = (["_ts"] + fields) if fields else ["_ts"]
    if args.format == "csv":
        w = CSVWriter(args.out, columns)
    else:
        w = JSONLWriter(args.out)
    for r in rows:
        w.write(r)
    w.close()
    print(f"{len(rows)} kayıt yazıldı"
          + (f" | {errors} ayrıştırılamayan satır atlandı" if errors else ""),
          file=sys.stderr)
    if ambiguous and args.date_order == "dmy":
        print(f"uyarı: {ambiguous} kayıtta belirsiz tarih (GG/AA vs AA/GG); "
              f"GG/AA varsayıldı. Farklıysa --date-order mdy kullanın.",
              file=sys.stderr)
    return 0


def cmd_fields(args) -> int:
    counter: Counter = Counter()
    n = 0
    for rec in read_any(args.inp):
        n += 1
        for key in flatten(rec):
            counter[key] += 1
        if args.limit and n >= args.limit:
            break
    print(f"{n} kayıt, {len(counter)} farklı alan:")
    width = max((len(k) for k in counter), default=10)
    for key, c in counter.most_common(args.top):
        print(f"  {key:<{width}}  {c:>6}")
    return 0


def cmd_check(args) -> int:
    tz = resolve_tz(args.assume_tz)
    n = 0
    with_time = 0
    errors = 0
    ambiguous = 0
    for rec in read_any(args.inp):
        n += 1
        if "_parse_error" in rec:
            errors += 1
            continue
        flat = flatten(rec)
        if any(is_ambiguous_date(v) for v in flat.values()):
            ambiguous += 1
        if find_time(flat, date_order=args.date_order, assume_tz=tz):
            with_time += 1
    print(f"kayıt       : {n}")
    print(f"ayrıştırma h: {errors}")
    print(f"zamanı olan : {with_time}"
          + (f" ({100 * with_time / max(1, n - errors):.1f}%)" if n else ""))
    print(f"belirsiz tarih: {ambiguous}"
          + (f" ({args.date_order.upper()} yorumlandı)" if ambiguous else ""))
    print(f"saat dilimi : {args.assume_tz or 'UTC'} (saat dilimi yoksa)")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="logslice", description="log/EVTX -> JSONL/CSV")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("slice", help="alanları çıkar ve yaz")
    s.add_argument("--in", dest="inp", required=True)
    s.add_argument("--fields", default="", help="virgülle ayrılmış alan adları")
    s.add_argument("--format", choices=("jsonl", "csv"), default="jsonl")
    s.add_argument("--out", default=None, help="çıktı dosyası (yoksa stdout)")
    s.add_argument("--limit", type=int, default=0)
    s.add_argument("--date-order", choices=("dmy", "mdy"), default="dmy",
                   help="belirsiz sayısal tarihler için sıra (varsayılan: dmy)")
    s.add_argument("--assume-tz", default="UTC",
                   help="saat dilimi olmayan damgalar için dilim "
                        "(UTC, +03:00, Europe/Istanbul)")
    s.set_defaults(func=cmd_slice)

    f = sub.add_parser("fields", help="mevcut alanları listele")
    f.add_argument("--in", dest="inp", required=True)
    f.add_argument("--top", type=int, default=40)
    f.add_argument("--limit", type=int, default=0)
    f.set_defaults(func=cmd_fields)

    c = sub.add_parser("check", help="girdi sağlığını raporla")
    c.add_argument("--in", dest="inp", required=True)
    c.add_argument("--date-order", choices=("dmy", "mdy"), default="dmy",
                   help="belirsiz sayısal tarihler için sıra (varsayılan: dmy)")
    c.add_argument("--assume-tz", default="UTC",
                   help="saat dilimi olmayan damgalar için dilim")
    c.set_defaults(func=cmd_check)

    args = p.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"hata: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
