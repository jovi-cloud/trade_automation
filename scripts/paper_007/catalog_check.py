"""Disposable-cluster catalog verification for L10.4 migration 007.

Safety guards (checked before any DDL):
  * Connects only to 127.0.0.1:55432, the disposable cluster, as its own admin role.
  * Operates only on database `paper_test`. Never connects to trading_desk or as trading_app.
  * Never reads .env. Never grants privileges.

What it verifies:
  1. Migration 006 + instruments stub are the pre-state; a snapshot of the full public catalog is taken.
  2. verify_behaviour.py runs (apply, triggers, state updates, rollback, re-apply).
  3. The post-state catalog matches the EXPECTED specification below, written from the
     architecture design rather than copied from the SQL: every table, column (type,
     nullability, default, identity), primary/foreign/unique/check/not-null constraint,
     index (uniqueness, columns, predicate), trigger (timing, events, level) and function.
  4. Pre-existing objects (006, instruments stub) are unchanged by 007 (exact equality).
  5. Transaction consistency: a failing transaction leaves no partial position/event change;
     a committed one leaves both.
  6. Rollback restores the catalog to the pre-state exactly; re-apply restores the post-state exactly.

Run only after starting the disposable cluster (scripts/paper_007 README in the architecture doc).
"""
import re
import subprocess
import sys
import psycopg

PSQL = "C:/Program Files/PostgreSQL/18/bin/psql.exe"
BEHAVIOUR = "C:/Users/jovin/Projects/ai_trading_desk/scripts/paper_007/verify_behaviour.py"
PY = "C:/Users/jovin/Projects/ai_trading_desk/.venv/Scripts/python.exe"
MIG = "C:/Users/jovin/Projects/ai_trading_desk/migrations/"
HOST, PORT, ADMIN = "127.0.0.1", 55432, "paper_test_admin"
DB = "paper_test"

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, "" if ok else f"| {detail}")

def target_guard(conn):
    db, port = conn.execute("SELECT current_database(), inet_server_port()").fetchone()
    assert (db, port) == (DB, PORT), f"refusing: connected to {db}:{port}"

def admin_conn(dbname):
    return psycopg.connect(host=HOST, port=PORT, user=ADMIN, dbname=dbname, autocommit=True, connect_timeout=5)

def psql(path=None, sql=None):
    args = [PSQL, "-h", HOST, "-p", str(PORT), "-U", ADMIN, "-d", DB, "-v", "ON_ERROR_STOP=1", "-q"]
    args += ["-f", path] if path else ["-c", sql]
    r = subprocess.run(args, capture_output=True, text=True)
    return r.returncode, (r.stderr or r.stdout).strip()

# ---------------------------------------------------------------- snapshot
SNAP_SQL = {
 "columns": """
   SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull,
          pg_get_expr(d.adbin, d.adrelid), a.attidentity
   FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
   JOIN pg_namespace n ON n.oid = c.relnamespace
   LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
   WHERE n.nspname='public' AND c.relkind='r' AND a.attnum > 0 AND NOT a.attisdropped
   ORDER BY c.relname, a.attnum""",
 "constraints": """
   SELECT c.relname, con.conname, con.contype::text, pg_get_constraintdef(con.oid)
   FROM pg_constraint con JOIN pg_class c ON c.oid = con.conrelid
   JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname='public' ORDER BY 1, 2""",
 "indexes": """
   SELECT c.relname, i.relname, pg_get_indexdef(i.oid)
   FROM pg_index x JOIN pg_class i ON i.oid = x.indexrelid JOIN pg_class c ON c.oid = x.indrelid
   JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname='public' ORDER BY 1, 2""",
 "triggers": """
   SELECT c.relname, t.tgname, t.tgtype::int, p.proname
   FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_proc p ON p.oid = t.tgfoid
   JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname='public' AND NOT t.tgisinternal ORDER BY 1, 2""",
 "functions": """
   SELECT p.proname, pg_get_function_identity_arguments(p.oid), format_type(p.prorettype, NULL),
          l.lanname, p.prosrc
   FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace JOIN pg_language l ON l.oid = p.prolang
   WHERE n.nspname='public' ORDER BY 1""",
 "sequences": """
   SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname='public' AND c.relkind='S' ORDER BY 1""",
 "tables": """
   SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname='public' AND c.relkind='r' ORDER BY 1""",
}

