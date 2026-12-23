# L10.4.5 E1-R1: D8 Revised Execution Procedure (D8-R2 hardening)

Status: procedure and static SQL review only. **Neither SQL file has been executed against any database.** No production database was accessed, no production catalogue was read, no role was created, no permission was changed, no data was exported, and no migration was run. Final execution approval (G1) is pending. Loading into paper_test (G3) is separate and pending.

This revision supersedes the pre-flight and export SQL in the earlier D8 procedure. The earlier files are kept, unchanged, as `p1_p4_preflight_v1_superseded.sql` and `d8_export_v1_superseded.sql` in the scratchpad.

---

## Policy decision D8-P1: conservative access policy (approved)

Approved by the project owner. Recorded here; no SQL or procedure text was changed by this decision.

1. **Row-level security.** The export is refused if RLS is enabled or forced on `public.market_bars` (P-18).
2. **SECURITY DEFINER routines.** The export is refused if any executable SECURITY DEFINER routine exists in a user schema (P-20).
3. **Read scope.** The export is refused if the role has effective SELECT on any user-data relation other than `public.market_bars` (P-21).

Clarifications recorded with the approval:
- PostgreSQL system catalogues and the metadata needed for identity, privilege and security verification are permitted. The checks read them and do not treat them as user data.
- The read-scope rule applies to user-data relations. The SQL implements it by treating every relation outside `pg_catalog` and `information_schema` as user data. This is stricter than the policy text, because the SQL does not distinguish a metadata table from a data table. Narrowing it to exempt named metadata tables would be a separate policy decision.
- **Consequence for the DBA:** if the role can read `public.instruments`, or any other user table, the export is refused, even though the export does not read them. The DBA must scope the role to `market_bars` through a separately approved permission change before G1 can run. This procedure does not authorise that change.

Not authorised by this decision: production access, SQL execution, database role creation, permission changes, G3 paper_test loading, and any trading-engine work. Any future relaxation of these three refusals requires a separate, explicit policy decision.

Status: G1 remains pending final execution approval, after the DBA supplies the non-secret infrastructure details in section 3. G3 remains separately pending.

---

## 0. What is verified and what is proposed

| Item | Status |
|---|---|
| The v1 pre-flight and export files matched their recorded SHA-256 values before revision | **Verified** (file hash check, this stage) |
| The v2 SQL files were written, reviewed by reading, and hashed | **Verified** (file hash check, this stage) |
| The SQL has been parsed by a PostgreSQL grammar parser | **Not done.** No parser is installed in the project environment, and installing one was out of scope |
| The SQL has been run on any PostgreSQL server | **Not done.** Not run on production, on paper_test, or elsewhere |
| The catalogue functions used exist on PostgreSQL 16, 17 and 18 | **Proposed, from the PostgreSQL documentation as understood. Not verified against a server** |
| Each check detects the condition it names | **Proposed.** Each needs a test on a disposable server with a deliberately misconfigured role before it can be trusted |
| Checks that SQL cannot establish | Listed in section 4.2 as DBA attestation items |

Consequence: the SQL is a reviewed draft. It is not a security guarantee. Several properties depend on infrastructure, on the DBA's records, or on the contents of routines, and SQL cannot establish them.

---

## 1. Files and hashes

