"""Verification of migration 008 (fix forward, orphan lifecycle events) in the DISPOSABLE cluster only.

Precondition: paper_test holds migration 007 applied and EMPTY (run catalog_check.py first).
Refuses to run anywhere except 127.0.0.1:55432 / paper_test.
"""
import hashlib, subprocess, sys
import psycopg
sys.path.insert(0, "C:/Users/jovin/Projects/ai_trading_desk/scripts/paper_007")
import catalog_check as cc

PSQL = "C:/Program Files/PostgreSQL/18/bin/psql.exe"
MIG = "C:/Users/jovin/Projects/ai_trading_desk/migrations/"
M8 = MIG + "008_paper_fix_forward_event_integrity.sql"
R8 = MIG + "008_paper_fix_forward_event_integrity_rollback.sql"
D = "2099-03-01"
GOOD = '{"operator_id":"op-1","reason_code":"PERSISTENT_NO_BARS","reason_text":"probe"}'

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

def tx(fn):
    try:
        with conn.transaction():
            fn()
        return None
    except psycopg.Error as e:
        return str(e)

def expect_tx(name, fn, must):
    err = tx(fn)
    check(name, err is not None and must in err, (err or "committed").splitlines()[0])

def accept_tx(name, fn):
    err = tx(fn)
    check(name, err is None, err)

# ---------------------------------------------------------------- precondition and apply
check("precondition: 007 present and 008 absent",
      q("SELECT to_regclass('public.paper_positions') IS NOT NULL, to_regprocedure('public.paper_record_transition()') IS NULL")[0] == (True, True))
pre = cc.snapshot(conn)
rc, msg = psql(M8)
check("apply 008 succeeds", rc == 0, msg)
rc2, msg2 = psql(M8)
check("re-apply 008 refused by precheck", rc2 != 0 and "already applied" in msg2, msg2[:160])
post = cc.snapshot(conn)

# ---------------------------------------------------------------- specification for 008
check("008 function paper_record_transition exists",
      q("SELECT to_regprocedure('public.paper_record_transition()') IS NOT NULL")[0][0] is True)
trig = q("SELECT pg_get_triggerdef(oid) FROM pg_trigger WHERE tgname='trg_paper_positions_record_transition' AND NOT tgisinternal")
check("008 trigger is immediate AFTER INSERT OR UPDATE OF state, FOR EACH ROW, on paper_positions",
      len(trig) == 1 and "AFTER INSERT OR UPDATE OF state ON public.paper_positions FOR EACH ROW" in trig[0][0]
      and "CONSTRAINT" not in trig[0][0], trig)
body = q("SELECT prosrc FROM pg_proc WHERE proname='paper_event_transition_check'")[0][0]
check("event check body uses the transaction record", "paper.tx_transitions" in body and "does not lead" not in body)
check("008 changes no table, column, constraint, index or view",
      all(pre[k] == post[k] for k in ("tables", "columns", "constraints", "indexes", "views")))

# ---------------------------------------------------------------- orphan-gap cases (the defect)
def sig(k):
    conn.execute("INSERT INTO paper_signals (signal_key,symbol,session_date,direction,signal_time,registered_at,"
                 "stop_distance_points,target_distance_points,content_hash,source) "
                 "VALUES (%s,'NIFTY',%s,'LONG','2099-03-01 09:20+05:30','2099-03-01 09:20+05:30',10,20,%s,'g008')",
                 (k, D, hashlib.sha256(k.encode()).hexdigest()))

def ins_pos(k, t="2099-03-01 09:21+05:30"):
    conn.execute("INSERT INTO paper_positions (signal_key,symbol,session_date,direction,state,entry_time,entry_price,"
                 "stop_price,target_price,last_observation_time) VALUES (%s,'NIFTY',%s,'LONG','OPEN',%s,100,90,120,%s)",
                 (k, D, t, t))

def ev(k, et, st, t, key, details=None, trade_id=None):
    conn.execute("INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after,details,trade_id) "
                 "VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s)", (key, k, et, t, st, details, trade_id))

