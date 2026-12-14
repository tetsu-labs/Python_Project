"""Offline network incident trainer: scenarios, grading, spaced review and SQLite history.

This training component never connects to networking equipment.
"""
import argparse
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SCENARIOS = (
    {
        "id": "OSPF-001", "topic": "OSPF", "difficulty": "beginner",
        "symptoms": "R1とR2間のOSPF隣接関係がFULLにならない。show ip ospf neighborには相手が表示されない。",
        "observations": ["R1 Gi0/0: 10.0.12.1/30, area 0", "R2 Gi0/0: 10.0.12.2/30, area 1", "双方のインターフェースはup/up"],
        "choices": ["OSPFエリア番号の不一致", "DNSサーバの停止", "NAT変換テーブルの枯渇", "デフォルトゲートウェイの不備"],
        "answer": 1, "diagnostic": "show ip ospf interface gi0/0 / show ip ospf neighbor",
        "resolution": "承認後に両端のOSPFエリアを一致させ、隣接関係がFULLになることを確認。変更前設定を保存し復旧できなければ切り戻す。",
        "explanation": "OSPFネイバー形成にはリンク両端のエリア番号が一致する必要がある。両端up/upでもエリア不一致なら隣接しない。",
    },
    {
        "id": "VLAN-001", "topic": "VLAN", "difficulty": "beginner",
        "symptoms": "PC-Aから同一VLAN上のPC-Bへpingできない。PC-AはSW1、PC-BはSW2に接続。",
        "observations": ["PC-A/PC-BはVLAN 20", "SW1-SW2間はtrunk", "show interfaces trunk: allowed VLANs 1,10"],
        "choices": ["OSPFのルータIDが重複", "トランク許可VLANに20がない", "DHCPリース時間が短い", "NTP同期に失敗"],
        "answer": 2, "diagnostic": "show interfaces trunk / show vlan brief",
        "resolution": "承認後にtrunkの許可VLANへ20を追加。疎通と他VLANへの影響を確認し、問題があれば元の許可リストに戻す。",
        "explanation": "両端のアクセスポートがVLAN 20でも、スイッチ間トランクでVLAN 20が許可されていないとフレームが通らない。",
    },
    {
        "id": "ACL-001", "topic": "ACL", "difficulty": "intermediate",
        "symptoms": "営業セグメントからWebサーバへのHTTPS接続だけ失敗。ICMPは疎通する。",
        "observations": ["サーバはTCP/443で待受", "show access-lists: deny tcp 192.0.2.0/24 198.51.100.10 eq 443 にヒット", "HTTP/80は許可"],
        "choices": ["DNSのTTLが長い", "STPでルートブリッジが変更", "ACLがTCP/443を拒否", "OSPFコストが小さい"],
        "answer": 3, "diagnostic": "show access-lists / show ip interface",
        "resolution": "変更管理の承認を得て対象通信のACLを修正。必要最小限の送信元・宛先を許可し、通信・ログ・影響範囲を確認。必要時は旧ACLへ戻す。",
        "explanation": "特定の宛先・ポートに対するdenyのヒット件数が原因を示している。ICMP成功だけでTCP接続は保証されない。",
    },
    {
        "id": "DHCP-001", "topic": "DHCP", "difficulty": "beginner",
        "symptoms": "新規PCが169.254.x.xを取得し、LANへアクセスできない。既存PCは正常。",
        "observations": ["DHCPサーバは別サブネット", "L3スイッチのSVIにip helper-addressが未設定", "サーバ側のアドレスプールには空き"],
        "choices": ["DNSゾーンが存在しない", "DHCPリレー設定がない", "NATのPATが無効", "BGPピアがIdle"],
        "answer": 2, "diagnostic": "show running-config interface vlan 30 / show ip interface vlan 30",
        "resolution": "承認後に適切なDHCPリレー先を設定し、Discover/Offerとリース取得を確認。障害時には設定を戻す。",
        "explanation": "DHCP Discoverのブロードキャストは通常ルータを越えないため、サーバが別ネットワークならリレーが必要。",
    },
    {
        "id": "NAT-001", "topic": "NAT", "difficulty": "intermediate",
        "symptoms": "社内PCから社内サーバへは接続できるが、外部インターネットへの通信が失敗。",
        "observations": ["LAN側Gi0/0: ip nat inside", "WAN側Gi0/1: ip nat outside", "show ip nat translations: 0件", "設定中のNAT ACLは別サブネットのみ許可"],
        "choices": ["NAT対象の送信元ACLが誤っている", "VLAN IDが4094", "STPがPortFast", "OSPFネイバーがFULL"],
        "answer": 1, "diagnostic": "show ip nat translations / show access-lists / show running-config | include ip nat",
        "resolution": "承認後にNAT ACLの対象サブネットを訂正。変換エントリ、外部疎通、既存通信への影響を確認し必要時切り戻す。",
        "explanation": "NAT内部/外部設定があっても、変換対象ACLが実際の送信元にマッチしなければ変換は行われない。",
    },
)


