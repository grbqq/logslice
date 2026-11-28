"""Alan seçimi, düzleştirme ve zaman damgası normalizasyonu."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

TIME_KEYS = (
    "UtcTime", "SystemTime", "TimeCreated", "timestamp", "ts", "time", "@timestamp",
)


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


def parse_timestamp(value: Any) -> Optional[datetime]:
    """Yaygın zaman biçimlerini UTC datetime'a çevirir."""
    if value is None:
        return None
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
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        pass
    # yaygın biçimler
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S",
                "%d/%m/%Y %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def find_time(flat: Dict[str, Any]) -> Optional[datetime]:
    """Kayıtta ilk bulunan zaman alanını ayrıştırır."""
    for key in TIME_KEYS:
        if key in flat:
            dt = parse_timestamp(flat[key])
            if dt:
                return dt
    # System.TimeCreated.{@attributes}.SystemTime gibi derin yollar
    for key, val in flat.items():
        if "time" in key.lower():
            dt = parse_timestamp(val)
            if dt:
                return dt
    return None


def extract(record: Dict[str, Any], fields: Iterable[str],
            include_time: bool = True) -> Dict[str, Any]:
    """Kayıttan istenen alanları çıkarır."""
    flat = flatten(record)
    out: Dict[str, Any] = {}
    if include_time:
        dt = find_time(flat)
        out["_ts"] = dt.isoformat(timespec="milliseconds") if dt else None
    for f in fields:
        out[f] = get_path(flat, f)
    return out
