import sqlite3
import pytest

from exercises.incident_metadata import attach, setup, summarize
from exercises.incident_cli import create, connect


def test_repeat_events_and_legacy_tickets(tmp_path):
    db = tmp_path / "incidents.sqlite"
    create(db, "OLD", "alice", timestamp="2026-11-24T00:00:00Z")
    create(db, "A", "alice", timestamp="2026-11-24T00:01:00Z")
    create(db, "B", "alice", timestamp="2026-11-24T00:02:00Z")
    create(db, "C", "alice", timestamp="2026-11-24T00:03:00Z")
    with connect(db) as conn:
        attach(conn, "A", "sw01", "OSPF_NEIGHBOR_DOWN")
        attach(conn, "B", "sw01", "OSPF_NEIGHBOR_DOWN")
        attach(conn, "C", "sw02", "OSPF_NEIGHBOR_DOWN")
        report = summarize(conn)
    assert report["classified_tickets"] == 3
    assert report["repeat_event_count"] == 1
    assert report["by_host_category"][0]["tickets"] == 2


def test_duplicate_metadata_rejected(tmp_path):
    db = tmp_path / "incidents.sqlite"
    create(db, "A", "alice")
    with connect(db) as conn:
        attach(conn, "A", "sw01", "OSPF")
        with pytest.raises(sqlite3.IntegrityError):
            attach(conn, "A", "sw01", "OSPF")


@pytest.mark.parametrize("host,category", [("", "OSPF"), ("sw01", ""), ("x" * 256, "OSPF")])
def test_invalid_metadata(tmp_path, host, category):
    db = tmp_path / "incidents.sqlite"
    create(db, "A", "alice")
    with connect(db) as conn:
        with pytest.raises(ValueError):
            attach(conn, "A", host, category)


def test_idempotent_setup(tmp_path):
    db = tmp_path / "incidents.sqlite"
    with connect(db) as conn:
        setup(conn)
        setup(conn)
        assert summarize(conn)["classified_tickets"] == 0
