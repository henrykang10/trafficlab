"""Synthetic traffic replay, data quality, spatial matching and reporting. Python 3.10+."""

import csv
import json
import math
import random
import re
import sqlite3
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen
from datetime import datetime, timezone
from contextlib import closing

OUT = Path(__file__).resolve().parent / "output"
START = datetime(2026, 12, 7, tzinfo=timezone.utc)
# Synthetic, parallel east-west segments. Projected coordinates in metres (EPSG 26918).
ROADS = [
    (f"R{i+1:02}", 330000, 4310000 + i * 400, 332000, 4310000 + i * 400, 60 + i * 5)
    for i in range(6)
]
FIELDS = ["event_id", "minute", "x", "y", "speed"]


def fixture():
    rng = random.Random(42)
    rows = []
    for minute in range(1440):
        for name, x, y, end, _, limit in ROADS:
            for sensor in range(4):
                rush = 420 <= minute < 540 or 960 <= minute < 1080
                incident = name == "R03" and 960 <= minute < 1020
                ratio = 0.21 if incident else (0.54 if rush else 0.91)
                speed = round(limit * (ratio + rng.uniform(-0.1, 0.1)))
                rows.append(
                    [
                        len(rows) + 1,
                        minute,
                        x + 250 + sensor * 500,
                        y + rng.randint(-15, 15),
                        speed,
                    ]
                )
    rows += [r.copy() for r in rows[:60]]
    for i in range(40):
        rows.append([40000 + i, i, 330100, 4310000, -1 if i < 20 else 205])
    rows += [[50000 + i, i, 330100, 4310200, 54] for i in range(20)]
    return rows


class Replay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        request = re.fullmatch(r"/events[?]offset=([0-9]{1,12})", self.path)
        if request is None:
            self.send_error(400)
            return
        offset = int(request.group(1))
        data = self.server.rows[offset : offset + 1000]
        nxt = offset + len(data)
        msg = json.dumps(
            dict(events=data, next=nxt if nxt < len(self.server.rows) else None)
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(msg)))
        self.end_headers()
        self.wfile.write(msg)


def fetch(rows):
    with ThreadingHTTPServer(("127.0.0.1", 0), Replay) as server:
        server.rows = rows
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            offset = 0
            while offset is not None:
                with urlopen(
                    f"http://127.0.0.1:{server.server_port}/events?offset={offset}",
                    timeout=10,
                ) as r:
                    page = json.load(r)
                yield from page["events"]
                offset = page["next"]
        finally:
            server.shutdown()
            thread.join()


def segment_distance(x, y, x1, y1, x2, y2):
    """Project onto the road and clamp to its endpoints. Coordinates are in metres."""
    dx, dy = x2 - x1, y2 - y1
    squared = dx * dx + dy * dy
    if not squared:
        return math.hypot(x - x1, y - y1)
    t = ((x - x1) * dx + (y - y1) * dy) / squared
    t = max(0, min(1, t))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def match(x, y, roads=ROADS):
    """Prefer the lowest road ID when distances tie."""
    distance, road = min(
        (
            (segment_distance(x, y, x1, y1, x2, y2), name)
            for name, x1, y1, x2, y2, _ in roads
        ),
        default=(math.inf, None),
    )
    return road if distance <= 50 else None


def clean(rows):
    seen = set()
    good = []
    bad = []
    for row in rows:
        event, minute, x, y, speed = row
        road = match(x, y)
        if type(minute) is not int or not 0 <= minute < 1440:
            reason = "invalid_minute"
        elif not 0 <= speed <= 180:
            reason = "invalid_speed"
        elif road is None:
            reason = "unmatched"
        elif event in seen:
            reason = "duplicate"
        else:
            good.append([event, minute, road, speed])
            seen.add(event)
            continue
        bad.append([*row, reason])
    return good, bad


def save(name, header, rows):
    with (OUT / name).open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        if header:
            w.writerow(header)
        w.writerows(rows)


AGG = """SELECT road, minute/60 AS hr, count(*) AS samples, sum(speed) AS total_speed,
sum(CASE WHEN speed*2<limit_kmh THEN 1 ELSE 0 END) AS slow
FROM events JOIN roads USING(road) GROUP BY road,hr ORDER BY road,hr"""
LOOKUP = (
    "SELECT avg(speed) FROM events WHERE road='R03' AND minute>=960 AND minute<1020"
)


def database(db, good):
    db.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS roads(road TEXT PRIMARY KEY,limit_kmh INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS events(event_id INTEGER PRIMARY KEY,minute INTEGER CHECK(minute BETWEEN 0 AND 1439),
    road TEXT NOT NULL REFERENCES roads, speed INTEGER CHECK(speed BETWEEN 0 AND 180));
    """)
    with db:
        db.execute("DELETE FROM events")
        db.execute("DELETE FROM roads")
        db.executemany("INSERT INTO roads VALUES (?,?)", [(r[0], r[-1]) for r in ROADS])
        insert = "INSERT INTO events VALUES (?,?,?,?) ON CONFLICT(event_id) DO NOTHING"
        db.executemany(insert, good)
        db.executemany(insert, good)  # exact replay must have no effect
        assert db.execute("SELECT count(*) FROM events").fetchone()[0] == len(good)
        db.execute("DROP INDEX IF EXISTS road_time")
        plans = [db.execute("EXPLAIN QUERY PLAN " + LOOKUP).fetchall()]
        db.execute("CREATE INDEX road_time ON events(road,minute)")
        plans.append(db.execute("EXPLAIN QUERY PLAN " + LOOKUP).fetchall())
        (OUT / "query_plans.txt").write_text("\n".join(str(p) for p in plans) + "\n")
    return db.execute(AGG).fetchall()


def main():
    OUT.mkdir(exist_ok=True)
    rows = list(fetch(fixture()))
    good, bad = clean(rows)
    save("roads.csv", ["road", "x1", "y1", "x2", "y2", "limit_kmh"], ROADS)
    save("events.csv", FIELDS, rows)
    save("rejected.csv", FIELDS + ["reason"], bad)
    with closing(sqlite3.connect(OUT / "traffic.db")) as db:
        stats = database(db, good)
        with closing(sqlite3.connect(OUT / "backup.db")) as backup, closing(
            sqlite3.connect(":memory:")
        ) as restored:
            db.backup(backup)
            backup.backup(restored)
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert restored.execute(AGG).fetchall() == stats
            assert restored.execute(
                "SELECT * FROM events ORDER BY event_id"
            ).fetchall() == sorted(tuple(r) for r in good)
    limits = {r[0]: r[-1] for r in ROADS}
    save("hourly.csv", ["road", "hour_utc", "samples", "total_speed", "slow"], stats)
    save(
        "stream.csv", None, ([road, m // 60, s, limits[road]] for _, m, road, s in good)
    )
    counts = {
        reason: sum(r[-1] == reason for r in bad)
        for reason in ("duplicate", "invalid_speed", "unmatched")
    }
    assert counts == dict(duplicate=60, invalid_speed=40, unmatched=20)
    assert (
        len(stats) == 144
        and len(good) == 34560
        and sum(r[2] for r in stats) == len(good)
    )
    worst = max(stats, key=lambda r: r[4] / r[2])
    assert worst[:2] == ("R03", 16) and worst[4] == 240
    print(len(rows), "received |", len(good), "accepted |", counts)
    print("PASS: replay, hourly totals, incident, SQLite backup and restore")
    from report import render

    render(OUT, stats, rows, bad, START)


if __name__ == "__main__":
    main()