def snapshot(conn):
    s = {}
    s["columns"] = {}
    for t, a, typ, nn, dflt, ident in conn.execute(SNAP_SQL["columns"]).fetchall():
        s["columns"].setdefault(t, []).append([a, typ, nn, dflt, ident or None])  # '' means not identity
    s["constraints"] = {f"{t}.{n}": [ct, d] for t, n, ct, d in conn.execute(SNAP_SQL["constraints"]).fetchall()}
    s["indexes"] = {n: [t, d] for t, n, d in conn.execute(SNAP_SQL["indexes"]).fetchall()}
    s["triggers"] = {f"{t}.{n}": [tg, f] for t, n, tg, f in conn.execute(SNAP_SQL["triggers"]).fetchall()}
    s["functions"] = {n: [a, r, l, src] for n, a, r, l, src in conn.execute(SNAP_SQL["functions"]).fetchall()}
    s["sequences"] = [r[0] for r in conn.execute(SNAP_SQL["sequences"]).fetchall()]
    s["tables"] = [r[0] for r in conn.execute(SNAP_SQL["tables"]).fetchall()]
    s["views"] = {r[0]: r[1] for r in conn.execute("SELECT c.relname, pg_get_viewdef(c.oid) FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname='public' AND c.relkind='v' ORDER BY 1").fetchall()}
    return s

# ---------------------------------------------------------------- expected specification (from the design)
TXT = lambda n: f"character varying({n})"
TS, NUM, BIG, DATE, JSON, CHR64 = ("timestamp with time zone", "numeric(18,4)", "bigint", "date", "jsonb", "character(64)")
NOW = "now()"
def col(name, typ, nn=True, dflt=None, ident=None):
    return [name, typ, nn, dflt, ident]
A = "a"  # GENERATED ALWAYS AS IDENTITY

EXPECTED_COLUMNS = {
 "paper_signals": [
   col("signal_key", TXT(128)), col("symbol", TXT(30)), col("session_date", DATE), col("direction", TXT(5)),
   col("signal_time", TS), col("registered_at", TS), col("stop_distance_points", NUM),
   col("target_distance_points", NUM), col("content_hash", CHR64), col("source", TXT(64)),
   col("created_at", TS, True, NOW)],
 "paper_signal_decisions": [
   col("decision_id", BIG, True, None, A), col("signal_key", TXT(128)), col("observation_time", TS),
   col("decision", TXT(12)), col("reason_code", TXT(64)), col("feed_state", TXT(40)),
   col("details", JSON, False), col("created_at", TS, True, NOW)],
 "paper_positions": [
   col("position_id", BIG, True, None, A), col("signal_key", TXT(128)), col("symbol", TXT(30)),
   col("session_date", DATE), col("direction", TXT(5)), col("state", TXT(24)), col("entry_time", TS),
   col("entry_price", NUM), col("stop_price", NUM), col("target_price", NUM),
   col("last_observation_time", TS), col("closed_trade_id", BIG, False), col("closed_at", TS, False), col("abandoned_incident_id", BIG, False),
   col("created_at", TS, True, NOW), col("updated_at", TS, True, NOW)],
 "paper_trade_events": [
   col("event_id", BIG, True, None, A), col("event_key", TXT(192)), col("signal_key", TXT(128)),
   col("event_type", TXT(40)), col("event_time", TS), col("state_after", TXT(24)),
   col("trade_id", BIG, False), col("details", JSON, False), col("created_at", TS, True, NOW)],
 "paper_runner_state": [
   col("session_date", DATE), col("symbol", TXT(30)), col("last_processed_bar_time", TS, False),
   col("feed_state", TXT(40), True, "'UNKNOWN'::character varying"),
   col("reconciliation_state", TXT(24), True, "'CLEAN'::character varying"),
   col("run_status", TXT(16), True, "'ACTIVE'::character varying"),
   col("created_at", TS, True, NOW), col("updated_at", TS, True, NOW)],
 "paper_feed_incidents": [
   col("incident_id", BIG, True, None, A), col("incident_key", TXT(192)), col("session_date", DATE),
   col("incident_kind", TXT(24)), col("incident_type", TXT(48)), col("started_at", TS),
   col("resolved_at", TS, False), col("status", TXT(12), True, "'OPEN'::character varying"),
   col("details", JSON, False), col("created_at", TS, True, NOW)],
 "paper_daily_reports": [
   col("session_date", DATE), col("unit", TXT(20), True, "'INDEX_POINTS'::character varying"),
   col("report_payload", JSON), col("source_fingerprint", CHR64), col("generated_at", TS, True, NOW)],
}

