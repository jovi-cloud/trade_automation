"""A-2 trigger verification for migration 007 (disposable cluster only), after the F1-F3 remediation.

Requires 007 applied to the disposable database. Refuses to run anywhere except 127.0.0.1:55432 / paper_test.

Every lifecycle change and its event share one transaction, as the rules require. A test passes
only when the database refuses (or accepts) exactly as specified, and each refusal is matched to
its specific message.
"""
import hashlib
import sys
import psycopg

HOST, PORT, DB, USER = "127.0.0.1", 55432, "paper_test", "paper_test_admin"
D = "2026-12-13"
GOOD = '{"operator_id":"op-1","reason_code":"PERSISTENT_NO_BARS","reason_text":"no bars after cutoff"}'

c = psycopg.connect(host=HOST, port=PORT, dbname=DB, user=USER, autocommit=True, connect_timeout=5)
assert c.execute("SELECT current_database(), inet_server_port()").fetchone() == (DB, PORT), "wrong target"
assert c.execute("SELECT to_regclass('public.paper_positions') IS NOT NULL").fetchone()[0], "007 not applied"

RESULTS = []

def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, "" if ok else "| " + str(detail))

def q(sql, params=None):
    cur = c.execute(sql, params)
    return cur.fetchall() if cur.description else []

def tx(fn):
    """Run fn in one transaction. Return None on commit, else the error text."""
    try:
        with c.transaction():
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

def sig(k, day=D, t="2026-12-13 09:20+05:30"):
    q("INSERT INTO paper_signals (signal_key,symbol,session_date,direction,signal_time,registered_at,"
      "stop_distance_points,target_distance_points,content_hash,source) "
      "VALUES (%s,'NIFTY',%s,'LONG',%s,%s,10,20,%s,'a2')",
      (k, day, t, t, hashlib.sha256(k.encode()).hexdigest()))

def ev(k, etype, state_after, t, key, trade_id=None, details=None):
    q("INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after,trade_id,details) "
      "VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)", (key, k, etype, t, state_after, trade_id, details))

def open_tx(k, t="2026-12-13 09:21+05:30"):
    def f():
        q("INSERT INTO paper_positions (signal_key,symbol,session_date,direction,state,entry_time,entry_price,"
          "stop_price,target_price,last_observation_time) VALUES (%s,'NIFTY',%s,'LONG','OPEN',%s,100,90,120,%s)",
          (k, D, t, t))
        ev(k, "ENTRY", "OPEN", t, key=f"{k}|ENTRY|1")
    return f

def set_state(k, new_state, etype, t, n=1):
    def f():
        q("UPDATE paper_positions SET state=%s WHERE signal_key=%s", (new_state, k))
        ev(k, etype, new_state, t, key=f"{k}|{etype}|{n}")
    return f

def close(k, with_exit=True, t="2026-12-13 10:00+05:30", n=1):
    def f():
        tid = q("INSERT INTO paper_shadow_trades (signal_id,symbol,session_date,direction,signal_time,entry_time,"
                "exit_time,entry_price,stop_price,target_price,exit_price,exit_reason,gross_points,cost_points,net_points) "
                "VALUES (%s,'NIFTY',%s,'LONG','2026-12-13 09:20+05:30','2026-12-13 09:21+05:30',%s,100,90,120,120,'TARGET',20,0.5,19.5) "
                "RETURNING trade_id", (k, D, t))[0][0]
        q("UPDATE paper_positions SET state='CLOSED', closed_trade_id=%s, closed_at=%s WHERE signal_key=%s", (tid, t, k))
        if with_exit:
            ev(k, "EXIT", "CLOSED", t, key=f"{k}|EXIT|{n}", trade_id=tid)
    return f

def incident(k):
    return q("INSERT INTO paper_feed_incidents (incident_key,session_date,incident_kind,incident_type,started_at) "
             "VALUES (%s,%s,'RECONCILIATION',%s,'2026-12-13 09:25+05:30') RETURNING incident_id",
             (k + "|INC", D, "GAP_" + k))[0][0]

def abandon(k, inc, details=GOOD, event=True, resolve=True, t="2026-12-13 15:10+05:30"):
    def f():
        if resolve:
            q("UPDATE paper_feed_incidents SET status='RESOLVED', resolved_at=%s WHERE incident_id=%s", (t, inc))
        q("UPDATE paper_positions SET state='ABANDONED', closed_at=%s, abandoned_incident_id=%s WHERE signal_key=%s", (t, inc, k))
        if event:
            ev(k, "ABANDONED", "ABANDONED", t, key=f"{k}|ABANDONED|1", details=details)
    return f

