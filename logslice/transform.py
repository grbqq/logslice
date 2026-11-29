"""Alan seçimi, düzleştirme ve zaman damgası normalizasyonu."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Dict, Iterable, List, Optional, Tuple

TIME_KEYS = (
    "UtcTime", "SystemTime", "TimeCreated", "timestamp", "ts", "time", "@timestamp",
)

#: Saat dilimi belirtilmeyen zaman damgaları için varsayılan.
#: (Eski davranışla aynı: UTC kabul edilir.)
DEFAULT_TZ = timezone.utc


def flatten(obj: Dict[str, Any], prefix: str = "", sep: str = ".") -> Dict[str, Any]:
    """İç içe sözlüğü düzleştirir: {"a": {"b": 1}} -> {"a.b": 1}."""
    out: Dict[str, Any] = {}
    for key, val in obj.items():
        name = f"{prefix}{sep}{key}" if prefix else str(key)
        if isinstance(val, dict):
            out.update(flatten(val, name, sep))
        elif isinstance(val, list):
            out[name] = val
            for i, item in enumerate(val):
                if isinstance(item, dict):
                    out.update(flatten(item, f"{name}{sep}{i}", sep))
        else:
            out[name] = val
    return out


def get_path(flat: Dict[str, Any], path: str) -> Any:
    """Düzleştirilmiş sözlükte alan okur; yoksa None."""
    if path in flat:
        return flat[path]
    # son parça eşleşmesi (System/EventData farkını tolere et)
    tail = path.split(".")[-1]
    for key, val in flat.items():
        if key.split(".")[-1] == tail:
            return val
    return None


def resolve_tz(spec: Optional[str]) -> Optional[tzinfo]:
    """Saat dilimi belirtecini tzinfo'ya çevirir.

    Kabul edilenler: "UTC", "Z", "+03:00" / "-0700" gibi sabit ofsetler,
    "Europe/Istanbul" gibi IANA adları (zoneinfo varsa).
    None -> None (naive kabul et).
    """
    if not spec:
        return None
    text = str(spec).strip()
    if text.upper() in ("UTC", "Z", "GMT"):
        return timezone.utc
    # sabit ofset: +03:00, -0700, +3
    import re as _re
    m = _re.fullmatch(r"([+-])(\d{1,2})(?::?(\d{2}))?", text)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hours = int(m.group(2))
        minutes = int(m.group(3) or 0)
        return timezone(sign * timedelta(hours=hours, minutes=minutes))
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(text)
    except Exception:
        raise ValueError(f"tanınmayan saat dilimi: {spec!r}")


def is_ambiguous_date(value: Any) -> bool:
    """Tarih GG/AA/YYYY mi AA/GG/YYYY mi belirsiz mi?

    Her iki parça 12 veya altındaysa iki yorum da geçerlidir.
    """
    import re as _re
    m = _re.match(r"^\s*(\d{1,2})[/.](\d{1,2})[/.](\d{4})(.*)$", str(value or ""))
    if not m:
        return False
    a, b = int(m.group(1)), int(m.group(2))
    return a <= 12 and b <= 12


def parse_timestamp(value: Any, *, date_order: str = "dmy",
                    assume_tz: Optional[tzinfo] = None) -> Optional[datetime]:
    """Yaygın zaman biçimlerini UTC datetime'a çevirir.

    date_order: "dmy" (varsayılan, eski davranış) veya "mdy" —
                ``03/04/2026`` belirsizliğini çözer.
    assume_tz : saat dilimi belirtilmeyen değerler için kabul edilen dilim
                (None -> UTC; eski davranış).
    """
    if value is None:
        return None
    tz = assume_tz or timezone.utc
    if isinstance(value, (int, float)):
        v = float(value)
        if v > 1e12:      # milisaniye
            v /= 1000.0
        try:
            return datetime.fromtimestamp(v, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    # ISO 8601 (Z eki ile)
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass
    # yaygın biçimler (naive -> tz ile etiketlenir)
    naive_formats = ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S",
                     "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S",
                     "%Y/%m/%d %H:%M:%S")
    for fmt in naive_formats:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=tz).astimezone(timezone.utc)
        except ValueError:
            continue
    # belirsiz sayısal tarih: GG/AA/YYYY veya AA/GG/YYYY
    dmy_first = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
                 "%d.%m.%Y %H:%M:%S", "%d.%m.%Y")
    mdy_first = ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y",
                 "%m.%d.%Y %H:%M:%S", "%m.%d.%Y")
    order = (dmy_first, mdy_first) if str(date_order).lower() != "mdy" \
        else (mdy_first, dmy_first)
    for group in order:
        for fmt in group:
            try:
                return datetime.strptime(text, fmt).replace(tzinfo=tz).astimezone(timezone.utc)
            except ValueError:
                continue
    return None


def find_time(flat: Dict[str, Any], *, date_order: str = "dmy",
              assume_tz: Optional[tzinfo] = None) -> Optional[datetime]:
    """Kayıtta ilk bulunan zaman alanını ayrıştırır."""
    for key in TIME_KEYS:
        if key in flat:
            dt = parse_timestamp(flat[key], date_order=date_order, assume_tz=assume_tz)
            if dt:
                return dt
    # System.TimeCreated.{@attributes}.SystemTime gibi derin yollar
    for key, val in flat.items():
        if "time" in key.lower():
            dt = parse_timestamp(val, date_order=date_order, assume_tz=assume_tz)
            if dt:
                return dt
    return None


def extract(record: Dict[str, Any], fields: Iterable[str],
            include_time: bool = True, *, date_order: str = "dmy",
            assume_tz: Optional[tzinfo] = None) -> Dict[str, Any]:
    """Kayıttan istenen alanları çıkarır."""
    flat = flatten(record)
    out: Dict[str, Any] = {}
    if include_time:
        dt = find_time(flat, date_order=date_order, assume_tz=assume_tz)
        out["_ts"] = dt.isoformat(timespec="milliseconds") if dt else None
    for f in fields:
        out[f] = get_path(flat, f)
    return out