Location: `C:\Users\jovin\AppData\Local\Temp\claude\s\286781598395\scratchpad\d8\` (scratchpad; copy them to the export folder for execution).

| File | Version | SHA-256 |
|---|---|---|
| `p1_p4_preflight.sql` | v2 (current) | `eaf567317a26630d02d1ac02fdf9c14cac24e80ce765618024ea33f63080002d` |
| `d8_export.sql` | v2 (current) | `b48e4337a19e6d7e2a190e60e31b138cf39dbccf818ec430f5d41fbf1b65f63e` |
| `p1_p4_preflight_v1_superseded.sql` | v1 (superseded) | `57c00b61e2d8d22d9846f9a9dba484a32ecb41249928acc4ce56571a975da711` |
| `d8_export_v1_superseded.sql` | v1 (superseded) | `0e98a19c2ac0e6b2d0882692436202acc7c924ad68c7c53ba520af444599e959` |

The full text of the v2 files is in the appendices of this document. The operator must confirm that the copied files match these hashes before execution.

---

## 2. Approval gates

| Gate | Covers | State |
|---|---|---|
| G1 | One read-only aggregate extraction from production, using these files | **Pending final execution approval** |
| G2 | Using an existing read-only role, or creating one | Role not named. Creating `d8_export_ro` is **not** approved and must not be done |
| G3 | Loading the aggregate snapshot into paper_test | **Pending, separate** |

---

## 3. Fields the approver must supply (non-secret)

| psql variable | Meaning | Source |
|---|---|---|
| `expected_role` | Existing production login role for the export | DBA access register (not yet supplied) |
| `expected_database` | Production database name | Infrastructure inventory (not yet supplied) |
| `expected_system_id` | PostgreSQL system identifier (decimal) | DBA, from `pg_control_system()` or `pg_controldata` (not yet supplied) |
| `expected_server_addr` | Approved server IP address | Infrastructure inventory (not yet supplied) |
| `expected_server_port` | Approved server port | Infrastructure inventory (not yet supplied) |
| `expected_major_version` | 16, 17 or 18 | DBA (not yet supplied) |
| `expected_memberships` | Comma-separated roles the login role is allowed to belong to; empty if none | DBA attestation (not yet supplied) |
| `dba_attestation_id` | Reference of the DBA attestation covering section 4.2 | DBA (not yet supplied) |
| Operator | Named person who runs the commands | Change record (not yet supplied) |
| Run ID | `D8-EXPORT-20261210-01` (proposed) | Proposed |
| Export folder | New, empty folder outside the repository, for example `C:\Users\jovin\D8_exports\D8-EXPORT-20261210-01\` | Proposed; the operator creates it |

No password, DSN containing credentials, or account detail is part of this procedure. The operator supplies the password from their own password store.

---

## 4. Pre-flight checks

### 4.1 Automatic checks (performed by `p1_p4_preflight.sql`)

Each check raises an exception on failure. psql runs with `ON_ERROR_STOP`, so the export file never runs after a failed check.

| ID | What is checked | How |
|---|---|---|
| P-01 | DBA attestation reference is supplied | Non-empty variable |
| P-02 | Explicit role identity; no `SET ROLE` in effect | `current_user` and `session_user` equal the expected role |
| P-03 | Login role; no superuser, createdb, createrole, bypassrls or replication | `pg_roles` attributes |
| P-04 | Expected production database; never `paper_test` | `current_database()` |
| P-05 | Expected PostgreSQL system identifier | `pg_control_system()` |
| P-06 | Approved endpoint (address and port) | `inet_server_addr()`, `inet_server_port()`; NULL (Unix socket) refused |
| P-07 | TLS in use for this session | `pg_stat_ssl` for own backend |
| P-08 | Supported major version, and the approved one | `server_version_num`, limited to 16–18 |
| P-09 | Read-only transaction | `transaction_read_only` |
| P-10 | Every direct and transitive membership, of any kind (INHERIT or not, SET or not), is on the approved list; powerful roles are always refused | Recursive walk of `pg_auth_members`. Refused always: `pg_write_all_data`, `pg_read_all_data`, `pg_database_owner`, `pg_maintain`, `pg_execute_server_program`, `pg_read_server_files`, `pg_write_server_files`, `pg_signal_backend`, `pg_checkpoint`, `pg_create_subscription`, `pg_monitor` |
| P-11 | No CREATE on the database, on any user schema, or by PUBLIC | `has_database_privilege`, `has_schema_privilege`, `aclexplode` on ACLs |
| P-12 | Role does not own the database or schema `public`, and is not a member of their owners | `pg_has_role(..., 'MEMBER')` |
| P-13 | `public.market_bars` exists, is an ordinary table, is not a partition, and the role does not own it or belong to its owner | Schema-qualified `to_regclass`, `pg_class` |
| P-14 | SELECT is held; INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER are not; MAINTAIN is not (PostgreSQL 17+) | `has_table_privilege` (effective, incl. inheritance and PUBLIC); MAINTAIN checked dynamically |
| P-15 | No write-type column privilege; no PUBLIC column grant | `has_column_privilege` per column; `pg_attribute.attacl` |
| P-16 | No PUBLIC privilege of any kind on the table | `aclexplode(pg_class.relacl)`, grantee 0 |
| P-17 | Role holds USAGE on schema `public` | `has_schema_privilege` |
| P-18 | Row-level security is neither enabled nor forced on `market_bars`. **Refused if enabled**, because completeness cannot be established | `pg_class.relrowsecurity`, `relforcerowsecurity` |
| P-19 | No non-view rule on `market_bars`; no dependent view writable by the role or PUBLIC | `pg_rewrite`, `pg_depend` |
| P-20 | No executable SECURITY DEFINER routine in user schemas. **Refused if any exists**, because their bodies are not inspected | `pg_proc.prosecdef`, `has_function_privilege` |
| P-21 | Across the database: no write privilege on any other user relation or sequence; no MAINTAIN (17+); **no SELECT on any other user relation** (scope the role to `market_bars`) | `has_table_privilege`, `has_sequence_privilege` |

Transaction and identity settings enforced by the export file (gate 2):
- `REPEATABLE READ READ ONLY`;
- `statement_timeout` = 60s;
- `lock_timeout` = 3s;
- `search_path` pinned to `pg_catalog`, with `public.market_bars` schema-qualified in every reference, so a temporary table cannot shadow the source table.

### 4.2 Checks that SQL cannot establish: DBA attestation required

The DBA must attest each item in writing, and cite the attestation reference in `dba_attestation_id`.

| # | Item | Why SQL cannot establish it |
|---|---|---|
| A-1 | The approved endpoint is a direct connection to the approved server, with no pooler or proxy that changes the server identity | A pooler can present its own address |
| A-2 | `pg_hba.conf` restricts this role to the operator's network path and requires TLS | Server configuration file, not visible through SQL |
| A-3 | `default_transaction_read_only = on` is set for the role | Not enforced by the pre-flight; it is a setting the DBA controls |
| A-4 | No row-level security policy is needed for completeness, or RLS is disabled by a documented, approved change (the SQL refuses if RLS is on; this attests the reason) | Policy intent is a business decision |
| A-5 | The bodies of SECURITY DEFINER routines in user schemas are reviewed, or the role cannot execute them (SQL refuses if it can) | SQL cannot read or analyse routine bodies |
| A-6 | No event trigger or database-level hook writes on the read path | Not checked by the pre-flight |
| A-7 | `pg_catalog` and system schemas were not reviewed for SECURITY DEFINER functions executable by PUBLIC | The pre-flight excludes system schemas |
| A-8 | The role's membership list is the approved list, and the roles it holds are non-powerful (SQL refuses any unlisted or powerful role) | Policy decision |
| A-9 | Role password, rotation and login restrictions (`VALID UNTIL`, connection limit) are per policy | Not in the pre-flight |
| A-10 | Audit logging of this session is enabled | Not checked |
| A-11 | Independent expected row count for NIFTY 1m bars from 2026-07-01 to 2027-01-31, from ingestion records (see I-12) | SQL cannot know the expected count |
| A-12 | The operator's export folder is local, not synchronised to any shared location | Operating-system fact |
| A-13 | The system identifier was recorded from the approved server, not from a copy | Infrastructure record |

### 4.3 Failure conditions

Stop the procedure, and do not proceed to any later step, if any of the following occurs:
1. Any automatic check P-01 to P-21 raises an exception.
2. Any DBA attestation item is missing, unsigned, or inconsistent with the other records.
3. `psql` reports any error, or any statement exceeds its timeout.
4. The export file reports that the pre-flight has not passed in the session (gate 1).
5. The export gate 2 reports a changed setting or a privilege.
6. Any integrity check I-1 to I-12 fails (section 5).
7. The copied files do not match the hashes in section 1.
8. The export folder is not empty, or is shared.

Do not work around a failure by changing a check, by granting a privilege, or by altering a role during the run.

---

## 5. Export and integrity checks

### 5.1 Export scope

- Symbol `NIFTY`, timeframe `1m`, `bar_time` from 2026-07-01 00:00 IST to 2027-02-01 00:00 IST (exclusive).
- Grouped by IST trading date.
- Anomaly window 15:15–15:29 (`15:15:00` to `15:29:59`); control window 15:00–15:14.
- Flat bars: `open = high = low = close`.
- Outputs: one aggregate CSV and one manifest-count CSV. **No bar-level rows, no volume, no other table.**

### 5.2 Output format

`d8_daily_aggregates.csv`, header exactly:

```
trade_date,weekday,total_bars,incomplete_bars,non_kite_historical_bars,anomaly_window_bars,anomaly_window_distinct_minutes,anomaly_flat_bars,first_flat_time,last_flat_time,control_window_bars,control_flat_bars
```

`d8_manifest_counts.csv`, header exactly: `total_bars_all,date_count,date_min,date_max`.

CSV written by PostgreSQL `COPY ... TO STDOUT WITH (FORMAT csv, HEADER true)`; dates ISO; times `HH:MI:SS` text; empty field for a NULL time.

### 5.3 Integrity checks

| ID | Rule | Automatic? |
|---|---|---|
| I-1 | Header equals the exact list in 5.2 | Operator, locally |
| I-2 | Row count of the aggregate equals `date_count` | Operator and paper_test |
| I-3 | `sum(total_bars)` equals `total_bars_all` | Operator and paper_test |
| I-4 | Dates strictly increasing and unique; min and max equal `date_min` and `date_max` | paper_test |
| I-5 | `anomaly_window_bars = anomaly_window_distinct_minutes` | paper_test, table CHECK |
| I-6 | `0 <= anomaly_window_distinct_minutes <= 15` and `0 <= control_window_bars <= 15` | paper_test, table CHECK |
| I-7 | `anomaly_flat_bars <= anomaly_window_bars`; `control_flat_bars <= control_window_bars` | paper_test, table CHECK |
| I-8 | Flat count is positive if and only if both flat times are present, and both lie in 15:15:00–15:29:59 | paper_test, table CHECK |
| I-9 | `incomplete_bars <= total_bars`; `non_kite_historical_bars <= total_bars` | paper_test, table CHECK |
| I-10 | SHA-256 of each file equals the operator's manifest | Operator |
| I-11 | Calendar cross-check: rows on weekends or holidays absent or zero, against the calendar **as reviewed**. Informational until the calendar is reviewed and committed | Informational |
| I-12 | `total_bars_all` equals the independent expected count (A-11). **New in D8-R2.** Mismatch blocks use of the snapshot | DBA attestation |

I-1 to I-11 are unchanged from the earlier procedure, and no integrity rule has been weakened.

### 5.4 Snapshot integrity verification

1. The operator computes SHA-256 for both CSV files and writes `d8_manifest.json`: run ID; operator; approver; start and finish times (UTC); database name and system identifier as checked by P-04 and P-05; server version; role; the two file hashes; row counts; the two SQL file hashes (section 1); and the psql client version. The manifest must contain no credential, host address, or connection string.
2. Run I-1 to I-10 on the operator's machine before anything leaves it.
3. Only after G3 approval: load the aggregate into paper_test and rerun I-2 to I-9 against the loaded table (section 6 of the earlier procedure, unchanged).
4. paper_test cannot recompute the aggregate, because it holds no bars. The aggregate's correctness rests on the pre-flight, the export, the manifest, and I-12.

---

## 6. Supported versions and compatibility

- **Supported:** PostgreSQL 16, 17 and 18. P-08 refuses any other major version.
- **Basis:** the catalogue functions used (`pg_control_system`, `pg_stat_ssl`, `pg_has_role`, `has_table_privilege`, `has_column_privilege`, `has_schema_privilege`, `has_database_privilege`, `has_sequence_privilege`, `has_function_privilege`, `aclexplode`, `pg_auth_members`, `pg_rewrite`, `pg_depend`) are present in these versions, according to the PostgreSQL documentation as understood. **This has not been verified against a server.**
- **Version-specific code:** the `MAINTAIN` privilege and `pg_maintain` role exist from PostgreSQL 17. The `MAINTAIN` checks run only when the server is 17 or later, and use dynamic SQL so that PostgreSQL 16 does not attempt the call.
- **Membership walk:** deliberately counts every membership regardless of its INHERIT or SET options. This avoids depending on the `inherit_option` column, which exists only in newer versions, and it is conservative.
- **Not supported:** PostgreSQL 15 and earlier, and 19 and later, which have not been assessed.
- **Client:** the operator must use a psql client version compatible with the server. Record it in the manifest.

---

## 7. Responsibilities

| Party | Responsibility |
|---|---|
| Project owner (approver) | Gives G1 and G2 decisions; supplies the non-secret values in section 3; approves G3 separately |
| DBA | Supplies the role, database name, system identifier, endpoint and major version from authorised records; verifies the role as in section 8; signs the attestation items in section 4.2 |
| Operator (named) | Copies the files and checks their hashes; runs the commands on production in the order in section 9; keeps the manifest; performs I-1 to I-11 locally |
| Claude | Prepared the files and this procedure. Runs nothing against production. Does not request or receive credentials |

---

## 8. DBA verification checklist (catalogue reads by the DBA, not by Claude)

The DBA may use the same catalogue queries as the automatic checks, in the DBA's own session, and must record the results. Any finding that would fail P-01 to P-21 stops the procedure.

1. Role attributes: `rolsuper`, `rolcreatedb`, `rolcreaterole`, `rolbypassrls`, `rolreplication` false; `rolcanlogin` true; `rolconnlimit` and `VALID UNTIL` as per policy.
2. Full membership closure (recursive over `pg_auth_members`), listing each role, and whether any is powerful (section 4.1, P-10).
3. Effective table privileges on `public.market_bars` for the role, including via PUBLIC and inherited roles, for every privilege type.
4. Column-level grants and any PUBLIC grant.
5. Ownership of the table, schema `public` and the database, and membership of those owners.
6. Schema CREATE for the role and PUBLIC, across user schemas.
7. RLS status (`relrowsecurity`, `relforcerowsecurity`) and policies on `market_bars`.
8. Rules on `market_bars` other than `_RETURN`, and views depending on it, with their privileges.
9. SECURITY DEFINER routines in user schemas executable by the role, and their owners; the bodies of any such routines must be reviewed (A-5).
10. Database-wide: every user relation and sequence with a write privilege, and every user relation the role can read.
11. `pg_hba.conf` rules for the role (A-2).
12. `default_transaction_read_only` and any per-role or per-database settings (`pg_db_role_setting`).
13. The expected row count (A-11) and the system identifier (A-13), from independent records.

Scoping: if the role can read tables other than `market_bars`, P-21 refuses. The DBA must scope the role to `market_bars` before execution, through a separately approved change. This procedure does not change permissions.

---

## 9. Safe execution sequence (after G1 and G2 approval)

1. Confirm the approved role name, database name, system identifier, endpoint, major version and membership list in writing from the DBA records (section 3, section 8).
2. Create a new, empty export folder. Copy the two v2 SQL files into it. Confirm the hashes in section 1.
3. Confirm psql client version (`psql --version`) and record it.
4. Open **one** psql session with the variables. Run both files in order, with `ON_ERROR_STOP` on:

   ```powershell
   psql "host=<HOST> port=<PORT> dbname=<DATABASE> user=<ROLE> sslmode=require connect_timeout=5" -v ON_ERROR_STOP=1 -v expected_role=<ROLE> -v expected_database=<DATABASE> -v expected_system_id=<SYSTEM_ID> -v expected_server_addr=<IP> -v expected_server_port=<PORT> -v expected_major_version=<16|17|18> -v expected_memberships=<COMMA_LIST_OR_EMPTY> -v dba_attestation_id=<ATTESTATION_REF> -f p1_p4_preflight.sql -f d8_export.sql
   ```

   The `-v` values are supplied on the command line and are not written to any file. The host, port and IP are non-secret; the password is supplied through the operator's own password store.
5. If the pre-flight fails, stop. Do not run the export. Record the exception text and the time.
6. If the export completes, confirm that two files exist and that psql reported no error.
7. Run I-1 to I-10 locally. Record the results.
8. Write `d8_manifest.json`. Keep the export folder as it is. Do not copy it to a shared location.
9. Report the results to the approver. Do not load into paper_test until G3 is approved.

---

## 10. Limitations and residual risks

1. **Not executed.** No check has been run against a real server. The first run against a disposable server with a deliberately misconfigured role is needed to confirm each check fails when it should.
2. **Not parsed.** No grammar parser has checked the SQL. Syntax was reviewed by reading only.
3. **Conservative refusals.** RLS, SECURITY DEFINER routines, any extra membership, and any read access to other tables will block the export. These are intended, but the owner may find some of them too strict for this server.
4. **Routine bodies and policy intent are not verified by SQL** (A-4, A-5, A-7).
5. **Infrastructure facts are not verified by SQL** (A-1, A-2, A-12, A-13).
6. **Completeness depends on I-12** and the DBA's independent count, not on the SQL.
7. **The aggregate cannot be recomputed in paper_test**, because no bars are loaded there.
8. **Calendar is unreviewed** (I-11 informational).
9. **Scratchpad files may be cleared.** Copy the final files to a durable location with their hashes before execution.
10. **Supported versions are 16 to 18**, from documentation as understood, not verified on a server.

---

## 11. Items requiring approval

1. **G1:** the final execution of these v2 files, for one read-only aggregate extraction, by the named operator.
2. **G2:** the role. An existing approved role must be named and verified (section 8). Creating a role is not authorised.
3. **Non-secret values** in section 3, from the DBA records.
4. **Policy choices** the refusals depend on: whether RLS, SECURITY DEFINER routines, and extra memberships are acceptable for this role, and whether the role must be scoped to `market_bars` before execution.
5. **G3:** loading the aggregate into paper_test. Separate, and pending.

---

## 12. DBA request and consolidated checklist (final documentation, D8-R3)

Status: **G1 PENDING** final execution approval. **G3 PENDING**, separately. Nothing in this section authorises production access, SQL execution, role creation, permission changes, data loading, calendar changes, or trading-engine changes.

Policy in force: D8-P1 (section "Policy decision D8-P1"). Existing v2 SQL hashes unchanged: pre-flight `eaf567317a26630d02d1ac02fdf9c14cac24e80ce765618024ea33f63080002d`; export `b48e4337a19e6d7e2a190e60e31b138cf39dbccf818ec430f5d41fbf1b65f63e`.

### 12.1 Request to the DBA (text to send)

> One-time, read-only aggregate extraction from production `public.market_bars`, for validation of a historical market-data quality pattern. No raw market data will be exported. Please provide, from authorised records, the items marked DBA in the checklist below, and sign the attestation. No database role or permission is to be created or changed under this request; any such change needs a separate approval.

### 12.2 Consolidated checklist of values and attestations

Legend: **DBA** = must be confirmed by the DBA from authorised records or attested in writing. **OP** = supplied by the operator or approver. **AUTO** = checked by the pre-flight SQL.

**A. Non-secret values**

| # | Item | Used as | Source | Confirmed by | State |
|---|---|---|---|---|---|
| V-1 | Existing approved read-only login role | `expected_role` | DBA access register | DBA | Not supplied |
| V-2 | Production database name | `expected_database` | Infrastructure inventory | DBA | Not supplied |
| V-3 | PostgreSQL system identifier (decimal) | `expected_system_id` | `pg_control_system()` or `pg_controldata`, DBA | DBA | Not supplied |
| V-4 | Approved server IP address | `expected_server_addr` | Infrastructure inventory | DBA | Not supplied |
| V-5 | Approved server port | `expected_server_port` | Infrastructure inventory | DBA | Not supplied |
| V-6 | PostgreSQL major version (16, 17 or 18) | `expected_major_version` | DBA | DBA | Not supplied |
| V-7 | Approved membership list (empty if none) | `expected_memberships` | DBA attestation (item A-8) | DBA | Not supplied |
| V-8 | Attestation reference | `dba_attestation_id` | DBA | DBA | Not supplied |
| V-9 | Independent expected NIFTY 1m bar count, 2026-07-01 to 2027-01-31 | I-12 comparison | Ingestion records | DBA | Not supplied |
| V-10 | Change-record or approval reference | Manifest | Change record | OP / approver | Not supplied |
| V-11 | Authorised operator (named) | Manifest, responsibilities | Change record | OP / approver | Not supplied |
| V-12 | Run ID | Manifest | Proposed `D8-EXPORT-20261210-01` | OP | Proposed |
| V-13 | Export folder (new, empty, local) | Output location | Operator | OP | Proposed |
| V-14 | psql client version | Manifest | Operator | OP | Not recorded |

**B. DBA attestations (written, signed, referenced by V-8)**

| # | Attestation | Policy basis | Confirmed by | State |
|---|---|---|---|---|
| A-1 | Endpoint is direct to the approved server; no pooler or proxy changes server identity | Identity | DBA | Not attested |
| A-2 | `pg_hba.conf` restricts the role to the operator's network path and requires TLS | Access | DBA | Not attested |
| A-3 | TLS is in use for this role's sessions | Transport | DBA | Not attested |
| A-4 | `default_transaction_read_only = on` is set for the role (and any per-database setting) | Read-only | DBA | Not attested |
| A-8 | Approved role memberships are exactly V-7; none is powerful | Memberships | DBA | Not attested |
| A-9 | Login policy: `VALID UNTIL`, connection limit, password rotation per policy | Access | DBA | Not attested |
| A-10 | Session audit logging enabled | Audit | DBA | Not attested |
| A-13 | System identifier (V-3) recorded from the approved server, not a copy | Identity | DBA | Not attested |

**C. DBA confirmations under D8-P1 (policy items 1–3), each a separate statement**

| # | Confirmation | Policy basis | Confirmed by | State |
|---|---|---|---|---|
| C-1 | **RLS status:** whether RLS is enabled or forced on `public.market_bars`. Expected: not enabled. If enabled, the export is refused (P-18) | D8-P1 item 1 | DBA | Not confirmed |
| C-2 | **SECURITY DEFINER routines:** a list of every executable SECURITY DEFINER routine in user schemas. Expected: none. Any listed routine blocks the export (P-20) | D8-P1 item 2 | DBA | Not confirmed |
| C-3 | **Read scope:** the role's effective SELECT on user-data relations. Expected: `public.market_bars` only. **Any access beyond it must be disclosed, and blocks the export (P-21). Scoping the role to `market_bars` is a permission change requiring separate approval** | D8-P1 item 3 | DBA | Not confirmed |
| C-4 | **Write privileges:** none on `public.market_bars` or any other user relation or sequence, direct or inherited, including via PUBLIC | Read-only | DBA | Not confirmed |
| C-5 | **Ownership:** the role owns neither the database, schema `public`, nor `market_bars`, and is not a member of their owners | Ownership | DBA | Not confirmed |

**D. Automatic pre-flight checks (AUTO, performed by `p1_p4_preflight.sql` at run time)**

P-01 to P-21, as listed in section 4.1. These are not DBA items, but the DBA's C-1 to C-5 must agree with them. Any disagreement stops the procedure.

**E. Approvals and gates**

| Gate | Covers | State |
|---|---|---|
| G1 | One read-only aggregate extraction using the v2 files, after V-1 to V-14 and A-1 to A-13 and C-1 to C-5 are supplied | **PENDING** final execution approval |
| G2 | Use of an existing role. Creating a role is not authorised | Role not named |
| G3 | Loading the aggregate into paper_test | **PENDING, separate** |

### 12.3 Order of operations

1. DBA supplies V-1 to V-9, C-1 to C-5 and A-1 to A-13 from authorised records.
2. Any access to user-data relations beyond `market_bars` (C-3) is resolved by a separate, approved permission change before G1. This procedure does not make that change.
3. Approver confirms V-10 and V-11 and gives G1 in writing.
4. Operator follows section 9. Nothing else runs against production.
5. G3 is requested separately, after G1 results are reviewed.

## Appendix A: `p1_p4_preflight.sql` (v2, verbatim)

```sql
-- D8-R2 pre-flight. READ ONLY. Static review version; NOT executed against any database.
-- Runs in its own read-only transaction and COMMITs. Any refusal raises an exception, and
-- ON_ERROR_STOP stops psql before the export file runs.
--
-- Required psql variables (no defaults; psql refuses to run if one is missing):
--   expected_role          production login role name (non-secret)
--   expected_database      production database name (must not be paper_test)
--   expected_system_id     PostgreSQL system identifier (decimal)
--   expected_server_addr   approved server IP address (no hostname, no credentials)
--   expected_server_port   approved server port
--   expected_major_version PostgreSQL major version, one of 16, 17, 18
--   expected_memberships   comma-separated roles the login role is ALLOWED to belong to (may be empty)
--   dba_attestation_id     DBA attestation reference that covers the DBA-only checks (non-empty)
--
-- Supported server versions: PostgreSQL 16, 17 and 18 only (see the procedure document).

