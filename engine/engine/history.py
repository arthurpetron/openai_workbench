
from __future__ import annotations
import sqlite3, json, time
from pathlib import Path
from typing import Any, Dict, List

class History:
    def __init__(self, dbpath: Path):
        self.dbpath = dbpath
        self._init()

    def _init(self) -> None:
        self.dbpath.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.dbpath) as con:
            con.execute('''CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                kind TEXT NOT NULL,
                payload TEXT NOT NULL
            )''')
            con.commit()

    def append(self, kind: str, payload: Dict[str, Any]) -> int:
        with sqlite3.connect(self.dbpath) as con:
            cur = con.execute("INSERT INTO events(ts,kind,payload) VALUES(?,?,?)",
                              (time.time(), kind, json.dumps(payload)))
            con.commit()
            return cur.lastrowid

    def all(self) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.dbpath) as con:
            rows = con.execute("SELECT id,ts,kind,payload FROM events ORDER BY id").fetchall()
        out = []
        for i, ts, k, p in rows:
            out.append({"id": i, "ts": ts, "kind": k, "payload": json.loads(p)})
        return out
