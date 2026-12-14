"""Structured incident metadata and repeat-event analysis.

Repeat events: count of tickets after the first ticket for each (host, category).
This is an event-count proxy, NOT a statistically validated recurrence rate.
"""
import sqlite3
from collections import Counter


def setup(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS incident_details (
        incident_id TEXT PRIMARY KEY,
        host TEXT NOT NULL,
        category TEXT NOT NULL
    )""")


def attach(conn: sqlite3.Connection, incident_id: str, host: str, category: str) -> None:
    if not all(isinstance(value, str) and value.strip() for value in (incident_id, host, category)):
        raise ValueError("incident_id, host and category must be nonempty strings")
    if len(host) > 255 or len(category) > 100:
        raise ValueError("host/category too long")
    setup(conn)
    conn.execute(
        "INSERT INTO incident_details(incident_id, host, category) VALUES (?, ?, ?)",
        (incident_id, host, category),
    )


def summarize(conn: sqlite3.Connection) -> dict:
    """Summarize classified tickets; older tickets without metadata are excluded."""
    setup(conn)
    rows = conn.execute("""SELECT d.host, d.category
        FROM incident_details AS d
        JOIN incidents AS i ON i.id = d.incident_id
        ORDER BY d.host, d.category""").fetchall()
    counts = Counter(rows)
    return {
        "classified_tickets": len(rows),
        "by_host_category": [
            {"host": host, "category": category, "tickets": count,
             "repeat_events": max(count - 1, 0)}
            for (host, category), count in sorted(counts.items())
        ],
        "repeat_event_count": sum(max(value - 1, 0) for value in counts.values()),
    }