\set ON_ERROR_STOP on

SELECT set_config('d8.expected_role',          :'expected_role',          false) AS cfg_role,
       set_config('d8.expected_database',      :'expected_database',      false) AS cfg_db,
       set_config('d8.expected_system_id',     :'expected_system_id',     false) AS cfg_sysid,
       set_config('d8.expected_server_addr',   :'expected_server_addr',   false) AS cfg_addr,
       set_config('d8.expected_server_port',   :'expected_server_port',   false) AS cfg_port,
       set_config('d8.expected_major_version', :'expected_major_version', false) AS cfg_major,
       set_config('d8.expected_memberships',   :'expected_memberships',   false) AS cfg_memb,
       set_config('d8.dba_attestation_id',     :'dba_attestation_id',     false) AS cfg_att;

-- Pre-flight transaction. Read only, bounded, with a pinned search_path.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '3s';
SET LOCAL search_path = pg_catalog;

DO $preflight$
DECLARE
    v_role       text := current_setting('d8.expected_role');
    v_db         text := current_database();
    v_rel        oid;
    v_relkind    "char";
    v_ispart     boolean;
    v_rls        boolean;
    v_rls_force  boolean;
    v_granted    text;
    v_unexpected text;
    v_powerful   text;
    v_allowed    text[];
    v_sysid      bigint;
    v_major      int;
    v_ssl        boolean;
    v_count      bigint;
    v_db_owner   oid;
    v_ns_owner   oid;
    v_tbl_owner  oid;
    v_col        record;
    v_view       record;
    v_pubpriv    text;
    v_flag       boolean;