def set_st(k, st):
    conn.execute("UPDATE paper_positions SET state=%s WHERE signal_key=%s", (st, k))

def close_pos(k, t="2099-03-01 10:30+05:30", exit_event=True):
    tid = q("INSERT INTO paper_shadow_trades (signal_id,symbol,session_date,direction,signal_time,entry_time,exit_time,"
            "entry_price,stop_price,target_price,exit_price,exit_reason,gross_points,cost_points,net_points) "
            "VALUES (%s,'NIFTY',%s,'LONG','2099-03-01 09:20+05:30','2099-03-01 09:21+05:30',%s,100,90,120,120,'TARGET',20,0.5,19.5) "
            "RETURNING trade_id", (k, D, t))[0][0]
    conn.execute("UPDATE paper_positions SET state='CLOSED', closed_trade_id=%s, closed_at=%s WHERE signal_key=%s", (tid, t, k))
    if exit_event:
        ev(k, "EXIT", "CLOSED", t, k + "|EXIT|1", trade_id=tid)

# G-A: orphan ABANDONED event in a transaction that opens the position (the reported defect).
sig("GA1")
expect_tx("G-A refused: orphan ABANDONED event, position opened in same transaction",
          lambda: (ins_pos("GA1"), ev("GA1", "ENTRY", "OPEN", "2099-03-01 09:21+05:30", "GA1|ENTRY|1"),
                   ev("GA1", "ABANDONED", "ABANDONED", "2099-03-01 10:00+05:30", "GA1|ABANDONED|1", GOOD)),
          "lacks a matching position transition")
check("G-A: no position persisted", q("SELECT count(*) FROM paper_positions WHERE signal_key='GA1'")[0][0] == 0)

# G-B: orphan RECONCILE_REQUIRED event in a transaction that opens the position (the reported defect, second form).
sig("GB1")
expect_tx("G-B refused: orphan RECONCILE_REQUIRED event, position opened in same transaction",
          lambda: (ins_pos("GB1"), ev("GB1", "ENTRY", "OPEN", "2099-03-01 09:21+05:30", "GB1|ENTRY|1"),
                   ev("GB1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2099-03-01 09:30+05:30", "GB1|RR|orphan")),
          "lacks a matching position transition")

# G-C: valid same-transaction open, reconcile and close (multi-step, multi-event).
sig("GC1")
accept_tx("G-C accept: open, RECONCILE_REQUIRED and CLOSED with EXIT in one transaction",
          lambda: (ins_pos("GC1"), ev("GC1", "ENTRY", "OPEN", "2099-03-01 09:21+05:30", "GC1|ENTRY|1"),
                   set_st("GC1", "RECONCILE_REQUIRED"), ev("GC1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2099-03-01 09:30+05:30", "GC1|RR|1"),
                   close_pos("GC1")))
check("G-C: GC1 is CLOSED", q("SELECT state FROM paper_positions WHERE signal_key='GC1'")[0][0] == "CLOSED")

# G-D: valid same-transaction open, reconcile, abandon with incident and event.
sig("GD1")
def gd1():
    ins_pos("GD1"); ev("GD1", "ENTRY", "OPEN", "2099-03-01 09:21+05:30", "GD1|ENTRY|1")
    set_st("GD1", "RECONCILE_REQUIRED"); ev("GD1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2099-03-01 09:30+05:30", "GD1|RR|1")
    inc = q("INSERT INTO paper_feed_incidents (incident_key,session_date,incident_kind,incident_type,started_at,resolved_at,status) "
            "VALUES ('GD1|INC',%s,'RECONCILIATION','POSITION_GAP','2099-03-01 09:25+05:30','2099-03-01 10:00+05:30','RESOLVED') RETURNING incident_id", (D,))[0][0]
    conn.execute("UPDATE paper_positions SET state='ABANDONED', closed_at='2099-03-01 10:00+05:30', abandoned_incident_id=%s WHERE signal_key='GD1'", (inc,))
    ev("GD1", "ABANDONED", "ABANDONED", "2099-03-01 10:00+05:30", "GD1|ABANDONED|1", GOOD)