# (constraint name -> (type, [fragments that must appear in the normalised definition]))
EXPECTED_CONSTRAINTS = {
 "paper_signals": {
   "pk_paper_signals": ("p", ["PRIMARY KEY (signal_key)"]),
   "fk_paper_signals_symbol": ("f", ["FOREIGN KEY (symbol) REFERENCES instruments(symbol)"]),
   "uq_paper_signals_session_content": ("u", ["UNIQUE (session_date, content_hash)"]),
   "chk_paper_signals_symbol": ("c", ["symbol = 'NIFTY'"]),
   "chk_paper_signals_direction": ("c", ["'LONG'", "'SHORT'"]),
   "chk_paper_signals_distances": ("c", ["stop_distance_points > 0", "target_distance_points > 0"]),
   "chk_paper_signals_registered": ("c", ["registered_at >= signal_time"]),
 },
 "paper_signal_decisions": {
   "pk_paper_signal_decisions": ("p", ["PRIMARY KEY (decision_id)"]),
   "uq_paper_signal_decisions_signal": ("u", ["UNIQUE (signal_key)"]),
   "fk_paper_signal_decisions_signal": ("f", ["FOREIGN KEY (signal_key) REFERENCES paper_signals(signal_key)"]),
   "chk_paper_signal_decisions_decision": ("c", ["'ACCEPTED'", "'REJECTED'"]),
 },
 "paper_positions": {
   "pk_paper_positions": ("p", ["PRIMARY KEY (position_id)"]),
   "uq_paper_positions_signal": ("u", ["UNIQUE (signal_key)"]),
   "uq_paper_positions_closed_trade": ("u", ["UNIQUE (closed_trade_id)"]),
   "uq_paper_positions_abandoned_incident": ("u", ["UNIQUE (abandoned_incident_id)"]),
   "fk_paper_positions_signal": ("f", ["FOREIGN KEY (signal_key) REFERENCES paper_signals(signal_key)"]),
   "fk_paper_positions_symbol": ("f", ["FOREIGN KEY (symbol) REFERENCES instruments(symbol)"]),
   "fk_paper_positions_closed_trade": ("f", ["FOREIGN KEY (closed_trade_id) REFERENCES paper_shadow_trades(trade_id)"]),
   "fk_paper_positions_abandoned_incident": ("f", ["FOREIGN KEY (abandoned_incident_id) REFERENCES paper_feed_incidents(incident_id)"]),
   "chk_paper_positions_symbol": ("c", ["symbol = 'NIFTY'"]),
   "chk_paper_positions_direction": ("c", ["'LONG'", "'SHORT'"]),
   "chk_paper_positions_state": ("c", ["'OPEN'", "'RECONCILE_REQUIRED'", "'CLOSED'", "'ABANDONED'"]),
   "chk_paper_positions_closed_link": ("c", ["state = 'CLOSED'", "closed_trade_id IS NOT NULL", "closed_at IS NOT NULL"]),
   # Deferred constraint trigger: stored in pg_constraint with contype "t".
   "trg_paper_positions_abandonment_consistency": ("t", []),
   "trg_paper_positions_transition_events": ("t", []),
   "chk_paper_positions_abandoned": ("c", ["state = 'ABANDONED'", "abandoned_incident_id IS NOT NULL", "closed_at IS NOT NULL", "closed_trade_id IS NULL"]),
   "chk_paper_positions_levels": ("c", ["'LONG'", "stop_price < entry_price", "target_price > entry_price",
                                        "'SHORT'", "stop_price > entry_price", "target_price < entry_price"]),
 },
 "paper_trade_events": {
   "pk_paper_trade_events": ("p", ["PRIMARY KEY (event_id)"]),
   "uq_paper_trade_events_key": ("u", ["UNIQUE (event_key)"]),
   "fk_paper_trade_events_signal": ("f", ["FOREIGN KEY (signal_key) REFERENCES paper_signals(signal_key)"]),
   "fk_paper_trade_events_trade": ("f", ["FOREIGN KEY (trade_id) REFERENCES paper_shadow_trades(trade_id)"]),
   "chk_paper_trade_events_type": ("c", ["'ENTRY'", "'EXIT'", "'RECONCILE_REQUIRED'", "'RECONCILED'", "'RECOVERED'", "'ABANDONED'"]),
   "chk_paper_trade_events_state": ("c", ["'OPEN'", "'RECONCILE_REQUIRED'", "'CLOSED'", "'ABANDONED'"]),
   "chk_paper_trade_events_exit_trade": ("c", ["event_type = 'EXIT'", "trade_id IS NOT NULL"]),
   "trg_paper_trade_events_transition_consistency": ("t", []),
   "chk_paper_trade_events_type_state": ("c", ["'ENTRY'", "'RECONCILED'", "'EXIT'", "'ABANDONED'"]),
   "chk_paper_trade_events_abandoned_state": ("c", ["state_after = 'ABANDONED'", "event_type = 'ABANDONED'"]),
   "chk_paper_trade_events_abandon_audit": ("c", ["event_type <> 'ABANDONED'", "details ? 'operator_id'", "details ? 'reason_code'", "details ? 'reason_text'", "'PERSISTENT_NO_BARS'", "'UNRESOLVABLE_DATA_GAP'", "'OPERATOR_DECISION'"]),
 },
 "paper_runner_state": {
   "pk_paper_runner_state": ("p", ["PRIMARY KEY (session_date)"]),
   "fk_paper_runner_state_symbol": ("f", ["FOREIGN KEY (symbol) REFERENCES instruments(symbol)"]),
   "chk_paper_runner_state_symbol": ("c", ["symbol = 'NIFTY'"]),
   "chk_paper_runner_state_reconciliation": ("c", ["'CLEAN'", "'RECONCILE_REQUIRED'", "'RECONCILED'"]),
   "chk_paper_runner_state_run_status": ("c", ["'ACTIVE'", "'COMPLETED'", "'HALTED'"]),
 },
 "paper_feed_incidents": {
   "pk_paper_feed_incidents": ("p", ["PRIMARY KEY (incident_id)"]),
   "uq_paper_feed_incidents_key": ("u", ["UNIQUE (incident_key)"]),
   "chk_paper_feed_incidents_kind": ("c", ["'FEED_HEALTH'", "'RECONCILIATION'", "'DATA_QUALITY'"]),
   "chk_paper_feed_incidents_status": ("c", ["'OPEN'", "'RESOLVED'"]),
   "chk_paper_feed_incidents_resolution": ("c", ["status = 'RESOLVED'", "resolved_at IS NOT NULL"]),
   "chk_paper_feed_incidents_order": ("c", ["resolved_at >= started_at"]),
 },
 "paper_daily_reports": {
   "pk_paper_daily_reports": ("p", ["PRIMARY KEY (session_date)"]),
   "chk_paper_daily_reports_unit": ("c", ["unit = 'INDEX_POINTS'"]),
 },
}

