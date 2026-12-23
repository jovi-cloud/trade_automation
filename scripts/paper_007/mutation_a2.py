"""Mutation tests for the A-2 remediation (disposable cluster only, 127.0.0.1:55432 / paper_test).

For each mutation: rebuild a clean 007 database (catalog_check.py), remove ONE new rule, then require
that BOTH the catalog specification and the A-2 trigger suite detect it.
"""
import subprocess, sys
import psycopg
sys.path.insert(0, "C:/Users/jovin/Projects/ai_trading_desk/scripts/paper_007")
import catalog_check as cc

PY = "C:/Users/jovin/Projects/ai_trading_desk/.venv/Scripts/python.exe"
ROOT = "C:/Users/jovin/Projects/ai_trading_desk/scripts/paper_007/"

MUTATIONS = {
    "M1 drop position transition trigger": "DROP TRIGGER trg_paper_positions_transition_events ON paper_positions",
    "M2 drop event consistency trigger": "DROP TRIGGER trg_paper_trade_events_transition_consistency ON paper_trade_events",
    "M3 drop event type-to-state CHECK": "ALTER TABLE paper_trade_events DROP CONSTRAINT chk_paper_trade_events_type_state",
}

def rebuild():
    r = subprocess.run([PY, "-B", ROOT + "catalog_check.py"], capture_output=True, text=True, timeout=400)
    return r.returncode == 0

all_caught = True
for name, sql in MUTATIONS.items():
    ok = rebuild()
    if not ok:
        print("ABORT - clean rebuild failed before", name); sys.exit(2)
    conn = cc.admin_conn(cc.DB); cc.target_guard(conn)
    conn.execute(sql)
    spec_fails = cc.check_expected_spec(cc.snapshot(conn))
    conn.close()
    r = subprocess.run([PY, "-B", ROOT + "verify_a2_triggers.py"], capture_output=True, text=True, timeout=300)
    a2_failed = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
    caught = bool(spec_fails) and r.returncode != 0
    all_caught &= caught
    print(("CAUGHT" if caught else "MISSED"), "-", name)
    print("    spec:", (spec_fails[0][:150] if spec_fails else "no failure"))
    print("    a2 suite exit:", r.returncode, "| failing checks:", len(a2_failed))
    for l in a2_failed[:4]:
        print("     ", l[:150])
print("ALL MUTATIONS CAUGHT" if all_caught else "SOME MUTATIONS MISSED")
sys.exit(0 if all_caught else 1)