accept_tx("G-D accept: open, reconcile and abandon with incident and event in one transaction", gd1)
check("G-D: GD1 is ABANDONED", q("SELECT state FROM paper_positions WHERE signal_key='GD1'")[0][0] == "ABANDONED")

# G-E: multi-event transaction OPEN -> RR -> OPEN -> RR -> CLOSED.
sig("GE1")
def ge1():
    ins_pos("GE1"); ev("GE1", "ENTRY", "OPEN", "2099-03-01 09:21+05:30", "GE1|ENTRY|1")
    set_st("GE1", "RECONCILE_REQUIRED"); ev("GE1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2099-03-01 09:30+05:30", "GE1|RR|1")
    set_st("GE1", "OPEN"); ev("GE1", "RECONCILED", "OPEN", "2099-03-01 09:31+05:30", "GE1|RECON|1")
    set_st("GE1", "RECONCILE_REQUIRED"); ev("GE1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2099-03-01 09:32+05:30", "GE1|RR|2")
    close_pos("GE1")
accept_tx("G-E accept: OPEN -> RR -> OPEN -> RR -> CLOSED in one transaction", ge1)

# G-F: duplicate event with one transition is refused (counts are checked).
sig("GF1")
accept_tx("G-F setup: open GF1 in its own transaction", lambda: (ins_pos("GF1"), ev("GF1", "ENTRY", "OPEN", "2099-03-01 09:21+05:30", "GF1|ENTRY|1")))
expect_tx("G-F refused: two RECONCILE_REQUIRED events for one transition",
          lambda: (set_st("GF1", "RECONCILE_REQUIRED"), ev("GF1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2099-03-01 09:30+05:30", "GF1|RR|1"),
                   ev("GF1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2099-03-01 09:31+05:30", "GF1|RR|2")),
          "lacks a matching position transition")

# G-G: wrong event type for a transition is refused.
expect_tx("G-G refused: RECONCILE_REQUIRED transition recorded with RECONCILED event",
          lambda: (set_st("GF1", "RECONCILE_REQUIRED"), ev("GF1", "RECONCILED", "OPEN", "2099-03-01 09:30+05:30", "GF1|RECON|x")),
          "lacks its RECONCILE_REQUIRED event")
check("G-G: GF1 still OPEN", q("SELECT state FROM paper_positions WHERE signal_key='GF1'")[0][0] == "OPEN")
expect_tx("G-F2 refused: orphan ENTRY event for an already-open position",
          lambda: ev("GF1", "ENTRY", "OPEN", "2099-03-01 09:40+05:30", "GF1|ENTRY|2"),
          "lacks a matching position transition")
accept_tx("G-F close GF1", lambda: close_pos("GF1"))

# G-H: reserved character in a signal key is refused.
sig("GH;1")
expect_tx("G-H refused: signal key containing reserved character", lambda: ins_pos("GH;1"), "reserved character")

# ---------------------------------------------------------------- rollback of 008 restores 007 exactly
active = q("SELECT count(*) FROM paper_positions WHERE state IN ('OPEN','RECONCILE_REQUIRED')")[0][0]
check("setup: no active positions before 008 rollback", active == 0, active)
rc3, msg3 = psql(R8)
check("rollback 008 applies", rc3 == 0, msg3)
mid = cc.snapshot(conn)
check("after 008 rollback the catalog equals the pre-008 catalog exactly", mid == pre,
      ", ".join(k for k in pre if pre[k] != mid.get(k)) or "differs")
rc4, msg4 = psql(R8)
check("rollback 008 re-runnable as no-op refusal", rc4 != 0 and "not applied" in msg4, msg4[:160])
rc5, msg5 = psql(M8)
check("008 re-applies cleanly", rc5 == 0, msg5)
check("after re-apply the catalog equals the first post-008 catalog exactly", cc.snapshot(conn) == post)

failed = [n for n, ok in results if not ok]
print(f"\nTOTAL {len(results)}  PASSED {len(results)-len(failed)}  FAILED {len(failed)}")
conn.close()
sys.exit(1 if failed else 0)