# index name -> (unique, [columns], [predicate fragments or []])
EXPECTED_INDEXES = {
 "paper_signals": {
   "pk_paper_signals": (True, ["signal_key"], []),
   "uq_paper_signals_session_content": (True, ["session_date", "content_hash"], [])},
 "paper_signal_decisions": {
   "pk_paper_signal_decisions": (True, ["decision_id"], []),
   "uq_paper_signal_decisions_signal": (True, ["signal_key"], [])},
 "paper_positions": {
   "pk_paper_positions": (True, ["position_id"], []),
   "uq_paper_positions_signal": (True, ["signal_key"], []),
   "uq_paper_positions_closed_trade": (True, ["closed_trade_id"], []),
   "uq_paper_positions_abandoned_incident": (True, ["abandoned_incident_id"], []),
   "uq_paper_positions_one_active_per_symbol": (True, ["symbol"], ["'OPEN'", "'RECONCILE_REQUIRED'"]),
   "idx_paper_positions_session_state": (False, ["session_date", "state"], [])},
 "paper_trade_events": {
   "pk_paper_trade_events": (True, ["event_id"], []),
   "uq_paper_trade_events_key": (True, ["event_key"], []),
   "idx_paper_trade_events_signal": (False, ["signal_key", "event_id"], [])},
 "paper_runner_state": {
   "pk_paper_runner_state": (True, ["session_date"], [])},
 "paper_feed_incidents": {
   "pk_paper_feed_incidents": (True, ["incident_id"], []),
   "uq_paper_feed_incidents_key": (True, ["incident_key"], []),
   "uq_paper_feed_incidents_one_open": (True, ["session_date", "incident_kind", "incident_type"], ["'OPEN'"])},
 "paper_daily_reports": {
   "pk_paper_daily_reports": (True, ["session_date"], [])},
}

