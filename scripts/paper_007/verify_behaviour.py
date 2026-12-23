import subprocess, psycopg, sys
PSQL_EXE = "C:/Program Files/PostgreSQL/18/bin/psql.exe"
MIG = "C:/Users/jovin/Projects/ai_trading_desk/migrations/"
DSN = dict(host="127.0.0.1", port=55432, dbname="paper_test", user="paper_test_admin", connect_timeout=5)

def conn():
    c = psycopg.connect(**DSN, autocommit=True)
    db, port = c.execute("SELECT current_database(), inet_server_port()").fetchone()
    assert (db, port) == ("paper_test", 55432), f"refusing: wrong target {db}:{port}"
    return c

def psql_file(path):
    r = subprocess.run([PSQL_EXE, "-h", "127.0.0.1", "-p", "55432", "-U", "paper_test_admin", "-d", "paper_test",
                        "-v", "ON_ERROR_STOP=1", "-q", "-f", path], capture_output=True, text=True)
    return r.returncode, (r.stderr or r.stdout).strip()

results = []
def check(name, ok, detail=""):
    results.append((name, ok)); print(("PASS" if ok else "FAIL"), "-", name, ("" if ok else f"| {detail}"))

def expect_error(c, name, sql, must_contain):
    """Single-statement refusal. Each statement runs in its own transaction."""
    try:
        with c.transaction():
            c.execute(sql)
        check(name, False, "statement succeeded but must be refused")
    except psycopg.Error as e:
        check(name, must_contain in str(e), str(e).splitlines()[0])

def expect_tx(c, name, fn, must_contain):
    """Transaction refusal: fn runs inside one transaction; the refusal may come at a statement or at COMMIT."""
    try:
        with c.transaction():
            fn()
        check(name, False, "transaction committed but must be refused")
    except psycopg.Error as e:
        check(name, must_contain in str(e), str(e).splitlines()[0])

def q(c, sql, params=None):
    cur = c.execute(sql, params)
    return cur.fetchall() if cur.description else []

SIG = "INSERT INTO paper_signals (signal_key,symbol,session_date,direction,signal_time,registered_at,stop_distance_points,target_distance_points,content_hash,source) VALUES ('{k}','{sym}','{d}','{dir}','{t}','{t}',10,20,repeat('{h}',64),'test')"
POS = "INSERT INTO paper_positions (signal_key,symbol,session_date,direction,state,entry_time,entry_price,stop_price,target_price,last_observation_time) VALUES ('{k}','NIFTY','{d}','{dir}','{st}','{t}',{e},{s},{g},'{t}')"
TRADE = ("INSERT INTO paper_shadow_trades (signal_id,symbol,session_date,direction,signal_time,entry_time,exit_time,"
         "entry_price,stop_price,target_price,exit_price,exit_reason,gross_points,cost_points,net_points) "
         "VALUES ('{k}','NIFTY','{d}','{dir}','{sig_t}','{ent_t}','{exit_t}',{e},{s},{g},{x},'{reason}',{gp},0.5,{np_}) RETURNING trade_id")

def ev(c, key, sig, etype, state, t, trade_id=None, details=None):
    q(c, "INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after,trade_id,details) "
         "VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)", (key, sig, etype, t, state, trade_id, details))

def open_tx(c, k, d, dir_, t, e, s, g):
    """Position insert and its ENTRY event in ONE transaction (required by the lifecycle rules)."""
    with c.transaction():
        q(c, POS.format(k=k, d=d, dir=dir_, st="OPEN", t=t, e=e, s=s, g=g))
        ev(c, f"{k}|ENTRY|1", k, "ENTRY", "OPEN", t)

def set_state_tx(c, k, state, etype, t, details=None, n=1):
    with c.transaction():
        q(c, "UPDATE paper_positions SET state=%s WHERE signal_key=%s", (state, k))
        ev(c, f"{k}|{etype}|{n}", k, etype, state, t, details=details)

def close_tx(c, k, d, dir_, sig_t, ent_t, exit_t, e, s, g, x, reason, gp, np_, exit_event=True):
    with c.transaction():
        tid = q(c, TRADE.format(k=k, d=d, dir=dir_, sig_t=sig_t, ent_t=ent_t, exit_t=exit_t,
                                e=e, s=s, g=g, x=x, reason=reason, gp=gp, np_=np_))[0][0]
        q(c, "UPDATE paper_positions SET state='CLOSED', closed_trade_id=%s, closed_at=%s WHERE signal_key=%s", (tid, exit_t, k))
        if exit_event:
            ev(c, f"{k}|EXIT|1", k, "EXIT", "CLOSED", exit_t, trade_id=tid)

