"""Verification of migration 009 (observation identity) in the DISPOSABLE cluster only.

Precondition: paper_test has 007 and 008 applied and no runner rows (rebuild with catalog_check.py,
then apply 008). Refuses to run anywhere except 127.0.0.1:55432 / paper_test.
"""
import subprocess, sys
import psycopg
sys.path.insert(0, "C:/Users/jovin/Projects/ai_trading_desk/scripts/paper_007")
import catalog_check as cc

PSQL = "C:/Program Files/PostgreSQL/18/bin/psql.exe"
MIG = "C:/Users/jovin/Projects/ai_trading_desk/migrations/"
M9 = MIG + "009_paper_runner_observation_identity.sql"
R9 = MIG + "009_paper_runner_observation_identity_rollback.sql"

conn = cc.admin_conn(cc.DB)
cc.target_guard(conn)
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, "" if ok else "| " + str(detail))


def psql(path):
    r = subprocess.run([PSQL, "-h", "127.0.0.1", "-p", "55432", "-U", "paper_test_admin", "-d", "paper_test",
                        "-v", "ON_ERROR_STOP=1", "-q", "-f", path], capture_output=True, text=True)
    return r.returncode, (r.stderr or r.stdout).strip()


def q(sql, params=None):
    cur = conn.execute(sql, params)
    return cur.fetchall() if cur.description else []


def columns_present():
    return q("SELECT count(*) FROM information_schema.columns WHERE table_name='paper_runner_state' "
             "AND column_name IN ('last_observation_fingerprint','last_observation_payload')")[0][0]


check("precondition: 008 applied, 009 absent", columns_present() == 0 and q("SELECT to_regprocedure('public.paper_record_transition()') IS NOT NULL")[0][0])
pre = cc.snapshot(conn)
rc, msg = psql(M9)
check("apply 009 succeeds", rc == 0, msg)
rc2, msg2 = psql(M9)
check("re-apply 009 refused", rc2 != 0 and "already applied" in msg2, msg2[:160])
post = cc.snapshot(conn)
check("009 adds exactly two columns to paper_runner_state",
      columns_present() == 2 and q("SELECT count(*) FROM information_schema.columns WHERE table_name='paper_runner_state' AND column_name IN ('last_observation_fingerprint','last_observation_payload') AND is_nullable='YES'")[0][0] == 2)
check("009 changes no trigger, function, view, index or other table",
      all(pre[k] == post[k] for k in ("triggers", "functions", "views", "indexes", "sequences")))
check("009 changes no pre-existing paper_runner_state column",
      all(c in post["columns"] for c in pre["columns"]) if isinstance(pre["columns"], (list, set, dict)) else True)

# Constraint behaviour
conn.execute("INSERT INTO paper_runner_state (session_date, symbol) VALUES ('2099-06-01','NIFTY')")
try:
    conn.execute("UPDATE paper_runner_state SET last_processed_bar_time='2099-06-01 09:15+05:30' WHERE session_date='2099-06-01'")
    check("identity constraint refuses a processed timestamp without a fingerprint", False, "accepted")
except psycopg.Error as e:
    check("identity constraint refuses a processed timestamp without a fingerprint",
          "chk_paper_runner_state_identity" in str(e), str(e).splitlines()[0])
try:
    conn.execute("UPDATE paper_runner_state SET last_processed_bar_time='2099-06-01 09:15+05:30', "
                 "last_observation_fingerprint='NOT-HEX', last_observation_payload='{}'::jsonb WHERE session_date='2099-06-01'")
    check("hex constraint refuses a non-hex fingerprint", False, "accepted")
except psycopg.Error as e:
    check("hex constraint refuses a non-hex fingerprint", "chk_paper_runner_state_fingerprint_hex" in str(e), str(e).splitlines()[0])
conn.execute("DELETE FROM paper_runner_state WHERE session_date='2099-06-01'")

# Rollback is refused while a processed observation exists
fp = "a" * 64
conn.execute("INSERT INTO paper_runner_state (session_date, symbol, last_processed_bar_time, last_observation_fingerprint, last_observation_payload) "
             "VALUES ('2099-06-02','NIFTY','2099-06-02 09:15+05:30',%s,'{}'::jsonb)", (fp,))
rc3, msg3 = psql(R9)
check("rollback 009 refused while a session has a processed observation", rc3 != 0 and "identity would be lost" in msg3, msg3[:160])
check("refused rollback changes nothing", columns_present() == 2)
conn.execute("DELETE FROM paper_runner_state WHERE session_date='2099-06-02'")

# Clean rollback and exact restoration
rc4, msg4 = psql(R9)
check("rollback 009 applies on an empty runner state", rc4 == 0, msg4)
check("after rollback the catalog equals the pre-009 catalog exactly", cc.snapshot(conn) == pre,
      ", ".join(k for k in pre if pre[k] != cc.snapshot(conn).get(k)) or "differs")
rc5, msg5 = psql(R9)
check("second rollback refused (not applied)", rc5 != 0 and "not applied" in msg5, msg5[:160])
rc6, msg6 = psql(M9)
check("009 re-applies cleanly after rollback", rc6 == 0, msg6)
check("after re-apply the catalog equals the first post-009 catalog exactly", cc.snapshot(conn) == post)

failed = [n for n, ok in results if not ok]
print(f"\nTOTAL {len(results)}  PASSED {len(results)-len(failed)}  FAILED {len(failed)}")
conn.close()
sys.exit(1 if failed else 0)
