"""Atomic per-record commits and ordered reads from the local Windows Event Log."""
import ctypes as ct
import hashlib
import hmac
import json
import os
import sqlite3
import sys
from xml.etree import ElementTree as ET

CHANNEL = "Microsoft-Windows-Sysmon/Operational"


def query(after=None, limit=256):
    """Newest record on initialization, then bounded ascending batches including anchor."""
    if sys.platform != "win32":
        raise RuntimeError("Windows required. Use --demo for generated events.")
    from ctypes import wintypes as w
    dll = ct.WinDLL("wevtapi.dll", use_last_error=True)
    H, D, B, S = w.HANDLE, w.DWORD, w.BOOL, w.LPCWSTR

    def api(name, result, *args):
        fn = getattr(dll, name)
        fn.restype, fn.argtypes = result, args
        return fn

    open_query = api("EvtQuery", H, H, S, S, D)
    get = api("EvtNext", B, H, D, ct.POINTER(H), D, D, ct.POINTER(D))
    render = api("EvtRender", B, H, H, D, D, H, ct.POINTER(D), ct.POINTER(D))
    close = api("EvtClose", B, H)
    xpath = "*" if after is None else f"*[System[EventRecordID >= {int(after)}]]"
    handle = open_query(None, CHANNEL, xpath, 1 | (512 if after is None else 256))
    if not handle:
        raise ct.WinError(ct.get_last_error())
    rows = []
    try:
        for _ in range(1 if after is None else limit + 1):
            event, count = H(), D()
            if not get(handle, 1, ct.byref(event), 5000, 0, ct.byref(count)):
                error = ct.get_last_error()
                if error == 259:
                    break
                raise ct.WinError(error)
            try:
                size, props = D(), D()
                if not render(None, event, 1, 0, None, ct.byref(size), ct.byref(props)):
                    if ct.get_last_error() != 122:
                        raise ct.WinError(ct.get_last_error())
                if not 0 < size.value <= 4194304:
                    raise ValueError("Unexpected event size")
                buf = ct.create_unicode_buffer(size.value // 2 + 1)
                if not render(None, event, 1, ct.sizeof(buf), buf, ct.byref(size), ct.byref(props)):
                    raise ct.WinError(ct.get_last_error())
                xml = buf.value
                rid = int(ET.fromstring(xml).findtext("./{*}System/{*}EventRecordID"))
                rows.append((rid, xml))
            finally:
                close(event)
    finally:
        close(handle)
    return rows


def digest(xml):
    return hashlib.sha256(xml.encode()).hexdigest()


class Recovery:
    def __init__(self, path, stream, parse, missing, source):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.stream, self.parse, self.missing = stream, parse, missing
        self.db = sqlite3.connect(path, timeout=5)
        self.db.execute("PRAGMA synchronous=FULL")
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), source TEXT, salt BLOB, cursor INTEGER, anchor TEXT, pending TEXT, windows INTEGER)")
            self.db.execute("CREATE TABLE IF NOT EXISTS scores (last_record INTEGER PRIMARY KEY, result TEXT)")
            self.db.execute("INSERT OR IGNORE INTO state VALUES(1,?,?,NULL,'','[]',0)", (source, os.urandom(32)))
        saved, self.salt = self.db.execute("SELECT source,salt FROM state").fetchone()
        if saved != source:
            self.db.close()
            raise ValueError("Checkpoint belongs to a different host or model")

    def state(self):
        return self.db.execute("SELECT cursor,anchor,pending,windows FROM state").fetchone()

    def poll(self, read=query):
        cursor, anchor, _, _ = self.state()
        rows = read(cursor)
        if cursor is None:
            rid, xml = rows[-1] if rows else (0, "")
            with self.db:
                self.db.execute("UPDATE state SET cursor=?,anchor=? WHERE cursor IS NULL", (rid, digest(xml)))
            return []
        if cursor:
            if not rows or rows[0][0] != cursor or digest(rows[0][1]) != anchor:
                raise RuntimeError("Checkpoint unavailable or changed. Check log rotation or clearing. Preserve the database and start a new state file.")
            rows = rows[1:]
        results = []
        for rid, xml in rows:
            if rid != cursor + 1:
                raise RuntimeError("Event record gap. Recovery stopped before the gap.")
            data = self.parse(xml)
            for key, value in data.items():
                if key != "event.code" and value != self.missing:
                    data[key] = hmac.digest(self.salt, value.encode(), "sha256").hex()
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                current, _, pending, windows = self.state()
                if current != cursor:
                    raise RuntimeError("Another reader advanced this checkpoint")
                self.stream.pending = json.loads(pending)
                self.stream.count = windows
                result = self.stream.push(data)
                if result:
                    result["last_record"] = rid
                    self.db.execute("INSERT INTO scores VALUES(?,?)", (rid, json.dumps(result, allow_nan=False)))
                    self.db.execute("DELETE FROM scores WHERE last_record IN (SELECT last_record FROM scores ORDER BY last_record DESC LIMIT -1 OFFSET 1000)")
                    results.append(result)
                self.db.execute("UPDATE state SET cursor=?,anchor=?,pending=?,windows=?",
                                (rid, digest(xml), json.dumps(self.stream.pending), self.stream.count))
            cursor = rid
        return results