# trigger name -> (table, level, timing, events, function)
EXPECTED_TRIGGERS = {
 "trg_paper_signal_decisions_no_update_delete": ("paper_signal_decisions", "ROW", "BEFORE", {"UPDATE", "DELETE"}, "paper_append_only_guard"),
 "trg_paper_signal_decisions_no_truncate": ("paper_signal_decisions", "STATEMENT", "BEFORE", {"TRUNCATE"}, "paper_append_only_guard"),
 "trg_paper_trade_events_no_update_delete": ("paper_trade_events", "ROW", "BEFORE", {"UPDATE", "DELETE"}, "paper_append_only_guard"),
 "trg_paper_trade_events_no_truncate": ("paper_trade_events", "STATEMENT", "BEFORE", {"TRUNCATE"}, "paper_append_only_guard"),
 "trg_paper_signals_no_update_delete": ("paper_signals", "ROW", "BEFORE", {"UPDATE", "DELETE"}, "paper_append_only_guard"),
 "trg_paper_signals_no_truncate": ("paper_signals", "STATEMENT", "BEFORE", {"TRUNCATE"}, "paper_append_only_guard"),
 "trg_paper_positions_terminal_no_update_delete": ("paper_positions", "ROW", "BEFORE", {"UPDATE", "DELETE"}, "paper_append_only_guard"),
 "trg_paper_positions_no_truncate": ("paper_positions", "STATEMENT", "BEFORE", {"TRUNCATE"}, "paper_append_only_guard"),
 "trg_paper_positions_abandonment_consistency": ("paper_positions", "ROW", "AFTER", {"INSERT", "UPDATE"}, "paper_abandonment_consistency"),
 "trg_paper_positions_transition_events": ("paper_positions", "ROW", "AFTER", {"INSERT", "UPDATE"}, "paper_position_transition_check"),
 "trg_paper_trade_events_transition_consistency": ("paper_trade_events", "ROW", "AFTER", {"INSERT"}, "paper_event_transition_check"),
}
EXPECTED_FUNCTIONS = {
 "paper_append_only_guard": ("trigger", "plpgsql", ["RAISE EXCEPTION"]),
 "paper_abandonment_consistency": ("trigger", "plpgsql", ["lacks its ABANDONED event", "lacks a resolved RECONCILIATION incident"]),
 "paper_position_transition_check": ("trigger", "plpgsql", ["illegal position transition", "lacks its"]),
 "paper_event_transition_check": ("trigger", "plpgsql", ["lacks a matching position transition", "does not lead to"]),
}
EXPECTED_VIEWS = {
 "paper_abandoned_conflicts": ["p.state = 'ABANDONED'", "t.signal_id = p.signal_key"],
}
EXPECTED_SEQUENCES = {"paper_signal_decisions_decision_id_seq", "paper_positions_position_id_seq",
                      "paper_trade_events_event_id_seq", "paper_feed_incidents_incident_id_seq"}
EXPECTED_NEW_TABLES = set(EXPECTED_COLUMNS)

def norm_full(s):
    s = re.sub(r"::[a-z_ ]+", "", s)
    return re.sub(r"[()\s]", "", s).lower()

def norm_idx(s):
    s = re.sub(r"::[a-z_ ]+", "", s)
    return re.sub(r"\s", "", s).lower()

def decode_trigger(tgtype):
    level = "ROW" if tgtype & 1 else "STATEMENT"
    timing = "BEFORE" if tgtype & 2 else ("AFTER" if not tgtype & 64 else "INSTEAD")
    ev = set()
    if tgtype & 4: ev.add("INSERT")
    if tgtype & 8: ev.add("DELETE")
    if tgtype & 16: ev.add("UPDATE")
    if tgtype & 32: ev.add("TRUNCATE")
    return level, timing, ev

