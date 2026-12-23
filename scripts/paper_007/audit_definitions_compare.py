"""Read-only definition comparison: production trading_desk vs the disposable database built from files.

Compares every paper_* table column, constraint, index, trigger, function body and view definition
(and migration 006's table). Owners and privileges are excluded (production owner is trading_app).

Production is opened READ-ONLY (default_transaction_read_only=on, rolled back). Nothing is written.
Usage: python audit_definitions_compare.py <disposable-dsn>
The disposable database must hold migrations 006, 007 and 008 exactly as the files define them.
"""
import os
import sys

import psycopg
from dotenv import load_dotenv

load_dotenv("C:/Users/jovin/Projects/ai_trading_desk/.env")

QUERIES = {
    "columns": """
        SELECT table_name, column_name, data_type, character_maximum_length, numeric_precision,
               numeric_scale, is_nullable, column_default, is_identity, identity_generation
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name LIKE 'paper\\_%'
        ORDER BY table_name, column_name""",
    "constraints": """
        SELECT c.relname, con.conname, con.contype, pg_get_constraintdef(con.oid)
        FROM pg_constraint con JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relname LIKE 'paper\\_%'
        ORDER BY c.relname, con.conname""",
    "indexes": """
        SELECT tablename, indexname, indexdef FROM pg_indexes
        WHERE schemaname = 'public' AND tablename LIKE 'paper\\_%'
        ORDER BY tablename, indexname""",
    "triggers": """
        SELECT c.relname, t.tgname, pg_get_triggerdef(t.oid)
        FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND NOT t.tgisinternal AND c.relname LIKE 'paper\\_%'
        ORDER BY c.relname, t.tgname""",
    "functions": """
        SELECT p.proname, pg_get_functiondef(p.oid)
        FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public' AND p.proname LIKE 'paper\\_%'
        ORDER BY p.proname""",
    "views": """
        SELECT viewname, definition FROM pg_views
        WHERE schemaname = 'public' AND viewname LIKE 'paper\\_%'
        ORDER BY viewname""",
}


def snapshot(conn):
    out = {}
    for name, sql in QUERIES.items():
        rows = conn.execute(sql).fetchall()
        out[name] = [tuple(str(v) for v in row) for row in rows]
    return out


def production_conn():
    return psycopg.connect(
        host=os.getenv("DB_HOST"), port=int(os.getenv("DB_PORT")), dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"), connect_timeout=10,
        options="-c default_transaction_read_only=on",
    )


def main(disposable_dsn):
    prod = production_conn()
    if prod.info.dbname != "trading_desk":
        raise SystemExit("refusing: production comparison must target trading_desk")
    prod_snap = snapshot(prod)
    prod.rollback()
    prod.close()

    disp = psycopg.connect(disposable_dsn, connect_timeout=10)
    if disp.info.dbname != "paper_test":
        raise SystemExit("refusing: disposable comparison must target paper_test")
    disp_snap = snapshot(disp)
    disp.rollback()
    disp.close()

    total_diffs = 0
    for category in QUERIES:
        p, d = prod_snap[category], disp_snap[category]
        only_prod = [r for r in p if r not in d]
        only_disp = [r for r in d if r not in p]
        status = "IDENTICAL" if p == d else "DIFFERENT"
        print(f"{category:12s} prod={len(p):4d} disposable={len(d):4d} {status}")
        for row in only_prod[:5]:
            print("   only in production:", str(row)[:200])
        for row in only_disp[:5]:
            print("   only in disposable:", str(row)[:200])
        total_diffs += len(only_prod) + len(only_disp) + (0 if p == d or only_prod or only_disp else 1)
    print("TOTAL DIFFERENCES:", total_diffs)
    return total_diffs


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1]) else 0)
