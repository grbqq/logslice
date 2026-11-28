"""Olay okuyucular: JSONL, JSON, EVTX, düz metin(JSON satır)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Iterator, List

_NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"


def _local(tag: str) -> str:
    return tag[len(_NS):] if tag.startswith(_NS) else tag


def xml_to_event(xml_text: str) -> Dict[str, Any]:
    """Tek EVTX kaydını (System + EventData) sözlüğe çevirir."""
    root = ET.fromstring(xml_text)
    system: Dict[str, Any] = {}
    eventdata: Dict[str, Any] = {}
    sys_node = root.find(_NS + "System")
    if sys_node is not None:
        for child in sys_node:
            name = _local(child.tag)
            if child.tag == _NS + "EventID" or name == "EventID":
                system[name] = (child.text or "").strip()
            elif child.attrib:
                attrs = {k.split("}")[-1]: v for k, v in child.attrib.items()}
                system[name] = attrs
            else:
                system[name] = (child.text or "").strip()
    data_node = root.find(_NS + "EventData")
    if data_node is not None:
        for child in data_node:
            key = child.attrib.get("Name") or _local(child.tag)
            eventdata[key] = child.text or ""
    return {"System": system, "EventData": eventdata}


def read_evtx(path: str) -> Iterator[Dict[str, Any]]:
    """EVTX dosyasındaki kayıtları sırayla döndürür."""
    import Evtx.Evtx as evtx

    with evtx.Evtx(path) as log:
        for rec in log.records():
            try:
                yield xml_to_event(rec.xml())
            except Exception:
                continue


def read_json_lines(path: str) -> Iterator[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                yield {"_raw": line, "_parse_error": "json"}


def read_json(path: str) -> Iterator[Dict[str, Any]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8", errors="replace"))
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                yield item
    elif isinstance(raw, dict):
        yield raw


READERS = {
    ".evtx": read_evtx,
    ".jsonl": read_json_lines,
    ".ndjson": read_json_lines,
    ".log": read_json_lines,
    ".txt": read_json_lines,
    ".json": read_json,
}


def read_any(path: str) -> Iterator[Dict[str, Any]]:
    """Uzantıya göre uygun okuyucuyu seçer."""
    suffix = Path(path).suffix.lower()
    reader = READERS.get(suffix)
    if reader is None:
        raise ValueError(
            "desteklenmeyen uzantı: %s (desteklenenler: %s)"
            % (suffix, ", ".join(sorted(READERS)))
        )
    return reader(path)