c = conn()
rc, msg = psql_file(MIG + "007_paper_persistent_workflow.sql")
check("apply 007 succeeds in disposable DB", rc == 0, msg)
rc2, msg2 = psql_file(MIG + "007_paper_persistent_workflow.sql")
check("re-apply 007 refused by precheck", rc2 != 0 and "already exist" in msg2, msg2[:200])
tables = {r[0] for r in q(c, "SELECT table_name FROM information_schema.tables WHERE table_schema='public'")}
check("expected 007 tables exist", {"paper_signals","paper_signal_decisions","paper_positions","paper_trade_events","paper_runner_state","paper_feed_incidents","paper_daily_reports"} <= tables)

# ================= Lifecycle basics (S1, S2, S6) =================
T1 = "2026-12-09 09:21+05:30"
q(c, SIG.format(k="S1", sym="NIFTY", d="2026-12-09", dir="LONG", t="2026-12-09 09:20+05:30", h="a"))
q(c, "INSERT INTO paper_signal_decisions (signal_key,observation_time,decision,reason_code,feed_state) VALUES ('S1','%s','ACCEPTED','OK','HEALTHY')" % T1)
open_tx(c, "S1", "2026-12-09", "LONG", T1, 100, 90, 120)
check("positive: OPEN position with ENTRY event", q(c, "SELECT state FROM paper_positions WHERE signal_key='S1'")[0][0] == "OPEN")
set_state_tx(c, "S1", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-09 09:30+05:30")
set_state_tx(c, "S1", "OPEN", "RECONCILED", "2026-12-09 09:31+05:30")
check("positive: OPEN -> RECONCILE_REQUIRED -> OPEN with events", q(c, "SELECT state FROM paper_positions WHERE signal_key='S1'")[0][0] == "OPEN")
close_tx(c, "S1", "2026-12-09", "LONG", "2026-12-09 09:20+05:30", T1, "2026-12-09 09:40+05:30", 100, 90, 120, 120, "TARGET", 20, 19.5)
check("positive: close links position, EXIT event and 006 trade atomically",
      q(c, "SELECT count(*) FROM paper_positions p JOIN paper_shadow_trades t ON t.trade_id=p.closed_trade_id WHERE p.signal_key='S1'")[0][0] == 1)

# Immutability of history.
expect_error(c, "reject: UPDATE paper_trade_events", "UPDATE paper_trade_events SET state_after='OPEN'", "paper_append_only")
expect_error(c, "reject: DELETE paper_trade_events", "DELETE FROM paper_trade_events", "paper_append_only")
expect_error(c, "reject: TRUNCATE paper_trade_events", "TRUNCATE paper_trade_events", "paper_append_only")
expect_error(c, "reject: UPDATE paper_signal_decisions", "UPDATE paper_signal_decisions SET decision='REJECTED'", "paper_append_only")
expect_error(c, "reject: DELETE paper_signal_decisions", "DELETE FROM paper_signal_decisions", "paper_append_only")
expect_error(c, "reject: TRUNCATE paper_signal_decisions", "TRUNCATE paper_signal_decisions", "paper_append_only")

# Duplicate prevention (immediate constraints).
expect_error(c, "reject: duplicate signal content in same session", SIG.format(k="S1b", sym="NIFTY", d="2026-12-09", dir="LONG", t="2026-12-09 09:20+05:30", h="a"), "uq_paper_signals_session_content")
expect_error(c, "reject: second decision for same signal", "INSERT INTO paper_signal_decisions (signal_key,observation_time,decision,reason_code,feed_state) VALUES ('S1','2026-12-09 09:22+05:30','REJECTED','DUP','HEALTHY')", "uq_paper_signal_decisions_signal")
expect_error(c, "reject: replayed event (duplicate event_key)", "INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after) VALUES ('S1|ENTRY|1','S1','ENTRY','%s','OPEN')" % T1, "uq_paper_trade_events_key")
expect_error(c, "reject: position for a signal already positioned", POS.format(k="S1", d="2026-12-09", dir="LONG", st="OPEN", t=T1, e=100, s=90, g=120), "uq_paper_positions_signal")
expect_error(c, "reject: position for unknown signal", POS.format(k="NOPE", d="2026-12-09", dir="LONG", st="OPEN", t="2026-12-09 12:01+05:30", e=100, s=90, g=120), "fk_paper_positions_signal")

# Second position for NIFTY: S1 is CLOSED, so S2 may open; a third active one must be refused.
q(c, SIG.format(k="S2", sym="NIFTY", d="2026-12-09", dir="SHORT", t="2026-12-09 10:00+05:30", h="b"))
open_tx(c, "S2", "2026-12-09", "SHORT", "2026-12-09 10:01+05:30", 100, 110, 80)
check("positive: first active position after close accepted", q(c, "SELECT state FROM paper_positions WHERE signal_key='S2'")[0][0] == "OPEN")
q(c, SIG.format(k="S3", sym="NIFTY", d="2026-12-09", dir="LONG", t="2026-12-09 11:00+05:30", h="c"))
expect_error(c, "reject: second ACTIVE position for same symbol", POS.format(k="S3", d="2026-12-09", dir="LONG", st="OPEN", t="2026-12-09 11:01+05:30", e=100, s=90, g=120), "uq_paper_positions_one_active_per_symbol")

# Closure link and level rules (each fails on its own immediate constraint).
expect_error(c, "reject: CLOSED without trade link", "UPDATE paper_positions SET state='CLOSED' WHERE signal_key='S2'", "chk_paper_positions_closed_link")
expect_error(c, "reject: LONG with stop above entry", "INSERT INTO paper_positions (signal_key,symbol,session_date,direction,state,entry_time,entry_price,stop_price,target_price,last_observation_time) VALUES ('S3','NIFTY','2026-12-09','LONG','RECONCILE_REQUIRED','2026-12-09 11:01+05:30',100,105,120,'2026-12-09 11:01+05:30')", "chk_paper_positions_levels")

# Identity and vocabulary (immediate constraints).
expect_error(c, "reject: display-form symbol", SIG.format(k="S4", sym="NSE:NIFTY 50", d="2026-12-09", dir="LONG", t="2026-12-09 12:00+05:30", h="d"), "chk_paper_signals_symbol")
expect_error(c, "reject: lowercase direction", SIG.format(k="S5", sym="NIFTY", d="2026-12-09", dir="long", t="2026-12-09 12:00+05:30", h="e"), "chk_paper_signals_direction")
expect_error(c, "reject: EXIT event without trade link", "INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after) VALUES ('S1|EXIT|x','S1','EXIT','2026-12-09 09:40+05:30','CLOSED')", "chk_paper_trade_events_exit_trade")
expect_error(c, "reject: RECOVERED event (no defined transition)", "INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after) VALUES ('S1|REC|x','S1','RECOVERED','2026-12-09 09:40+05:30','OPEN')", "chk_paper_trade_events_type_state")
expect_error(c, "reject: runner state for other symbol", "INSERT INTO paper_runner_state (session_date,symbol) VALUES ('2026-12-10','BANKNIFTY')", "chk_paper_runner_state_symbol")
expect_error(c, "reject: resolved incident without timestamp", "INSERT INTO paper_feed_incidents (incident_key,session_date,incident_kind,incident_type,started_at,status) VALUES ('I1','2026-12-09','FEED_HEALTH','STALE',NOW(),'RESOLVED')", "chk_paper_feed_incidents_resolution")
q(c, "INSERT INTO paper_feed_incidents (incident_key,session_date,incident_kind,incident_type,started_at) VALUES ('I2','2026-12-09','FEED_HEALTH','STALE',NOW())")
expect_error(c, "reject: second open incident of same type", "INSERT INTO paper_feed_incidents (incident_key,session_date,incident_kind,incident_type,started_at) VALUES ('I3','2026-12-09','FEED_HEALTH','STALE',NOW())", "uq_paper_feed_incidents_one_open")
expect_error(c, "reject: report unit not INDEX_POINTS", "INSERT INTO paper_daily_reports (session_date,unit,report_payload,source_fingerprint) VALUES ('2026-12-09','INR','{}',repeat('e',64))", "chk_paper_daily_reports_unit")
check("006 completed trade intact after 007 writes", q(c, "SELECT count(*) FROM paper_shadow_trades")[0][0] == 1)

# S2 is still active. Close it so the rollback precheck can pass later.
close_tx(c, "S2", "2026-12-09", "SHORT", "2026-12-09 10:00+05:30", "2026-12-09 10:01+05:30", "2026-12-09 15:10+05:30", 100, 110, 80, 100, "EOD", 0, -0.5)

# Rollback safety: refused while an active position exists.
q(c, SIG.format(k="S6", sym="NIFTY", d="2026-12-10", dir="LONG", t="2026-12-10 09:20+05:30", h="f"))
open_tx(c, "S6", "2026-12-10", "LONG", "2026-12-10 09:21+05:30", 100, 90, 120)
rc3, msg3 = psql_file(MIG + "007_paper_persistent_workflow_rollback.sql")
check("rollback refused while active position exists", rc3 != 0 and "active paper positions" in msg3, msg3[:200])
close_tx(c, "S6", "2026-12-10", "LONG", "2026-12-10 09:20+05:30", "2026-12-10 09:21+05:30", "2026-12-10 09:30+05:30", 100, 90, 120, 90, "STOP", -10, -10.5)

# ================= D-3: paper_signals is append-only =================
q(c, SIG.format(k="D3X", sym="NIFTY", d="2026-12-12", dir="LONG", t="2026-12-12 09:00+05:30", h="1"))
check("D-3 positive: signal inserted", q(c, "SELECT count(*) FROM paper_signals WHERE signal_key='D3X'")[0][0] == 1)
expect_error(c, "D-3 reject: UPDATE paper_signals", "UPDATE paper_signals SET direction='SHORT' WHERE signal_key='D3X'", "paper_append_only")
expect_error(c, "D-3 reject: DELETE paper_signals", "DELETE FROM paper_signals WHERE signal_key='D3X'", "paper_append_only")
try:
    c.execute("TRUNCATE paper_signals")
    check("D-3 reject: TRUNCATE paper_signals", False, "statement succeeded")
except psycopg.Error as e:
    # A foreign key from paper_positions refuses the TRUNCATE before the trigger runs; either refusal is acceptable.
    msg = str(e)
    check("D-3 reject: TRUNCATE paper_signals", ("paper_append_only" in msg) or ("foreign key" in msg), msg.splitlines()[0])

# ================= D-5: operator-authorised, terminal abandonment =================
DAY = "2026-12-12"
q(c, SIG.format(k="D5A", sym="NIFTY", d=DAY, dir="LONG", t="2026-12-12 09:20+05:30", h="2"))
q(c, "INSERT INTO paper_signal_decisions (signal_key,observation_time,decision,reason_code,feed_state) VALUES ('D5A','2026-12-12 09:21+05:30','ACCEPTED','OK','HEALTHY')")
open_tx(c, "D5A", DAY, "LONG", "2026-12-12 09:21+05:30", 100, 90, 120)
inc = q(c, "INSERT INTO paper_feed_incidents (incident_key,session_date,incident_kind,incident_type,started_at) VALUES ('D5A|RECON|1','2026-12-12','RECONCILIATION','POSITION_GAP','2026-12-12 09:25+05:30') RETURNING incident_id")[0][0]
set_state_tx(c, "D5A", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-12 09:25+05:30")
GOOD = '{"operator_id":"op-1","reason_code":"PERSISTENT_NO_BARS","reason_text":"no bars after 15:10 cutoff"}'

def abandon_tx(details, resolve=True, event=True, incident=None, sig="D5A", evt_key="D5A|ABANDONED|1"):
    """One abandonment transaction. Returns None on commit, or the error text."""
    inc_id = incident if incident is not None else inc
    try:
        with c.transaction():
            if resolve:
                q(c, "UPDATE paper_feed_incidents SET status='RESOLVED', resolved_at='2026-12-12 15:10+05:30' WHERE incident_id=%s", (inc_id,))
            q(c, "UPDATE paper_positions SET state='ABANDONED', closed_at='2026-12-12 15:10+05:30', abandoned_incident_id=%s WHERE signal_key=%s", (inc_id, sig))
            if event:
                ev(c, evt_key, sig, "ABANDONED", "ABANDONED", "2026-12-12 15:10+05:30", details=details)
        return None
    except psycopg.Error as e:
        return str(e)

err = abandon_tx(GOOD, event=False)
check("D-5 reject: abandonment without ABANDONED event in same transaction", err is not None and "lacks its ABANDONED event" in err, str(err)[:160])
err = abandon_tx('{"reason_code":"PERSISTENT_NO_BARS","reason_text":"x"}')
check("D-5 reject: missing operator_id", err is not None and "chk_paper_trade_events_abandon_audit" in err, str(err)[:160])
err = abandon_tx('{"operator_id":null,"reason_code":"PERSISTENT_NO_BARS","reason_text":"x"}')
check("D-5 reject: null operator_id (NULL must not pass the audit check)", err is not None and "chk_paper_trade_events_abandon_audit" in err, str(err)[:160])
err = abandon_tx('{"operator_id":"op-1","reason_code":"AUTO_TIMEOUT","reason_text":"x"}')
check("D-5 reject: automatic reason code not in vocabulary", err is not None and "chk_paper_trade_events_abandon_audit" in err, str(err)[:160])
err = abandon_tx(GOOD, resolve=False)
check("D-5 reject: incident not resolved at commit", err is not None and "lacks a resolved RECONCILIATION incident" in err, str(err)[:160])
check("D-5 setup: failed attempts left the position RECONCILE_REQUIRED", q(c, "SELECT state FROM paper_positions WHERE signal_key='D5A'")[0][0] == "RECONCILE_REQUIRED")

err = abandon_tx(GOOD)
check("D-5 positive: authorised abandonment commits atomically", err is None, str(err)[:160])
row = q(c, "SELECT state, abandoned_incident_id FROM paper_positions WHERE signal_key='D5A'")[0]
check("D-5 positive: position is ABANDONED and linked to its incident", row == ("ABANDONED", inc), str(row))
ev_row = q(c, "SELECT details->>'operator_id', details->>'reason_code' FROM paper_trade_events WHERE event_key='D5A|ABANDONED|1'")
check("D-5 audit: operator identity and reason stored in event details", ev_row == [("op-1", "PERSISTENT_NO_BARS")], str(ev_row))
check("D-5 audit: incident resolved by the same transaction",
      q(c, "SELECT status FROM paper_feed_incidents WHERE incident_id=%s", (inc,))[0][0] == "RESOLVED")
check("D-5: abandoned position no longer counts as active",
      q(c, "SELECT count(*) FROM paper_positions WHERE symbol='NIFTY' AND state IN ('OPEN','RECONCILE_REQUIRED')")[0][0] == 0)

expect_error(c, "D-5 terminal: ABANDONED position cannot be reopened", "UPDATE paper_positions SET state='OPEN' WHERE signal_key='D5A'", "paper_append_only")
expect_error(c, "D-5 terminal: ABANDONED position cannot be deleted", "DELETE FROM paper_positions WHERE signal_key='D5A'", "paper_append_only")
expect_error(c, "D-5 terminal: CLOSED position (S1) cannot be modified", "UPDATE paper_positions SET state='OPEN' WHERE signal_key='S1'", "paper_append_only")

# Symbol is freed by the authorised abandonment (probe, rolled back).
q(c, SIG.format(k="D5B", sym="NIFTY", d=DAY, dir="SHORT", t="2026-12-12 10:00+05:30", h="3"))
freed = False
try:
    with c.transaction():
        q(c, POS.format(k="D5B", d=DAY, dir="SHORT", st="OPEN", t="2026-12-12 10:01+05:30", e=100, s=110, g=80))
        ev(c, "D5B|ENTRY|1", "D5B", "ENTRY", "OPEN", "2026-12-12 10:01+05:30")
        freed = True
        raise RuntimeError("probe only")
except RuntimeError:
    pass
check("D-5: symbol accepts a new active position after abandonment committed", freed)

# Abandonment cannot carry a completed trade or price (rolled back probe).
try:
    with c.transaction():
        q(c, POS.format(k="D5B", d=DAY, dir="SHORT", st="OPEN", t="2026-12-12 10:01+05:30", e=100, s=110, g=80))
        ev(c, "D5B|ENTRY|1", "D5B", "ENTRY", "OPEN", "2026-12-12 10:01+05:30")
        tid = q(c, TRADE.format(k="D5B", d=DAY, dir="SHORT", sig_t="2026-12-12 10:00+05:30", ent_t="2026-12-12 10:01+05:30", exit_t="2026-12-12 10:10+05:30", e=100, s=110, g=80, x=95, reason="TARGET", gp=5, np_=4.5))[0][0]
        q(c, "UPDATE paper_positions SET state='ABANDONED', closed_at='2026-12-12 15:10+05:30', abandoned_incident_id=%s, closed_trade_id=%s WHERE signal_key='D5B'", (inc, tid))
    check("D-5 reject: abandonment carrying a completed trade", False, "succeeded")
except psycopg.Error as e:
    check("D-5 reject: abandonment carrying a completed trade (no P&L attached)", "chk_paper_positions_" in str(e), str(e).splitlines()[0])

# Late-arriving completed trade for an abandoned signal: 006 accepts the row (unchanged), the
# position is NOT converted, and the audit view flags the conflict.
q(c, TRADE.format(k="D5A", d=DAY, dir="LONG", sig_t="2026-12-12 09:20+05:30", ent_t="2026-12-12 09:21+05:30", exit_t="2026-12-12 11:00+05:30", e=100, s=90, g=120, x=120, reason="TARGET", gp=20, np_=19.5))
check("D-5 late-arrival: abandoned position not converted to a completed trade",
      q(c, "SELECT state FROM paper_positions WHERE signal_key='D5A'")[0][0] == "ABANDONED")
flags = q(c, "SELECT signal_key, late_exit_reason FROM paper_abandoned_conflicts")
check("D-5 late-arrival: audit view flags the conflicting trade", flags == [("D5A", "TARGET")], str(flags))

# ================= A-2 remediation (F1, F2, F3): events are coupled to position transitions =================
F = "2026-12-13"
def sig_insert(k, t):
    q(c, SIG.format(k=k, sym="NIFTY", d=F, dir="LONG", t=t, h=k[1]))

# F1: OPEN -> RECONCILE_REQUIRED
sig_insert("F1A", "2026-12-13 09:20+05:30")
open_tx(c, "F1A", F, "LONG", "2026-12-13 09:21+05:30", 100, 90, 120)
expect_tx(c, "F1 reject: OPEN -> RECONCILE_REQUIRED without event",
          lambda: q(c, "UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='F1A'"),
          "lacks its RECONCILE_REQUIRED event")
check("F1 reject: refused transition left the position OPEN", q(c, "SELECT state FROM paper_positions WHERE signal_key='F1A'")[0][0] == "OPEN")
set_state_tx(c, "F1A", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 09:30+05:30")
check("F1 accept: OPEN -> RECONCILE_REQUIRED with event", q(c, "SELECT state FROM paper_positions WHERE signal_key='F1A'")[0][0] == "RECONCILE_REQUIRED")

# F2: OPEN -> CLOSED needs an EXIT event (normal stop/target exit, no reconciliation required).
set_state_tx(c, "F1A", "OPEN", "RECONCILED", "2026-12-13 09:31+05:30")
expect_tx(c, "F2 reject: OPEN -> CLOSED without EXIT event",
          lambda: q(c, "UPDATE paper_positions SET state='CLOSED', closed_trade_id=%s, closed_at='2026-12-13 09:40+05:30' WHERE signal_key='F1A'",
                    (q(c, TRADE.format(k="F1A", d=F, dir="LONG", sig_t="2026-12-13 09:20+05:30", ent_t="2026-12-13 09:21+05:30", exit_t="2026-12-13 09:40+05:30", e=100, s=90, g=120, x=120, reason="TARGET", gp=20, np_=19.5))[0][0],)),
          "lacks its EXIT event")
check("F2 reject: no trade persisted by the refused close",
      q(c, "SELECT count(*) FROM paper_shadow_trades WHERE signal_id='F1A'")[0][0] == 0)
close_tx(c, "F1A", F, "LONG", "2026-12-13 09:20+05:30", "2026-12-13 09:21+05:30", "2026-12-13 09:40+05:30", 100, 90, 120, 120, "TARGET", 20, 19.5)
check("F2 accept: OPEN -> CLOSED with EXIT event", q(c, "SELECT state FROM paper_positions WHERE signal_key='F1A'")[0][0] == "CLOSED")

# F3: RECONCILE_REQUIRED -> CLOSED needs an EXIT event.
sig_insert("F3A", "2026-12-13 10:00+05:30")
open_tx(c, "F3A", F, "LONG", "2026-12-13 10:01+05:30", 100, 90, 120)
set_state_tx(c, "F3A", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 10:05+05:30")
expect_tx(c, "F3 reject: RECONCILE_REQUIRED -> CLOSED without EXIT event",
          lambda: q(c, TRADE.format(k="F3A", d=F, dir="LONG", sig_t="2026-12-13 10:00+05:30", ent_t="2026-12-13 10:01+05:30", exit_t="2026-12-13 10:20+05:30", e=100, s=90, g=120, x=120, reason="TARGET", gp=20, np_=19.5)) and
                    q(c, "UPDATE paper_positions SET state='CLOSED', closed_trade_id=(SELECT trade_id FROM paper_shadow_trades WHERE signal_id='F3A'), closed_at='2026-12-13 10:20+05:30' WHERE signal_key='F3A'"),
          "lacks its EXIT event")
close_tx(c, "F3A", F, "LONG", "2026-12-13 10:00+05:30", "2026-12-13 10:01+05:30", "2026-12-13 10:20+05:30", 100, 90, 120, 120, "TARGET", 20, 19.5)
check("F3 accept: RECONCILE_REQUIRED -> CLOSED with EXIT event", q(c, "SELECT state FROM paper_positions WHERE signal_key='F3A'")[0][0] == "CLOSED")

# Multiple legitimate events in one transaction: OPEN -> RR -> OPEN -> RR, then close.
sig_insert("F4A", "2026-12-13 11:00+05:30")
open_tx(c, "F4A", F, "LONG", "2026-12-13 11:01+05:30", 100, 90, 120)
with c.transaction():
    q(c, "UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='F4A'")
    ev(c, "F4A|RR|1", "F4A", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 11:02+05:30")
    q(c, "UPDATE paper_positions SET state='OPEN' WHERE signal_key='F4A'")
    ev(c, "F4A|RECON|1", "F4A", "RECONCILED", "OPEN", "2026-12-13 11:03+05:30")
    q(c, "UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='F4A'")
    ev(c, "F4A|RR|2", "F4A", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 11:04+05:30")
check("F multi-event accept: OPEN -> RR -> OPEN -> RR in one transaction", q(c, "SELECT state FROM paper_positions WHERE signal_key='F4A'")[0][0] == "RECONCILE_REQUIRED")
close_tx(c, "F4A", F, "LONG", "2026-12-13 11:00+05:30", "2026-12-13 11:01+05:30", "2026-12-13 11:30+05:30", 100, 90, 120, 120, "TARGET", 20, 19.5)

# Multi-step in one transaction: OPEN -> RR -> CLOSED, with RR and EXIT events.
sig_insert("F5A", "2026-12-13 12:00+05:30")
open_tx(c, "F5A", F, "LONG", "2026-12-13 12:01+05:30", 100, 90, 120)
with c.transaction():
    q(c, "UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='F5A'")
    ev(c, "F5A|RR|1", "F5A", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 12:02+05:30")
    tid5 = q(c, TRADE.format(k="F5A", d=F, dir="LONG", sig_t="2026-12-13 12:00+05:30", ent_t="2026-12-13 12:01+05:30", exit_t="2026-12-13 12:30+05:30", e=100, s=90, g=120, x=120, reason="TARGET", gp=20, np_=19.5))[0][0]
    q(c, "UPDATE paper_positions SET state='CLOSED', closed_trade_id=%s, closed_at='2026-12-13 12:30+05:30' WHERE signal_key='F5A'", (tid5,))
    ev(c, "F5A|EXIT|1", "F5A", "EXIT", "CLOSED", "2026-12-13 12:30+05:30", trade_id=tid5)
check("F multi-step accept: OPEN -> RR -> CLOSED in one transaction", q(c, "SELECT state FROM paper_positions WHERE signal_key='F5A'")[0][0] == "CLOSED")

# F6: OPEN -> ABANDONED is not a permitted transition, and an orphan ABANDONED event is refused.
sig_insert("F6A", "2026-12-13 13:00+05:30")
open_tx(c, "F6A", F, "LONG", "2026-12-13 13:01+05:30", 100, 90, 120)
inc6 = q(c, "INSERT INTO paper_feed_incidents (incident_key,session_date,incident_kind,incident_type,started_at) VALUES ('F6|RECON','2026-12-13','RECONCILIATION','POSITION_GAP','2026-12-13 13:02+05:30') RETURNING incident_id")[0][0]
def f6_direct_abandon():
    q(c, "UPDATE paper_feed_incidents SET status='RESOLVED', resolved_at='2026-12-13 13:10+05:30' WHERE incident_id=%s", (inc6,))
    q(c, "UPDATE paper_positions SET state='ABANDONED', closed_at='2026-12-13 13:10+05:30', abandoned_incident_id=%s WHERE signal_key='F6A'", (inc6,))
    ev(c, "F6A|ABANDONED|1", "F6A", "ABANDONED", "ABANDONED", "2026-12-13 13:10+05:30", details=GOOD)
expect_tx(c, "F6 reject: OPEN -> ABANDONED is not a permitted transition", f6_direct_abandon, "illegal position transition OPEN -> ABANDONED")
check("F6 reject: refused abandonment left the position OPEN", q(c, "SELECT state FROM paper_positions WHERE signal_key='F6A'")[0][0] == "OPEN")
check("F6 reject: no ABANDONED event persisted", q(c, "SELECT count(*) FROM paper_trade_events WHERE signal_key='F6A' AND event_type='ABANDONED'")[0][0] == 0)
expect_tx(c, "F7 reject: orphan ABANDONED event (no position transition)",
          lambda: ev(c, "F6A|ABANDONED|2", "F6A", "ABANDONED", "ABANDONED", "2026-12-13 13:11+05:30", details=GOOD),
          "lacks a matching position transition")

# Invalid transaction: a valid RR change and event, then an invalid close. Both must roll back.
def f8_partial():
    q(c, "UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='F6A'")
    ev(c, "F6A|RR|1", "F6A", "RECONCILE_REQUIRED", "RECONCILE_REQUIRED", "2026-12-13 13:12+05:30")
    q(c, "UPDATE paper_positions SET state='CLOSED' WHERE signal_key='F6A'")  # no trade: immediate CHECK refusal
expect_tx(c, "F8 reject: invalid transaction refused", f8_partial, "chk_paper_positions_closed_link")
check("F8 rollback: position change and event both rolled back",
      q(c, "SELECT state FROM paper_positions WHERE signal_key='F6A'")[0][0] == "OPEN"
      and q(c, "SELECT count(*) FROM paper_trade_events WHERE signal_key='F6A' AND event_key='F6A|RR|1'")[0][0] == 0)
close_tx(c, "F6A", F, "LONG", "2026-12-13 13:00+05:30", "2026-12-13 13:01+05:30", "2026-12-13 13:40+05:30", 100, 90, 120, 120, "TARGET", 20, 19.5)

# Terminal immutability for the new closed positions.
expect_error(c, "F terminal: CLOSED F1A cannot be reopened", "UPDATE paper_positions SET state='OPEN' WHERE signal_key='F1A'", "paper_append_only")
expect_error(c, "F terminal: CLOSED F5A cannot be deleted", "DELETE FROM paper_positions WHERE signal_key='F5A'", "paper_append_only")

# Late-arriving observation cannot change an abandoned position (D5A).
expect_error(c, "D-5 late observation refused on ABANDONED position", "UPDATE paper_positions SET last_observation_time='2026-12-12 16:00+05:30' WHERE signal_key='D5A'", "paper_append_only")

check("setup: no active positions remain", q(c, "SELECT count(*) FROM paper_positions WHERE state IN ('OPEN','RECONCILE_REQUIRED')")[0][0] == 0)
rc4, msg4 = psql_file(MIG + "007_paper_persistent_workflow_rollback.sql")
check("rollback applies when no active positions", rc4 == 0, msg4)

after = {r[0] for r in q(c, "SELECT table_name FROM information_schema.tables WHERE table_schema='public'")}
check("after rollback: all 007 tables removed", not any(t.startswith("paper_") and t != "paper_shadow_trades" for t in after), str(sorted(after)))
check("after rollback: guard function removed", q(c, "SELECT to_regprocedure('public.paper_append_only_guard()') IS NULL")[0][0] is True)
check("after rollback: transition functions removed",
      q(c, "SELECT to_regprocedure('public.paper_position_transition_check()') IS NULL AND to_regprocedure('public.paper_event_transition_check()') IS NULL")[0][0] is True)
check("after rollback: 006 trade rows retained (9: S1, S2, S6, D5A late, F1A, F3A, F4A, F5A, F6A)",
      q(c, "SELECT count(*) FROM paper_shadow_trades")[0][0] == 9, str(q(c, "SELECT count(*) FROM paper_shadow_trades")))
check("after rollback: instruments untouched", q(c, "SELECT count(*) FROM instruments")[0][0] == 1)
rc5, msg5 = psql_file(MIG + "007_paper_persistent_workflow_rollback.sql")
check("rollback re-runnable as no-op", rc5 == 0, msg5)
rc6, msg6 = psql_file(MIG + "007_paper_persistent_workflow.sql")
check("007 re-applies cleanly after rollback", rc6 == 0, msg6)
c.close()
failed = [n for n, ok in results if not ok]
print(f"\nTOTAL {len(results)}  PASSED {len(results)-len(failed)}  FAILED {len(failed)}")
sys.exit(1 if failed else 0)