BEGIN
    -- ---------------------------------------------------------------- P-01 attestation reference present
    IF coalesce(current_setting('d8.dba_attestation_id', true), '') = '' THEN
        RAISE EXCEPTION 'P-01 refused: no DBA attestation reference supplied';
    END IF;

    -- ---------------------------------------------------------------- P-02 explicit role identity, no SET ROLE
    IF current_user <> v_role OR session_user <> v_role THEN
        RAISE EXCEPTION 'P-02 refused: current_user=% session_user=% expected=%', current_user, session_user, v_role;
    END IF;

    -- ---------------------------------------------------------------- P-03 role attributes
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role AND rolcanlogin) THEN
        RAISE EXCEPTION 'P-03 refused: role is not a login role';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role
               AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls OR rolreplication)) THEN
        RAISE EXCEPTION 'P-03 refused: role has superuser, createdb, createrole, bypassrls or replication';
    END IF;

    -- ---------------------------------------------------------------- P-04 expected database, never paper_test
    IF v_db = 'paper_test' OR v_db <> current_setting('d8.expected_database') THEN
        RAISE EXCEPTION 'P-04 refused: database % is not the approved production database', v_db;
    END IF;

    -- ---------------------------------------------------------------- P-05 expected server by system identifier
    SELECT system_identifier INTO v_sysid FROM pg_control_system();
    IF v_sysid::text <> current_setting('d8.expected_system_id') THEN
        RAISE EXCEPTION 'P-05 refused: system identifier mismatch';
    END IF;

    -- ---------------------------------------------------------------- P-06 approved endpoint (address and port)
    IF inet_server_addr() IS NULL
       OR inet_server_addr() <> current_setting('d8.expected_server_addr')::inet
       OR inet_server_port() <> current_setting('d8.expected_server_port')::int THEN
        RAISE EXCEPTION 'P-06 refused: connected endpoint is not the approved server address and port';
    END IF;

    -- ---------------------------------------------------------------- P-07 TLS in use for this backend
    SELECT ssl INTO v_ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid();
    IF v_ssl IS DISTINCT FROM true THEN
        RAISE EXCEPTION 'P-07 refused: session is not using TLS';
    END IF;

    -- ---------------------------------------------------------------- P-08 supported major version
    v_major := current_setting('server_version_num')::int / 10000;
    IF v_major <> current_setting('d8.expected_major_version')::int OR v_major NOT IN (16, 17, 18) THEN
        RAISE EXCEPTION 'P-08 refused: server major version % is not the approved supported version', v_major;
    END IF;

    -- ---------------------------------------------------------------- P-09 read-only transaction
    IF current_setting('transaction_read_only') <> 'on' THEN
        RAISE EXCEPTION 'P-09 refused: transaction is not read only';
    END IF;

    -- ---------------------------------------------------------------- P-10 memberships, recursive, all kinds
    -- Every direct and transitive membership is counted, whatever its INHERIT or SET options.
    -- This is deliberately conservative and works on PostgreSQL 14 and later.
    SELECT s.list INTO v_granted FROM (
        WITH RECURSIVE granted(roleid, rolname) AS (
            SELECT m.roleid, r.rolname
            FROM pg_auth_members m
            JOIN pg_roles r ON r.oid = m.roleid
            WHERE m.member = (SELECT oid FROM pg_roles WHERE rolname = v_role)
          UNION
            SELECT m.roleid, r.rolname
            FROM pg_auth_members m
            JOIN pg_roles r ON r.oid = m.roleid
            JOIN granted g ON m.member = g.roleid
        )
        SELECT COALESCE(string_agg(rolname, ',' ORDER BY rolname), '') AS list FROM granted
    ) s;

    v_allowed := COALESCE(string_to_array(NULLIF(current_setting('d8.expected_memberships'), ''), ','), ARRAY[]::text[]);

    -- Roles that are never acceptable, even if listed as allowed.
    SELECT string_agg(g, ',' ORDER BY g) INTO v_powerful
    FROM unnest(string_to_array(NULLIF(v_granted, ''), ',')) AS g
    WHERE g = ANY (ARRAY['pg_write_all_data', 'pg_read_all_data', 'pg_database_owner', 'pg_maintain',
                         'pg_execute_server_program', 'pg_read_server_files', 'pg_write_server_files',
                         'pg_signal_backend', 'pg_checkpoint', 'pg_create_subscription', 'pg_monitor']);
    IF v_powerful IS NOT NULL THEN
        RAISE EXCEPTION 'P-10 refused: role is a member of powerful role(s): %', v_powerful;
    END IF;

    SELECT string_agg(g, ',' ORDER BY g) INTO v_unexpected
    FROM unnest(string_to_array(NULLIF(v_granted, ''), ',')) AS g
    WHERE g <> ALL (v_allowed);
    IF v_unexpected IS NOT NULL THEN
        RAISE EXCEPTION 'P-10 refused: unexpected membership(s) not in the approved list: %', v_unexpected;
    END IF;

    -- ---------------------------------------------------------------- P-11 database and schema CREATE
    IF has_database_privilege(current_user, v_db, 'CREATE') THEN
        RAISE EXCEPTION 'P-11 refused: role has CREATE on the database';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_database d, LATERAL aclexplode(d.datacl) x
               WHERE d.datname = v_db AND x.grantee = 0 AND x.privilege_type = 'CREATE') THEN
        RAISE EXCEPTION 'P-11 refused: PUBLIC has CREATE on the database';
    END IF;
    SELECT count(*) INTO v_count FROM pg_namespace n
    WHERE n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema'
      AND has_schema_privilege(current_user, n.oid, 'CREATE');
    IF v_count > 0 THEN
        RAISE EXCEPTION 'P-11 refused: role has CREATE on % schema(s)', v_count;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_namespace n, LATERAL aclexplode(n.nspacl) x
               WHERE x.grantee = 0 AND x.privilege_type = 'CREATE'
                 AND n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema') THEN
        RAISE EXCEPTION 'P-11 refused: PUBLIC has CREATE on a user schema';
    END IF;

    -- ---------------------------------------------------------------- P-12 ownership (database, schema, table)
    SELECT datdba INTO v_db_owner FROM pg_database WHERE datname = v_db;
    IF pg_has_role(current_user, v_db_owner, 'MEMBER') THEN
        RAISE EXCEPTION 'P-12 refused: role owns the database, or is a member of its owner';
    END IF;

    SELECT nspowner INTO v_ns_owner FROM pg_namespace WHERE nspname = 'public';
    IF v_ns_owner IS NULL OR pg_has_role(current_user, v_ns_owner, 'MEMBER') THEN
        RAISE EXCEPTION 'P-12 refused: role owns schema public, or the schema is missing';
    END IF;

    -- ---------------------------------------------------------------- P-13 target identity (qualified, not search_path)
    v_rel := to_regclass('public.market_bars')::oid;
    IF v_rel IS NULL THEN
        RAISE EXCEPTION 'P-13 refused: public.market_bars does not exist';
    END IF;
    SELECT c.relkind, c.relispartition, c.relowner, c.relrowsecurity, c.relforcerowsecurity
      INTO v_relkind, v_ispart, v_tbl_owner, v_rls, v_rls_force
    FROM pg_class c WHERE c.oid = v_rel;
    IF v_relkind <> 'r' OR v_ispart THEN
        RAISE EXCEPTION 'P-13 refused: market_bars is not an ordinary table (relkind=%, partition=%)', v_relkind, v_ispart;
    END IF;
    IF pg_has_role(current_user, v_tbl_owner, 'MEMBER') THEN
        RAISE EXCEPTION 'P-13 refused: role owns market_bars, or is a member of its owner';
    END IF;

    -- ---------------------------------------------------------------- P-14 table privileges, effective (incl. PUBLIC and inheritance)
    IF NOT has_table_privilege(current_user, v_rel, 'SELECT') THEN
        RAISE EXCEPTION 'P-14 refused: role has no SELECT on market_bars';
    END IF;
    IF has_table_privilege(current_user, v_rel, 'INSERT')
       OR has_table_privilege(current_user, v_rel, 'UPDATE')
       OR has_table_privilege(current_user, v_rel, 'DELETE')
       OR has_table_privilege(current_user, v_rel, 'TRUNCATE')
       OR has_table_privilege(current_user, v_rel, 'REFERENCES')
       OR has_table_privilege(current_user, v_rel, 'TRIGGER') THEN
        RAISE EXCEPTION 'P-14 refused: role has a write, REFERENCES or TRIGGER privilege on market_bars';
    END IF;
    IF v_major >= 17 THEN
        -- MAINTAIN exists from PostgreSQL 17; checked dynamically so the function is not called on 16.
        EXECUTE 'SELECT has_table_privilege($1, $2, ''MAINTAIN'')' INTO v_flag USING current_user, v_rel;
        IF v_flag THEN
            RAISE EXCEPTION 'P-14 refused: role has MAINTAIN on market_bars';
        END IF;
    END IF;

    -- ---------------------------------------------------------------- P-15 column-level privileges
    FOR v_col IN SELECT a.attnum, a.attname FROM pg_attribute a
                 WHERE a.attrelid = v_rel AND a.attnum > 0 AND NOT a.attisdropped LOOP
        IF has_column_privilege(current_user, v_rel, v_col.attnum, 'UPDATE')
           OR has_column_privilege(current_user, v_rel, v_col.attnum, 'INSERT')
           OR has_column_privilege(current_user, v_rel, v_col.attnum, 'REFERENCES') THEN
            RAISE EXCEPTION 'P-15 refused: write-type column privilege on column %', v_col.attname;
        END IF;
    END LOOP;
    IF EXISTS (SELECT 1 FROM pg_attribute a, LATERAL aclexplode(a.attacl) x
               WHERE a.attrelid = v_rel AND a.attnum > 0 AND x.grantee = 0) THEN
        RAISE EXCEPTION 'P-15 refused: a column of market_bars has a PUBLIC grant';
    END IF;

    -- ---------------------------------------------------------------- P-16 PUBLIC grants on the table
    SELECT string_agg(x.privilege_type, ',') INTO v_pubpriv
    FROM pg_class c, LATERAL aclexplode(c.relacl) x
    WHERE c.oid = v_rel AND x.grantee = 0;
    IF v_pubpriv IS NOT NULL THEN
        RAISE EXCEPTION 'P-16 refused: PUBLIC holds privilege(s) on market_bars: %', v_pubpriv;
    END IF;

    -- ---------------------------------------------------------------- P-17 schema privileges for the read path
    IF NOT has_schema_privilege(current_user, 'public', 'USAGE') THEN
        RAISE EXCEPTION 'P-17 refused: role lacks USAGE on schema public';
    END IF;
    -- CREATE on public was refused by P-11.

    -- ---------------------------------------------------------------- P-18 row-level security
    IF v_rls OR v_rls_force THEN
        RAISE EXCEPTION 'P-18 refused: row-level security is enabled or forced on market_bars; completeness cannot be established by this check';
    END IF;

    -- ---------------------------------------------------------------- P-19 rules and dependent views
    SELECT count(*) INTO v_count FROM pg_rewrite rw
    WHERE rw.ev_class = v_rel AND rw.rulename <> '_RETURN';
    IF v_count > 0 THEN
        RAISE EXCEPTION 'P-19 refused: % non-view rule(s) are attached to market_bars', v_count;
    END IF;
    FOR v_view IN
        SELECT DISTINCT rw.ev_class AS view_oid
        FROM pg_depend d
        JOIN pg_rewrite rw ON rw.oid = d.objid
        WHERE d.classid = 'pg_rewrite'::regclass
          AND d.refclassid = 'pg_class'::regclass
          AND d.refobjid = v_rel
          AND rw.ev_class <> v_rel
    LOOP
        IF has_table_privilege(current_user, v_view.view_oid, 'INSERT')
           OR has_table_privilege(current_user, v_view.view_oid, 'UPDATE')
           OR has_table_privilege(current_user, v_view.view_oid, 'DELETE')
           OR has_table_privilege(current_user, v_view.view_oid, 'TRUNCATE') THEN
            RAISE EXCEPTION 'P-19 refused: role can write through a view of market_bars (%)', v_view.view_oid::regclass;
        END IF;
        IF EXISTS (SELECT 1 FROM pg_class c, LATERAL aclexplode(c.relacl) x
                   WHERE c.oid = v_view.view_oid AND x.grantee = 0
                     AND x.privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')) THEN
            RAISE EXCEPTION 'P-19 refused: PUBLIC can write through a view of market_bars (%)', v_view.view_oid::regclass;
        END IF;
    END LOOP;

    -- ---------------------------------------------------------------- P-20 SECURITY DEFINER routines in user schemas
    SELECT count(*) INTO v_count FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE p.prosecdef
      AND n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema'
      AND has_function_privilege(current_user, p.oid, 'EXECUTE');
    IF v_count > 0 THEN
        RAISE EXCEPTION 'P-20 refused: % executable SECURITY DEFINER routine(s) in user schemas; their bodies are not verified by this check', v_count;
    END IF;

    -- ---------------------------------------------------------------- P-21 database-wide access boundary
    -- Write privileges on any user relation or sequence.
    SELECT count(*) INTO v_count FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
      AND n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema'
      AND (has_table_privilege(current_user, c.oid, 'INSERT')
        OR has_table_privilege(current_user, c.oid, 'UPDATE')
        OR has_table_privilege(current_user, c.oid, 'DELETE')
        OR has_table_privilege(current_user, c.oid, 'TRUNCATE'));
    IF v_count > 0 THEN
        RAISE EXCEPTION 'P-21 refused: role can write % other user relation(s)', v_count;
    END IF;
    SELECT count(*) INTO v_count FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind = 'S'
      AND n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema'
      AND (has_sequence_privilege(current_user, c.oid, 'UPDATE')
        OR has_sequence_privilege(current_user, c.oid, 'USAGE'));
    IF v_count > 0 THEN
        RAISE EXCEPTION 'P-21 refused: role can advance % sequence(s)', v_count;
    END IF;
    IF v_major >= 17 THEN
        EXECUTE $m$
            SELECT count(*) FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
              AND n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema'
              AND has_table_privilege(current_user, c.oid, 'MAINTAIN')
        $m$ INTO v_count;
        IF v_count > 0 THEN
            RAISE EXCEPTION 'P-21 refused: role has MAINTAIN on % relation(s)', v_count;
        END IF;
    END IF;
    -- Read scope: the role must not read other user relations.
    SELECT count(*) INTO v_count FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
      AND n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema'
      AND c.oid <> v_rel
      AND has_table_privilege(current_user, c.oid, 'SELECT');
    IF v_count > 0 THEN
        RAISE EXCEPTION 'P-21 refused: role can read % other user relation(s); scope the role to market_bars', v_count;
    END IF;

    -- ---------------------------------------------------------------- P-22 read-only transaction setting recorded
    -- default_transaction_read_only is a DBA attestation item (see the procedure document), not enforced here.
    RAISE NOTICE 'D8-R2 pre-flight: all automatic checks P-01 to P-21 passed for role % on %', v_role, v_db;
END
$preflight$;

COMMIT;

-- Only reached when the block above completed without an exception.
SELECT set_config('d8.preflight_ok', 'yes', false) AS preflight_flag;
```

## Appendix B: `d8_export.sql` (v2, verbatim)

```sql
-- D8-R2 aggregate export. READ ONLY. Static review version; NOT executed against any database.
-- Must run AFTER p1_p4_preflight.sql in the same psql session (psql -f preflight -f export).
-- Output: d8_daily_aggregates.csv and d8_manifest_counts.csv only. No bar-level rows.
-- Writes two files to the current directory: use a NEW, EMPTY export folder for each run.

\set ON_ERROR_STOP on

-- Gate 1: the pre-flight passed in this session, and the identity and endpoint are unchanged.
DO $gate$
BEGIN
    IF coalesce(current_setting('d8.preflight_ok', true), '') <> 'yes' THEN
        RAISE EXCEPTION 'export refused: the pre-flight has not passed in this session';
    END IF;
    IF current_user <> current_setting('d8.expected_role')
       OR session_user <> current_setting('d8.expected_role')
       OR current_database() <> current_setting('d8.expected_database')
       OR inet_server_addr() IS DISTINCT FROM current_setting('d8.expected_server_addr')::inet
       OR inet_server_port() <> current_setting('d8.expected_server_port')::int THEN
        RAISE EXCEPTION 'export refused: identity or endpoint changed since the pre-flight';
    END IF;
END
$gate$;

-- Export transaction. Snapshot-consistent, read only, bounded.
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '60s';
SET LOCAL lock_timeout = '3s';
SET LOCAL search_path = pg_catalog;

-- Gate 2: the transaction settings are in force and the privileges still hold.
DO $txn$
DECLARE
    v_rel oid := to_regclass('public.market_bars')::oid;
BEGIN
    IF current_setting('transaction_isolation') <> 'repeatable read' THEN
        RAISE EXCEPTION 'export refused: isolation level is %', current_setting('transaction_isolation');
    END IF;
    IF current_setting('transaction_read_only') <> 'on' THEN
        RAISE EXCEPTION 'export refused: transaction is not read only';
    END IF;
    IF current_setting('statement_timeout') <> '60s' THEN
        RAISE EXCEPTION 'export refused: statement_timeout is %', current_setting('statement_timeout');
    END IF;
    IF current_setting('lock_timeout') <> '3s' THEN
        RAISE EXCEPTION 'export refused: lock_timeout is %', current_setting('lock_timeout');
    END IF;
    IF v_rel IS NULL OR NOT has_table_privilege(current_user, v_rel, 'SELECT') THEN
        RAISE EXCEPTION 'export refused: no SELECT on public.market_bars';
    END IF;
    IF has_table_privilege(current_user, v_rel, 'INSERT')
       OR has_table_privilege(current_user, v_rel, 'UPDATE')
       OR has_table_privilege(current_user, v_rel, 'DELETE')
       OR has_table_privilege(current_user, v_rel, 'TRUNCATE') THEN
        RAISE EXCEPTION 'export refused: write privilege present on public.market_bars';
    END IF;
END
$txn$;

-- Aggregate per IST trading date. Output 1 of 2.
\o d8_daily_aggregates.csv
COPY (
WITH nifty AS (
    SELECT
        (bar_time AT TIME ZONE 'Asia/Kolkata')::date AS trade_date,
        (bar_time AT TIME ZONE 'Asia/Kolkata')::time AS bar_time_ist,
        open, high, low, close, is_complete, source
    FROM public.market_bars
    WHERE symbol = 'NIFTY' AND timeframe = '1m'
      AND bar_time >= TIMESTAMPTZ '2026-07-01 00:00:00+05:30'
      AND bar_time <  TIMESTAMPTZ '2027-02-01 00:00:00+05:30'
),
flat AS (
    SELECT n.*, (open = high AND high = low AND low = close) AS is_flat
    FROM nifty n
)
SELECT
    trade_date,
    to_char(trade_date, 'Dy') AS weekday,
    COUNT(*) AS total_bars,
    COUNT(*) FILTER (WHERE NOT is_complete) AS incomplete_bars,
    COUNT(*) FILTER (WHERE source IS DISTINCT FROM 'kite_historical') AS non_kite_historical_bars,
    COUNT(*) FILTER (WHERE bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00') AS anomaly_window_bars,
    COUNT(DISTINCT bar_time_ist) FILTER (WHERE bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00') AS anomaly_window_distinct_minutes,
    COUNT(*) FILTER (WHERE is_flat AND bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00') AS anomaly_flat_bars,
    TO_CHAR(MIN(bar_time_ist) FILTER (WHERE is_flat AND bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00'), 'HH24:MI:SS') AS first_flat_time,
    TO_CHAR(MAX(bar_time_ist) FILTER (WHERE is_flat AND bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00'), 'HH24:MI:SS') AS last_flat_time,
    COUNT(*) FILTER (WHERE bar_time_ist >= TIME '15:00:00' AND bar_time_ist < TIME '15:15:00') AS control_window_bars,
    COUNT(*) FILTER (WHERE is_flat AND bar_time_ist >= TIME '15:00:00' AND bar_time_ist < TIME '15:15:00') AS control_flat_bars
FROM flat
GROUP BY trade_date
ORDER BY trade_date
) TO STDOUT WITH (FORMAT csv, HEADER true);
\o

-- Manifest counts, same snapshot. Output 2 of 2.
\o d8_manifest_counts.csv
COPY (
WITH nifty AS (
    SELECT (bar_time AT TIME ZONE 'Asia/Kolkata')::date AS trade_date
    FROM public.market_bars
    WHERE symbol = 'NIFTY' AND timeframe = '1m'
      AND bar_time >= TIMESTAMPTZ '2026-07-01 00:00:00+05:30'
      AND bar_time <  TIMESTAMPTZ '2027-02-01 00:00:00+05:30'
)
SELECT COUNT(*) AS total_bars_all, COUNT(DISTINCT trade_date) AS date_count,
       MIN(trade_date) AS date_min, MAX(trade_date) AS date_max
FROM nifty
) TO STDOUT WITH (FORMAT csv, HEADER true);
\o

COMMIT;
```