def get_scenario(scenario_id: str) -> dict:
    for scenario in SCENARIOS:
        if scenario["id"] == scenario_id:
            return scenario
    raise LookupError(f"unknown scenario: {scenario_id}")


def grade(scenario_id: str, choice: int) -> dict:
    scenario = get_scenario(scenario_id)
    if isinstance(choice, bool) or not isinstance(choice, int) or not 1 <= choice <= len(scenario["choices"]):
        raise ValueError("choice must be a valid 1-based option index")
    return {
        "scenario_id": scenario_id, "correct": choice == scenario["answer"],
        "selected": choice, "correct_answer": scenario["answer"],
        "explanation": scenario["explanation"], "diagnostic": scenario["diagnostic"],
        "resolution": scenario["resolution"],
    }


def _connect(db: Path) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db, timeout=5)
    conn.execute("""CREATE TABLE IF NOT EXISTS practice_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scenario_id TEXT NOT NULL,
        selected INTEGER NOT NULL,
        correct INTEGER NOT NULL CHECK(correct IN (0,1)),
        practiced_on TEXT NOT NULL,
        review_on TEXT NOT NULL
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_review_on ON practice_attempts(review_on)")
    return conn


def submit(db: Path, scenario_id: str, choice: int, *, on_date: date | None = None) -> dict:
    result = grade(scenario_id, choice)
    today = on_date or date.today()
    with _connect(db) as conn:
        previous = conn.execute("""SELECT COUNT(*) FROM practice_attempts
            WHERE scenario_id = ? AND correct = 1 AND practiced_on < ?""",
            (scenario_id, today.isoformat())).fetchone()[0]
        # Correct: 1, 3, 7 days; incorrect: tomorrow.
        interval = (1, 3, 7)[min(previous, 2)] if result["correct"] else 1
        next_date = today + timedelta(days=interval)
        conn.execute("""INSERT INTO practice_attempts
            (scenario_id, selected, correct, practiced_on, review_on)
            VALUES (?, ?, ?, ?, ?)""", (scenario_id, choice, int(result["correct"]),
                today.isoformat(), next_date.isoformat()))
    return {**result, "next_review": next_date.isoformat()}


def progress(db: Path, *, on_date: date | None = None) -> dict:
    today = (on_date or date.today()).isoformat()
    with _connect(db) as conn:
        attempts = conn.execute("SELECT COUNT(*), COALESCE(SUM(correct), 0) FROM practice_attempts").fetchone()
        rows = conn.execute("""SELECT a.scenario_id, a.correct, a.review_on
            FROM practice_attempts a
            WHERE a.id = (SELECT MAX(b.id) FROM practice_attempts b WHERE b.scenario_id = a.scenario_id)
            ORDER BY a.scenario_id""").fetchall()
    due = [scenario_id for scenario_id, _, review_on in rows if review_on <= today]
    untouched = [s["id"] for s in SCENARIOS if s["id"] not in {r[0] for r in rows}]
    return {
        "attempts": attempts[0], "correct_attempts": attempts[1],
        "accuracy": round(attempts[1] / attempts[0], 3) if attempts[0] else None,
        "studied_scenarios": len(rows), "total_scenarios": len(SCENARIOS),
        "due_review": due, "untried": untouched,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline network incident training")
    parser.add_argument("--db", type=Path, default=Path("learning.sqlite"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    show = sub.add_parser("show")
    show.add_argument("scenario_id")
    answer = sub.add_parser("answer")
    answer.add_argument("scenario_id")
    answer.add_argument("choice", type=int)
    sub.add_parser("progress")
    args = parser.parse_args(argv)
    if args.command == "list":
        result = [{"id": s["id"], "topic": s["topic"], "difficulty": s["difficulty"]} for s in SCENARIOS]
    elif args.command == "show":
        s = get_scenario(args.scenario_id)
        result = {k: v for k, v in s.items() if k not in {"answer", "explanation", "resolution", "diagnostic"}}
    elif args.command == "answer":
        result = submit(args.db, args.scenario_id, args.choice)
    else:
        result = progress(args.db)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
