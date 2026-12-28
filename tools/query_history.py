#!/usr/bin/env python3
"""Query CLI for docs/history/dev_history.db (SQLite3 + FTS5)."""
import argparse
import sqlite3
import sys
from pathlib import Path


def open_db(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        raise SystemExit(f"DB not found: {db_path} (run tools/build_history_db.py first)")
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def cmd_stats(conn: sqlite3.Connection):
    print("=== VAV Development History DB Stats ===")
    for tbl in ("sessions", "milestones", "issues", "decisions", "builds_tests"):
        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"  {tbl:14s}: {cnt}")
    by_status = conn.execute("SELECT status, COUNT(*) AS c FROM issues GROUP BY status ORDER BY status").fetchall()
    print("  issues by status:", ", ".join(f"{r['status']}={r['c']}" for r in by_status))


def cmd_search(conn: sqlite3.Connection, query: str, limit: int):
    rows = conn.execute(
        """
        SELECT kind, ref_id, title, snippet(history_fts, 3, '[', ']', '...', 24) AS snip
        FROM history_fts
        WHERE history_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (query, limit),
    ).fetchall()
    if not rows:
        like = f"%{query}%"
        rows = conn.execute(
            """
            SELECT kind, ref_id, title, substr(body, 1, 180) AS snip
            FROM history_fts
            WHERE title LIKE ? OR body LIKE ? OR tags LIKE ?
            LIMIT ?
            """,
            (like, like, like, limit),
        ).fetchall()
    print(f"=== Search '{query}' ({len(rows)} hit(s)) ===")
    for r in rows:
        print(f"[{r['kind']}:{r['ref_id']}] {r['title']}")
        print(f"  {r['snip']}")


def cmd_issues(conn: sqlite3.Connection, status: str, component: str):
    sql = "SELECT id, component, status, certainty, symptom, root_cause, improvement FROM issues WHERE 1=1"
    args = []
    if status:
        sql += " AND status = ?"
        args.append(status)
    if component:
        sql += " AND component LIKE ?"
        args.append(f"%{component}%")
    sql += " ORDER BY id"
    rows = conn.execute(sql, args).fetchall()
    print(f"=== Issues ({len(rows)}) ===")
    for r in rows:
        print(f"[{r['id']}] ({r['component']} | {r['status']} | {r['certainty']}) {r['symptom']}")
        print(f"  원인: {r['root_cause']}")
        print(f"  개선: {r['improvement']}")


def cmd_sessions(conn: sqlite3.Connection):
    rows = conn.execute("SELECT id, date_range, title, summary, key_outcomes FROM sessions ORDER BY date_range DESC").fetchall()
    print(f"=== Sessions ({len(rows)}) ===")
    for r in rows:
        print(f"[{r['date_range']}] {r['title']} (session={r['id']})")
        print(f"  요약: {r['summary']}")
        print(f"  결과: {r['key_outcomes']}")


def cmd_decisions(conn: sqlite3.Connection):
    rows = conn.execute("SELECT id, date, topic, decision, rationale FROM decisions ORDER BY date, id").fetchall()
    print(f"=== Decisions ({len(rows)}) ===")
    for r in rows:
        print(f"[{r['id']} | {r['date']}] {r['topic']}")
        print(f"  결정: {r['decision']}")
        print(f"  근거: {r['rationale']}")


def cmd_builds(conn: sqlite3.Connection):
    rows = conn.execute("SELECT id, component, version, date, command, verification_result FROM builds_tests ORDER BY date DESC, id").fetchall()
    print(f"=== Builds & Tests ({len(rows)}) ===")
    for r in rows:
        print(f"[{r['date']}] {r['component']} {r['version']} — {r['verification_result']}")
        print(f"  cmd: {r['command']}")


def main(argv):
    default_db = Path(__file__).resolve().parent.parent / "docs" / "history" / "dev_history.db"
    ap = argparse.ArgumentParser(description="Query CN7NPE VAV development history SQLite+FTS5 DB.")
    ap.add_argument("--db", type=Path, default=default_db)
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--search", type=str, help="Full-text search query")
    ap.add_argument("--limit", type=int, default=15)
    ap.add_argument("--issues", action="store_true")
    ap.add_argument("--status", type=str, default="", help="resolved|pending_vehicle|open")
    ap.add_argument("--component", type=str, default="")
    ap.add_argument("--sessions", action="store_true")
    ap.add_argument("--decisions", action="store_true")
    ap.add_argument("--builds", action="store_true")
    args = ap.parse_args(argv)

    conn = open_db(args.db)
    ran = False
    if args.stats:
        cmd_stats(conn); ran = True
    if args.search:
        cmd_search(conn, args.search, args.limit); ran = True
    if args.issues:
        cmd_issues(conn, args.status, args.component); ran = True
    if args.sessions:
        cmd_sessions(conn); ran = True
    if args.decisions:
        cmd_decisions(conn); ran = True
    if args.builds:
        cmd_builds(conn); ran = True
    if not ran:
        cmd_stats(conn)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