def check_expected_spec(post):
    fails = []
    tables = set(post["tables"])
    if tables != EXPECTED_NEW_TABLES | {"paper_shadow_trades", "instruments"}:
        fails.append(f"table set differs: extra={tables - EXPECTED_NEW_TABLES - {'paper_shadow_trades','instruments'}} missing={EXPECTED_NEW_TABLES - tables}")
    for t, exp_cols in EXPECTED_COLUMNS.items():
        got = post["columns"].get(t, [])
        if got != exp_cols:
            for i, (g, e) in enumerate(zip(got, exp_cols)):
                if g != e:
                    fails.append(f"{t} column #{i+1}: got {g} expected {e}")
            if len(got) != len(exp_cols):
                fails.append(f"{t}: column count {len(got)} != {len(exp_cols)}")
    # constraints: exact set per table (including NOT NULL constraints generated from the column spec)
    for t, exp_cons in EXPECTED_CONSTRAINTS.items():
        exp_nn = {f"{t}_{c[0]}_not_null": "n" for c in EXPECTED_COLUMNS[t] if c[2]}
        got = {n: (ct, d) for k, (ct, d) in ((k, v) for k, v in post["constraints"].items()) for n in [k.split(".", 1)[1]] if k.split(".", 1)[0] == t}
        got_names = set(got)
        exp_names = set(exp_cons) | set(exp_nn)
        if got_names != exp_names:
            fails.append(f"{t} constraint names differ: extra={got_names - exp_names} missing={exp_names - got_names}")
        for n, (ctype, frags) in exp_cons.items():
            if n in got:
                gct, gdef = got[n]
                if gct != ctype:
                    fails.append(f"{t}.{n}: type {gct} != {ctype}")
                for f in frags:
                    if norm_full(f) not in norm_full(gdef):
                        fails.append(f"{t}.{n}: definition lacks '{f}' (got {gdef})")
        for n in exp_nn:
            if n in got and got[n][0] != "n":
                fails.append(f"{t}.{n}: expected NOT NULL constraint")
    # indexes: exact set per table and property match
    for t, exp_idx in EXPECTED_INDEXES.items():
        got = {n: d for n, (tt, d) in post["indexes"].items() if tt == t}
        if set(got) != set(exp_idx):
            fails.append(f"{t} index names differ: extra={set(got) - set(exp_idx)} missing={set(exp_idx) - set(got)}")
        for n, (uniq, cols, preds) in exp_idx.items():
            if n not in got:
                continue
            d = got[n]
            if d.startswith("CREATE UNIQUE INDEX") != uniq:
                fails.append(f"{n}: uniqueness mismatch")
            if norm_idx("(" + ", ".join(cols) + ")") not in norm_idx(d):
                fails.append(f"{n}: columns {cols} not found in '{d}'")
            for p in preds:
                if norm_full(p) not in norm_full(d):
                    fails.append(f"{n}: predicate lacks {p}")
            if not preds and " WHERE " in d:
                fails.append(f"{n}: unexpected predicate")
    # triggers: exactly the expected set, with level/timing/events/function
    got_trg = {n.split(".", 1)[1]: (t_, tg, f) for n, (tg, f) in post["triggers"].items() for t_ in [n.split(".", 1)[0]]}
    if set(got_trg) != set(EXPECTED_TRIGGERS):
        fails.append(f"trigger set differs: extra={set(got_trg) - set(EXPECTED_TRIGGERS)} missing={set(EXPECTED_TRIGGERS) - set(got_trg)}")
    for name, (tbl, level, timing, events, fn_name) in EXPECTED_TRIGGERS.items():
        if name not in got_trg:
            continue
        t_, tg, f = got_trg[name]
        gl, gt, ge = decode_trigger(tg)
        if (t_, gl, gt, ge, f) != (tbl, level, timing, events, fn_name):
            fails.append(f"{name}: got table={t_} level={gl} timing={gt} events={sorted(ge)} fn={f}")
    # function
    if set(post["functions"]) != set(EXPECTED_FUNCTIONS):
        fails.append(f"function set differs: {sorted(post['functions'])}")
    for fname, (rtype, lang, frags) in EXPECTED_FUNCTIONS.items():
        fn = post["functions"].get(fname)
        if fn is None or fn[1] != rtype or fn[2] != lang or any(f not in fn[3] for f in frags):
            fails.append(f"function {fname} properties wrong: {fn and fn[1:3]}")
    # views: exact set and definition fragments
    if set(post["views"]) != set(EXPECTED_VIEWS):
        fails.append(f"view set differs: {sorted(post['views'])}")
    for vname, frags in EXPECTED_VIEWS.items():
        vdef = post["views"].get(vname, "")
        for f in frags:
            if norm_full(f) not in norm_full(vdef):
                fails.append(f"view {vname}: definition lacks '{f}'")
    # sequences: exactly the identity sequences of the four identity columns
    new_seq = set(post["sequences"]) - {s for s in post["sequences"] if s.startswith("paper_shadow_trades")}
    if new_seq != EXPECTED_SEQUENCES:
        fails.append(f"sequence set differs: extra={new_seq - EXPECTED_SEQUENCES} missing={EXPECTED_SEQUENCES - new_seq}")
    return fails

