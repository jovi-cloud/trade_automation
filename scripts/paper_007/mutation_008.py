"""Mutation tests for migration 008 (disposable cluster only, 127.0.0.1:55432 / paper_test).

For each mutation: rebuild the 007 baseline, apply 008, weaken ONE part, then run the 008 gap cases
(from verify_008.py). Each mutation must cause at least one gap case to fail.
"""
import subprocess, sys
sys.path.insert(0, "C:/Users/jovin/Projects/ai_trading_desk/scripts/paper_007")
import catalog_check as cc

PSQL = "C:/Program Files/PostgreSQL/18/bin/psql.exe"
PY = "C:/Users/jovin/Projects/ai_trading_desk/.venv/Scripts/python.exe"
ROOT = "C:/Users/jovin/Projects/ai_trading_desk/scripts/paper_007/"
M8 = "C:/Users/jovin/Projects/ai_trading_desk/migrations/008_paper_fix_forward_event_integrity.sql"
M7 = "C:/Users/jovin/Projects/ai_trading_desk/migrations/007_paper_persistent_workflow.sql"

def extract(path, start_marker, end_marker):
    t = open(path, encoding="utf-8").read()
    a = t.index(start_marker); b = t.index(end_marker, a) + len(end_marker)
    return t[a:b]

EVENT_FN_008 = extract(M8, "CREATE OR REPLACE FUNCTION paper_event_transition_check()", "$evt_tx$;")
EVENT_FN_007 = extract(M7, "CREATE FUNCTION paper_event_transition_check()", "$evt_tx$;").replace(
    "CREATE FUNCTION paper_event_transition_check()", "CREATE OR REPLACE FUNCTION paper_event_transition_check()", 1)
assert "IF written > recorded THEN" in EVENT_FN_008

def rebuild_007():
    r = subprocess.run([PY, "-B", ROOT + "catalog_check.py"], capture_output=True, text=True, timeout=400)
    return r.returncode == 0

def apply_008():
    r = subprocess.run([PSQL, "-h", "127.0.0.1", "-p", "55432", "-U", "paper_test_admin", "-d", "paper_test",
                        "-v", "ON_ERROR_STOP=1", "-q", "-f", M8], capture_output=True, text=True)
    return r.returncode == 0

def run_gap_cases():
    """Execute the gap-case section of verify_008.py in a fresh namespace; return (passed, failed) counts."""
    src = open(ROOT + "verify_008.py", encoding="utf-8").read()
    head = src[: src.index("# ---------------------------------------------------------------- precondition")]
    gap = src[src.index("def sig(k):"): src.index("# ---------------------------------------------------------------- rollback of 008")]
    ns = {}
    import io, contextlib
    buf = io.StringIO()
    crash = None
    with contextlib.redirect_stdout(buf):
        try:
            exec(head + gap, ns)
        except Exception as e:  # a valid path that fails under a mutation leaves a missing row and crashes a later read
            crash = f"crash: {type(e).__name__}: {e}"
    if "conn" in ns:
        ns["conn"].close()  # release the database so the next rebuild can drop it
    results = ns.get("results", [])
    failed = [n for n, ok in results if not ok]
    if crash:
        failed.append(crash)
    return len(results) - len([n for n, ok in results if not ok]), failed, buf.getvalue()

MUTATIONS = {
    "M1 drop transition-record trigger": "DROP TRIGGER trg_paper_positions_record_transition ON paper_positions",
    "M2 restore the 007 event check (no transition record)": EVENT_FN_007,
    "M3 drop duplicate counting (presence only)": EVENT_FN_008.replace("IF written > recorded THEN", "IF recorded = 0 AND written > 0 THEN", 1),
}

all_caught = True
for name, mutation in MUTATIONS.items():
    if not rebuild_007():
        print("ABORT - baseline rebuild failed before", name); sys.exit(2)
    if not apply_008():
        print("ABORT - apply 008 failed before", name); sys.exit(2)
    conn = cc.admin_conn(cc.DB); cc.target_guard(conn)
    conn.execute(mutation)
    conn.close()
    passed, failed, _ = run_gap_cases()
    caught = len(failed) > 0
    all_caught &= caught
    print(("CAUGHT" if caught else "MISSED"), "-", name, f"| gap cases passed {passed}, failed {len(failed)}")
    for f in failed[:5]:
        print("     FAIL -", f)
print("ALL MUTATIONS CAUGHT" if all_caught else "SOME MUTATIONS MISSED")
sys.exit(0 if all_caught else 1)