def state(k):
    return q("SELECT state FROM paper_positions WHERE signal_key=%s", (k,))[0][0]

def count_events(k, etype):
    return q("SELECT count(*) FROM paper_trade_events WHERE signal_key=%s AND event_type=%s", (k, etype))[0][0]

# ------------------------------------------------------------------ valid transitions
sig("A2V1"); accept_tx("valid: open OPEN position with ENTRY event", open_tx("A2V1"))
accept_tx("valid: OPEN -> RECONCILE_REQUIRED with event", set_state("A2V1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 09:25+05:30"))
accept_tx("valid: RECONCILE_REQUIRED -> OPEN with RECONCILED event", set_state("A2V1", "OPEN", "RECONCILED", "2026-12-13 09:26+05:30"))
accept_tx("valid: OPEN -> CLOSED with EXIT event", close("A2V1"))
check("valid: A2V1 is CLOSED", state("A2V1") == "CLOSED")

sig("A2V2"); accept_tx("valid: open A2V2", open_tx("A2V2"))
def v2_rr_close():
    set_state("A2V2", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 09:25+05:30")()
    close("A2V2")()
accept_tx("valid: RECONCILE_REQUIRED -> CLOSED with EXIT event (same transaction as the RR change)", v2_rr_close)
check("valid: A2V2 is CLOSED", state("A2V2") == "CLOSED")

sig("A2V3"); accept_tx("valid: open A2V3", open_tx("A2V3"))
accept_tx("valid: OPEN -> RECONCILE_REQUIRED for A2V3", set_state("A2V3", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 09:25+05:30"))
inc3 = incident("A2V3")
accept_tx("valid: RECONCILE_REQUIRED -> ABANDONED with incident and event", abandon("A2V3", inc3))
check("valid: A2V3 is ABANDONED", state("A2V3") == "ABANDONED")

# ------------------------------------------------------------------ terminal states are immutable
expect_tx("terminal refused: CLOSED -> OPEN", lambda: q("UPDATE paper_positions SET state='OPEN' WHERE signal_key='A2V1'"), "paper_append_only")
expect_tx("terminal refused: CLOSED -> RECONCILE_REQUIRED", lambda: q("UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='A2V1'"), "paper_append_only")
expect_tx("terminal refused: CLOSED -> ABANDONED", abandon("A2V1", inc3, resolve=False), "paper_append_only")
expect_tx("terminal refused: ABANDONED -> OPEN", lambda: q("UPDATE paper_positions SET state='OPEN' WHERE signal_key='A2V3'"), "paper_append_only")
expect_tx("terminal refused: ABANDONED -> CLOSED", close("A2V3"), "paper_append_only")
expect_tx("terminal refused: CLOSED position cannot be deleted", lambda: q("DELETE FROM paper_positions WHERE signal_key='A2V1'"), "paper_append_only")
expect_tx("terminal refused: ABANDONED position cannot be deleted", lambda: q("DELETE FROM paper_positions WHERE signal_key='A2V3'"), "paper_append_only")
expect_tx("terminal refused: late observation on ABANDONED position",
          lambda: q("UPDATE paper_positions SET last_observation_time='2026-12-13 16:00+05:30' WHERE signal_key='A2V3'"), "paper_append_only")

# ------------------------------------------------------------------ F1: OPEN -> RECONCILE_REQUIRED needs its event
sig("A2X1"); accept_tx("open A2X1", open_tx("A2X1"))
expect_tx("F1 reject: OPEN -> RECONCILE_REQUIRED without event",
          lambda: q("UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='A2X1'"),
          "lacks its RECONCILE_REQUIRED event")
check("F1: refused transition left A2X1 OPEN", state("A2X1") == "OPEN")
accept_tx("F1 accept: OPEN -> RECONCILE_REQUIRED with event", set_state("A2X1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 09:30+05:30"))
accept_tx("F1 accept: RECONCILE_REQUIRED -> OPEN with RECONCILED event", set_state("A2X1", "OPEN", "RECONCILED", "2026-12-13 09:31+05:30"))

# ------------------------------------------------------------------ F2: OPEN -> CLOSED needs its EXIT event
expect_tx("F2 reject: OPEN -> CLOSED without EXIT event", close("A2X1", with_exit=False), "lacks its EXIT event")
check("F2: refused close left A2X1 OPEN with no trade",
      state("A2X1") == "OPEN" and q("SELECT count(*) FROM paper_shadow_trades WHERE signal_id='A2X1'")[0][0] == 0)
accept_tx("F2 accept: OPEN -> CLOSED with EXIT event", close("A2X1"))

# ------------------------------------------------------------------ F3: RECONCILE_REQUIRED -> CLOSED needs its EXIT event
sig("A2X2"); accept_tx("open A2X2", open_tx("A2X2"))
accept_tx("RECONCILE_REQUIRED for A2X2", set_state("A2X2", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 09:30+05:30"))
expect_tx("F3 reject: RECONCILE_REQUIRED -> CLOSED without EXIT event", close("A2X2", with_exit=False), "lacks its EXIT event")
check("F3: A2X2 still RECONCILE_REQUIRED after refusal", state("A2X2") == "RECONCILE_REQUIRED")
accept_tx("F3 accept: RECONCILE_REQUIRED -> CLOSED with EXIT event", close("A2X2"))

# ------------------------------------------------------------------ multi-step transactions
sig("A2X3"); accept_tx("open A2X3", open_tx("A2X3"))
def multi_rr_open_rr():
    set_state("A2X3", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 10:01+05:30", n=1)()
    set_state("A2X3", "OPEN", "RECONCILED", "2026-12-13 10:02+05:30", n=1)()
    set_state("A2X3", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 10:03+05:30", n=2)()
accept_tx("multi-event accept: OPEN -> RR -> OPEN -> RR in one transaction", multi_rr_open_rr)
check("multi-event: A2X3 is RECONCILE_REQUIRED", state("A2X3") == "RECONCILE_REQUIRED")
accept_tx("close A2X3 from RECONCILE_REQUIRED", close("A2X3"))

sig("A2X4"); accept_tx("open A2X4", open_tx("A2X4"))
def multi_rr_close():
    set_state("A2X4", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 10:10+05:30")()
    close("A2X4", t="2026-12-13 10:20+05:30")()
accept_tx("multi-step accept: OPEN -> RR -> CLOSED in one transaction", multi_rr_close)
check("multi-step: A2X4 is CLOSED", state("A2X4") == "CLOSED")

# ------------------------------------------------------------------ ABANDONED: refusals and the valid path
sig("A2X5"); accept_tx("open A2X5", open_tx("A2X5"))
accept_tx("RECONCILE_REQUIRED for A2X5", set_state("A2X5", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 10:30+05:30"))
inc5 = incident("A2X5")
expect_tx("ABANDON reject: abandonment without ABANDONED event", abandon("A2X5", inc5, event=False), "lacks its ABANDONED event")
expect_tx("ABANDON reject: unresolved incident at COMMIT", abandon("A2X5", inc5, resolve=False), "lacks a resolved RECONCILIATION incident")
expect_tx("ABANDON reject: missing operator_id",
          abandon("A2X5", inc5, details='{"reason_code":"PERSISTENT_NO_BARS","reason_text":"x"}'), "chk_paper_trade_events_abandon_audit")
expect_tx("ABANDON reject: null operator_id",
          abandon("A2X5", inc5, details='{"operator_id":null,"reason_code":"PERSISTENT_NO_BARS","reason_text":"x"}'), "chk_paper_trade_events_abandon_audit")
expect_tx("ABANDON reject: automatic reason code",
          abandon("A2X5", inc5, details='{"operator_id":"op-1","reason_code":"AUTO_TIMEOUT","reason_text":"x"}'), "chk_paper_trade_events_abandon_audit")
expect_tx("ABANDON reject: no incident reference",
          lambda: q("UPDATE paper_positions SET state='ABANDONED', closed_at='2026-12-13 15:10+05:30' WHERE signal_key='A2X5'"),
          "chk_paper_positions_abandoned")
expect_tx("F7 reject: orphan ABANDONED event (no position transition)",
          lambda: ev("A2X5", "ABANDONED", "ABANDONED", "2026-12-13 15:11+05:30", key="A2X5|ABANDONED|orphan", details=GOOD),
          "lacks a matching position transition")
check("ABANDON: A2X5 still RECONCILE_REQUIRED after every refusal", state("A2X5") == "RECONCILE_REQUIRED")
accept_tx("ABANDON accept: valid abandonment with incident and event", abandon("A2X5", inc5))
check("ABANDON accept: A2X5 is ABANDONED with incident link",
      q("SELECT state, abandoned_incident_id IS NOT NULL FROM paper_positions WHERE signal_key='A2X5'")[0] == ("ABANDONED", True))

# OPEN -> ABANDONED is not a permitted transition.
sig("A2X6"); accept_tx("open A2X6", open_tx("A2X6"))
inc6 = incident("A2X6")
expect_tx("ABANDON reject: OPEN -> ABANDONED is not permitted", abandon("A2X6", inc6), "illegal position transition OPEN -> ABANDONED")
check("ABANDON: A2X6 still OPEN with no ABANDONED event", state("A2X6") == "OPEN" and count_events("A2X6", "ABANDONED") == 0)
accept_tx("close A2X6 (OPEN -> CLOSED with EXIT)", close("A2X6"))

# ------------------------------------------------------------------ atomicity
sig("A2X7"); accept_tx("open A2X7", open_tx("A2X7"))
def partial_then_invalid():
    set_state("A2X7", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 11:00+05:30")()
    q("UPDATE paper_positions SET state='CLOSED' WHERE signal_key='A2X7'")  # no trade link: immediate CHECK refusal
expect_tx("atomic reject: valid change then invalid close refused", partial_then_invalid, "chk_paper_positions_closed_link")
check("atomic: position change and its event both rolled back",
      state("A2X7") == "OPEN" and count_events("A2X7", "RECONCILE_REQUIRED") == 0)
accept_tx("close A2X7", close("A2X7"))

# ------------------------------------------------------------------ event-type integrity
expect_tx("event refused: RECOVERED has no defined transition",
          lambda: ev("A2V1", "RECOVERED", "OPEN", "2026-12-13 12:00+05:30", key="A2V1|RECOVERED|1"),
          "chk_paper_trade_events_type_state")
expect_tx("event refused: ENTRY event that does not lead to OPEN",
          lambda: ev("A2V1", "ENTRY", "CLOSED", "2026-12-13 12:00+05:30", key="A2V1|ENTRY|bad"),
          "chk_paper_trade_events_type_state")

# ------------------------------------------------------------------ append-only protections still hold
# Row-level triggers only fire on existing rows, so seed one signal and one decision for the UPDATE/DELETE probes.
sig("A2SIG", t="2026-12-13 09:00+05:30")
q("INSERT INTO paper_signal_decisions (signal_key,observation_time,decision,reason_code,feed_state) VALUES ('A2SIG','2026-12-13 09:01+05:30','ACCEPTED','OK','HEALTHY')")
for label, sql in [
    ("paper_trade_events UPDATE", "UPDATE paper_trade_events SET state_after='OPEN' WHERE signal_key='A2V1'"),
    ("paper_trade_events DELETE", "DELETE FROM paper_trade_events WHERE signal_key='A2V1'"),
    ("paper_trade_events TRUNCATE", "TRUNCATE paper_trade_events"),
    ("paper_signal_decisions UPDATE", "UPDATE paper_signal_decisions SET decision='REJECTED' WHERE signal_key='A2SIG'"),
    ("paper_signal_decisions DELETE", "DELETE FROM paper_signal_decisions WHERE signal_key='A2SIG'"),
    ("paper_signal_decisions TRUNCATE", "TRUNCATE paper_signal_decisions"),
    ("paper_positions TRUNCATE", "TRUNCATE paper_positions"),
]:
    expect_tx(f"append-only: {label} refused", lambda s=sql: q(s), "paper_append_only")

expect_tx("append-only: paper_signals UPDATE refused", lambda: q("UPDATE paper_signals SET direction='SHORT' WHERE signal_key='A2SIG'"), "paper_append_only")
expect_tx("append-only: paper_signals DELETE refused", lambda: q("DELETE FROM paper_signals WHERE signal_key='A2SIG'"), "paper_append_only")
ts = tx(lambda: q("TRUNCATE paper_signals"))
check("append-only: paper_signals TRUNCATE refused (FK or trigger)", ts is not None and ("paper_append_only" in ts or "foreign key" in ts), ts)

# ------------------------------------------------------------------ late-arriving 006 trade
q("INSERT INTO paper_shadow_trades (signal_id,symbol,session_date,direction,signal_time,entry_time,exit_time,entry_price,stop_price,target_price,exit_price,exit_reason,gross_points,cost_points,net_points) VALUES ('A2V3','NIFTY',%s,'LONG','2026-12-13 09:20+05:30','2026-12-13 09:21+05:30','2026-12-13 11:00+05:30',100,90,120,120,'TARGET',20,0.5,19.5)", (D,))
check("late trade: ABANDONED position not converted", state("A2V3") == "ABANDONED")
flags = q("SELECT signal_key, late_exit_reason FROM paper_abandoned_conflicts")
check("late trade: audit view flags it", flags == [("A2V3", "TARGET")], str(flags))

# ------------------------------------------------------------------ summary
failed = [n for n, ok in RESULTS if not ok]
print(f"\nCHECKS {len(RESULTS)}  PASSED {len(RESULTS) - len(failed)}  FAILED {len(failed)}")
c.close()
sys.exit(1 if failed else 0)