def pre_invariance(pre, post):
    """Every pre-existing object must be byte-identical in the post snapshot."""
    fails = []
    for t in pre["tables"]:
        if pre["columns"].get(t) != post["columns"].get(t):
            fails.append(f"existing table {t} columns changed")
    for k, v in pre["constraints"].items():
        if post["constraints"].get(k) != v:
            fails.append(f"existing constraint {k} changed")
    for k, v in pre["indexes"].items():
        if post["indexes"].get(k) != v:
            fails.append(f"existing index {k} changed")
    for k, v in pre["triggers"].items():
        if post["triggers"].get(k) != v:
            fails.append(f"existing trigger {k} changed")
    for k, v in pre["functions"].items():
        if post["functions"].get(k) != v:
            fails.append(f"existing function {k} changed")
    for k, v in pre["views"].items():
        if post["views"].get(k) != v:
            fails.append(f"existing view {k} changed")
    for s in pre["sequences"]:
        if s not in post["sequences"]:
            fails.append(f"existing sequence {s} removed")
    return fails

def main():
    adm = admin_conn("postgres")
    adm.execute(f"DROP DATABASE IF EXISTS {DB}")
    adm.execute(f"CREATE DATABASE {DB}")
    adm.close()
    conn = admin_conn(DB)
    target_guard(conn)
    conn.execute("CREATE TABLE instruments (symbol VARCHAR(30) PRIMARY KEY, exchange VARCHAR(10) NOT NULL, "
                 "instrument_type VARCHAR(20) NOT NULL, is_fno BOOLEAN NOT NULL, is_active BOOLEAN NOT NULL, "
                 "updated_at TIMESTAMPTZ NOT NULL)")
    conn.execute("INSERT INTO instruments VALUES ('NIFTY','NSE','INDEX',false,true,NOW())")
    rc, msg = psql(MIG + "006_paper_shadow_trades.sql")
    check("migration 006 applied to disposable DB (pre-state)", rc == 0, msg)
    pre = snapshot(conn)

    # Behaviour checks: apply, triggers, state updates, rollback, re-apply (38 checks).
    r = subprocess.run([PY, "-B", BEHAVIOUR], capture_output=True, text=True)
    print(r.stdout)
    check("behaviour script (38 checks) exits 0", r.returncode == 0, r.stderr[-400:])
    if r.returncode != 0:
        print("ABORT: behaviour stage failed; later stages depend on it")
        sys.exit(1)

    post = snapshot(conn)
    fails = check_expected_spec(post)
    check("post-007 catalog matches expected specification", not fails, "; ".join(fails[:8]))
    inv = pre_invariance(pre, post)
    check("pre-existing objects (006, instruments) unchanged by 007", not inv, "; ".join(inv[:8]))

    # Transaction consistency.
    conn.execute("INSERT INTO paper_signals (signal_key,symbol,session_date,direction,signal_time,registered_at,stop_distance_points,target_distance_points,content_hash,source) VALUES ('CAT1','NIFTY','2026-12-11','LONG','2026-12-11 09:20+05:30','2026-12-11 09:20+05:30',10,20,repeat('9',64),'cat')")
    conn.execute("INSERT INTO paper_signal_decisions (signal_key,observation_time,decision,reason_code,feed_state) VALUES ('CAT1','2026-12-11 09:21+05:30','ACCEPTED','OK','HEALTHY')")
    with conn.transaction():
        conn.execute("INSERT INTO paper_positions (signal_key,symbol,session_date,direction,state,entry_time,entry_price,stop_price,target_price,last_observation_time) VALUES ('CAT1','NIFTY','2026-12-11','LONG','OPEN','2026-12-11 09:21+05:30',100,90,120,'2026-12-11 09:21+05:30')")
        conn.execute("INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after) VALUES ('CAT1|ENTRY|1','CAT1','ENTRY','2026-12-11 09:21+05:30','OPEN')")

    def state_and_events():
        st = conn.execute("SELECT state FROM paper_positions WHERE signal_key='CAT1'").fetchone()[0]
        n = conn.execute("SELECT count(*) FROM paper_trade_events WHERE signal_key='CAT1' AND event_type='RECONCILE_REQUIRED'").fetchone()[0]
        return (st, n)

    # T1: state change + event, then a failure inside the transaction -> both absent.
    try:
        with conn.transaction():
            conn.execute("UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='CAT1'")
            conn.execute("INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after) VALUES ('CAT1|RECONCILE_REQUIRED|1','CAT1','RECONCILE_REQUIRED','2026-12-11 09:25+05:30','RECONCILE_REQUIRED')")
            raise RuntimeError("forced failure")
    except RuntimeError:
        pass
    check("tx: failed transaction leaves no partial state or event", state_and_events() == ("OPEN", 0), str(state_and_events()))

    # T2: the same change and event committed together -> both present.
    with conn.transaction():
        conn.execute("UPDATE paper_positions SET state='RECONCILE_REQUIRED' WHERE signal_key='CAT1'")
        conn.execute("INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after) VALUES ('CAT1|RECONCILE_REQUIRED|1','CAT1','RECONCILE_REQUIRED','2026-12-11 09:25+05:30','RECONCILE_REQUIRED')")
    check("tx: committed state change and event both persist", state_and_events() == ("RECONCILE_REQUIRED", 1), str(state_and_events()))

    # T3: an invalid close (no trade link) inside a transaction with its event -> refused, nothing persists.
    try:
        with conn.transaction():
            conn.execute("UPDATE paper_positions SET state='CLOSED' WHERE signal_key='CAT1'")
            conn.execute("INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after) VALUES ('CAT1|EXIT|bad','CAT1','EXIT','2026-12-11 09:30+05:30','CLOSED')")
        check("tx: invalid close refused", False, "statement succeeded")
    except psycopg.Error as e:
        check("tx: invalid close refused by constraint, nothing persisted",
              "chk_paper_positions_closed_link" in str(e) and state_and_events() == ("RECONCILE_REQUIRED", 1), str(e).splitlines()[0])

    # T4: legitimate close from RECONCILE_REQUIRED in ONE transaction: RECONCILED, trade, CLOSED, EXIT.
    with conn.transaction():
        conn.execute("UPDATE paper_positions SET state='OPEN' WHERE signal_key='CAT1'")
        conn.execute("INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after) VALUES ('CAT1|RECONCILED|1','CAT1','RECONCILED','2026-12-11 09:26+05:30','OPEN')")
        tid = conn.execute("INSERT INTO paper_shadow_trades (signal_id,symbol,session_date,direction,signal_time,entry_time,exit_time,entry_price,stop_price,target_price,exit_price,exit_reason,gross_points,cost_points,net_points) VALUES ('CAT1','NIFTY','2026-12-11','LONG','2026-12-11 09:20+05:30','2026-12-11 09:21+05:30','2026-12-11 09:40+05:30',100,90,120,120,'TARGET',20,0.5,19.5) RETURNING trade_id").fetchone()[0]
        conn.execute("UPDATE paper_positions SET state='CLOSED', closed_trade_id=%s, closed_at='2026-12-11 09:40+05:30' WHERE signal_key='CAT1'", (tid,))
        conn.execute("INSERT INTO paper_trade_events (event_key,signal_key,event_type,event_time,state_after,trade_id) VALUES ('CAT1|EXIT|1','CAT1','EXIT','2026-12-11 09:40+05:30','CLOSED',%s)", (tid,))
    check("tx: multi-step close persists position, trade and events together",
          conn.execute("SELECT p.state, t.exit_reason FROM paper_positions p JOIN paper_shadow_trades t ON t.trade_id=p.closed_trade_id WHERE p.signal_key='CAT1'").fetchone() == ("CLOSED", "TARGET"))

    # Rollback must restore the pre-007 catalog EXACTLY (the position is closed, so it is allowed).
    rc, msg = psql(MIG + "007_paper_persistent_workflow_rollback.sql")
    check("rollback 007 applied to disposable DB", rc == 0, msg)
    back = snapshot(conn)
    check("catalog after rollback equals pre-007 catalog exactly", back == pre,
          f"differs in: {[k for k in pre if pre[k] != back[k]]}")

    # Re-apply must restore the post-007 catalog EXACTLY (deterministic).
    rc, msg = psql(MIG + "007_paper_persistent_workflow.sql")
    check("007 re-applied to disposable DB", rc == 0, msg)
    again = snapshot(conn)
    check("catalog after re-apply equals first post-007 catalog exactly", again == post,
          f"differs in: {[k for k in post if post[k] != again[k]]}")
    fails2 = check_expected_spec(again)
    check("re-applied catalog matches expected specification", not fails2, "; ".join(fails2[:8]))

    conn.close()
    failed = [n for n, ok in results if not ok]
    print(f"\nTOTAL {len(results)}  PASSED {len(results) - len(failed)}  FAILED {len(failed)}")
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
