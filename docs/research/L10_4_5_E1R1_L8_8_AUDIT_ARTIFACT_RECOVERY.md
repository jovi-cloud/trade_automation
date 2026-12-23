# L10.4.5 E1-R1: L8.8 Audit Artifact Recovery

Status: local evidence-recovery investigation. **No production access, no database connection, no SQL execution, no Kite API call, no network access, no existing file modified, no configuration or calendar change, no migration, no commit, no push.**

Date reference: 2026-12-10. Git HEAD: `17e3802`.

---

## 1. Result in one paragraph

The original L8.8 zero-range audit SQL and its raw result set **were not found anywhere in the local project environment**. Every surviving document that cites the audit is a **written summary** of its results, and none of them contains the query text, the per-date table, or the execution record. The only per-minute detail is a set of aggregate counts inside the L8.8 document itself. The 15:00–15:14 control window was never counted in any artifact. The audit therefore cannot be re-checked from local material, and it cannot be treated as independent evidence.

---

## 2. Search scope

### 2.1 Locations searched

| Location | Method | Scope |
|---|---|---|
| `docs/research/` (all reports, tracked and untracked) | Content search, all terms in 2.2 | Full |
| `docs/research/evidence/` (47 files) | Content search for `15:1`, `zero-range`, `O=H=L=C`, `flat`, `2026-08` | Full |
| `src/` | Content search, all terms | Full |
| `tests/` | Content search, all terms | Full |
| `scripts/` | Directory listing (`paper_007`, `paper_l1044`, two PowerShell scripts) | Listing only; contents not searched for these terms |
| `migrations/`, `config/`, `data/` (`raw`, `processed`, `historical`), `.kite/` names only | Directory listing and file-name search | `data/` is empty; `.kite/` contents not read |
| Project root and all repository files, excluding `.venv/`, `.git/`, `.kite/`, `.env` and `__pycache__/` | Content search for `1193`, `1194`, `24573.35`, `2026-08-03`, `15:15`–`15:2x` | Full (excluding the excluded items) |
| Git untracked and ignored files | `git status --short --ignored` | Full listing; ignored entries are `.env`, `.kite/`, `__pycache__/` and `.venv/` |
| Session scratchpad (`C:\Users\jovin\AppData\Local\Temp\claude\s\286781598395\scratchpad`) | Listing; content search for `L8.8`, `zero-range`, `O=H=L=C`, `15:15`, `market_bars` | Full listing; content search limited to text files |
| Sibling temporary session folder (`...\s\778757082087\scratchpad`) | Listing | Empty |
| Project-root `scratch/` workspace (cited by L9 index as `scratch/l8_4_workspace/`) | Existence check | **Not present** |

### 2.2 Terms searched

`L8.8`, `zero-range`, `zero range`, `O=H=L=C`, `O = H = L = C`, `15:15`, `15:28`, `15:29`, `1,193`, `1193`, `1,194`, `1194`, `85 days`, `85 trading days`, `2026-08-03`, `2026-12-04`, `24573.35`, `market_bars`, `NIFTY 1-minute anomaly`, `kite_historical`, `direct read-only`, `from market_bars`, `SELECT ... market_bars`.

### 2.3 Not searched, and why

- `.venv/`: third-party packages, not project evidence.
- `.kite/`: contains session and instrument metadata that may include credentials. Not opened.
- `.env`: contains secrets. Not opened.
- The contents of binary scratch files (`prod_pre_snapshot.pkl`, `prod_pre008_snapshot.pkl`, PostgreSQL data files under `scratchpad/pg007/`). These are binary and were not decoded. Their file names indicate L10.4 migration and production-check snapshots, not L8.8. They were not opened, so this is a gap (see section 6).
- Files outside the project and the session temporary folders. The instructions limited the search to the project, so no unrelated personal files were searched.
- The L8 research lab workspace. Its location is supplied by the caller at run time (`src/research/lab/workflow.py`, `JsonResearchWorkspaceStore(workspace_dir)`). No such directory is recorded in the repository, configuration or research documents. Its contents are therefore a gap (see section 6).

---

## 3. Findings

### 3.1 Documents that cite the audit

These are the only artifacts that mention the L8.8 audit's results. All of them are **later summaries or copied findings**, not original evidence.

| Path | SHA-256 | Last modified | Type | Content class |
|---|---|---|---|---|
| `docs/research/L8_8_TIER1_CONSOLIDATION_AND_TIER2_PLANNING.md` | `30c96ac369f26b41e321d56c5c8fdbafcdbde034df17d5a2fa87feef5f42204d` | 2026-12-09 23:49:29 | Markdown report (untracked) | **Summary of audit**, containing aggregate per-minute counts and one sample inspection. States it was a "direct read-only PostgreSQL audit". No query text, no per-date table, no execution record. |
| `docs/research/L8_7_BODY_TO_RANGE_RATIO.md` | `24096bdfd1e638c630873645e3a8159e172d0cac6fd978a663498be57dcc1ede` | 2026-12-09 23:41:31 | Markdown report (untracked) | Copied finding. Its per-minute wording (`every trading day exhibits 14 consecutive zero-range 1m bars`) conflicts with L8.8 (see 3.4). |
| `docs/research/L8_13_FINAL_PROGRAMME_SYNTHESIS_AND_CLOSURE.md` | `f87ae7dbaf9c51db80a473aced9aecf63175ce9534a82d017d0eab28b863fe47` | 2026-12-10 00:26:01 | Markdown report (untracked) | Copied finding, restating the L8.8 counts. |
| `docs/research/L8_3_PHASE2_1M_BACKFILL_REPORT.md` | `aec567379bb82e5b36c0e9b8e843a84b3fe2afa30d74e4d991b47c255704c9fe` | 2026-12-09 23:04:27 | Markdown report (untracked) | Coverage summary. Does not contain the anomaly counts. |
| `docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md` | `4b9011415f7ea20d0ba8f3bafe1165fc71fd5643a0d2d1256e277ba1836f5c74` | 2026-12-09 12:27:47 | Markdown report (untracked) | Stale coverage statement (four trading days in `market_bars`). Superseded; not evidence for the anomaly. |
| `docs/research/L10_4_5_E1R1_EXISTING_KITE_DATA_INVESTIGATION.md` | `06ef6e14b2073bd9d6f69ad16dddeb1b532a6898cf3d0fd18b9fc09cb0958129` | 2026-12-10 22:19:04 | Markdown report, written in the previous step | My own summary of the above. Not evidence. |

Other research reports (`L8_0`, `L8_4` to `L8_6`, `L8_9` to `L8_12`, `L9_*`, `L10_*`) also repeat the anomaly counts or cite L8.8. None is an original artifact.

### 3.2 Scratch, SQL and output files

| Candidate | Result |
|---|---|
| Original L8.8 audit SQL | **Not found.** No file in the project or session scratchpad contains a query against `market_bars` that filters on the zero-range condition (`open = high AND high = low AND low = close`) or on the 15:15–15:29 window. |
| Original L8.8 raw output (per-date rows or counts) | **Not found.** No CSV, JSON, text, or log file in the project or scratchpad contains the per-date counts. The `docs/research/evidence/` directory (47 files) has no file mentioning `15:1x`, `zero-range`, `O=H=L=C`, `flat`, or `2026-08`. |
| CSV, JSON or other aggregate outputs | **None found.** `data/raw`, `data/processed` and `data/historical` are empty. `tests/fixtures/historical_5m_ist.csv` and `historical_5m_utc.csv` are 5-minute test fixtures, not production data. |
| Audit log or execution record | **None found.** No log, timestamp record, or authorisation record refers to the L8.8 audit. |
| Backup or archive directories | **None found.** No `logs/`, `backups/`, `exports/`, or `scratch/` directory exists in the project root. |
| `src/` and `tests/` references | `src/paper_trading/models.py:35` and `tests/test_backtest_engine.py:434` mention the 15:15–15:29 anomaly in comments. `tests/test_paper_trading_identity.py:119–126` uses the 2026-08-03 boundary as a test filter. These are code comments and test filters, not evidence. |

### 3.3 Session scratchpad

The scratchpad at `C:\Users\jovin\AppData\Local\Temp\claude\s\286781598395\scratchpad` contains my own working files from the L10.4 and D8 stages (`d8/`, `*.sql`, `*_frozen_hashes*.txt`, `pg007/`, `prod_*`). It does not contain any L8.8 file. The content search for `L8.8`, `zero-range`, `O=H=L=C`, `15:15` and `market_bars` matched only my own D8 SQL files (which query `market_bars` for the D8 export, not the L8.8 audit) and the `market_bars_ddl.sql` schema file.

Sibling session `...\s\778757082087\scratchpad` is empty.

### 3.4 Internal consistency of the surviving summaries

These conflicts show that the summaries cannot be relied on for per-minute detail without the original output:

- **Per-minute end time.** L8.8 says 15:15–15:27 on all 85 days, 15:28 on 47 days, and 15:29 on 41 days. L8.7 says 14 consecutive bars at 15:15–15:28 on every day, plus extra bars on three days. L8.13 and L8.7 summary lines say 15:15–15:29 or 15:15–15:28. L8.8 is the most specific; it is internally consistent (13×85 + 47 + 41 = 1,193).
- **Extra 5-minute bars.** L8.7 attributes the extra 5-minute bar to 2026-11-23, 2026-11-30 and 2026-12-03. L8.8 says 15:25 on those same three days. Consistent.
- **Anomaly start.** L8.8 says one zero-range 1-minute bar on 2025-12-15 at 15:16 (26026.65) precedes the window. This is outside the 2026-08-03 start and is not in the 1,193 count. The 1,194 total includes it. L8.13 gives 1,193 without it.
- **Control window.** No summary records a count for 15:00–15:14 on any date. The control window was never tested in any artifact.

---

## 4. Evidence classification

| Question | Answer |
|---|---|
| Original SQL present locally? | **No** |
| Actual query results present locally? | **No**. Only summaries of results. |
| Per-date counts present? | **No**. Aggregate counts (13×85, 47, 41, 173 for 5-minute, 1,193 and 1,194 totals) and the date range exist. The date-by-date breakdown does not. |
| 15:15–15:29 anomaly independently checkable from local material? | **No** |
| 15:00–15:14 control window independently checkable? | **No**. Not counted in any artifact. |
| Source, execution date and authorisation documented? | **Partly**. L8.8 says "direct read-only PostgreSQL audit of `market_bars` (`symbol = 'NIFTY'`)" and is dated 2026-12-09. It does not record the execution time, operator, database identity, role, connection method, the query, or the authority under which the production read was made. |

Classification of the surviving material:

- **Original evidence:** none.
- **Later summary or copied finding:** all documents in 3.1.
- **Stale or superseded:** the L8.1 coverage statement.
- **Own working notes:** `L10_4_5_E1R1_EXISTING_KITE_DATA_INVESTIGATION.md`.

The filename `L8_8_...` does not make any document authoritative. The L8.8 document is a summary.

---

## 5. Provenance

- The research record describes the L8.8 audit as a read-only production-side audit of `market_bars`. I have no local record that confirms its execution, its database identity, or the role used.
- The L8.8 document was last modified on 2026-12-09 23:49 local time. That is the time the summary was written, not necessarily the time of the audit.
- The L8.3 and L8.8 documents describe a Kite backfill and a read-only audit on the same date. Those records do not say which connection or environment the audit used.
- Because no query text or output survives, the relationship between the audit and the stored data cannot be checked from this repository.

---

## 6. Remaining gaps

1. **L8 research lab workspace.** Its location is supplied at run time and is not recorded in the repository. It could contain persisted question, protocol or evaluation JSON from the L8 runs. Not located. The owner can check the directory that was passed to `JsonResearchWorkspaceStore` for the L8 runs.
2. **Binary and database scratch files.** `prod_pre_snapshot.pkl`, `prod_pre008_snapshot.pkl` and `scratchpad/pg007/` (PostgreSQL data files and WAL) were not decoded. Their names indicate L10.4 migration and production-check snapshots, not the L8.8 audit. Reading them is outside this investigation and would require a decode step that could expose production schema detail; this was not attempted.
3. **Shell history and terminal scrollback.** Not inspected. A command run in an earlier terminal session may exist there.
4. **Ignored files.** Only `.env`, `.kite/` and `__pycache__/` are ignored outside `.venv/`. `.kite/` and `.env` were deliberately not opened.
5. **Files outside the project.** Not searched, by instruction.

---

## 7. Recommendation

1. **Do not cite the L8.8 counts as independent evidence.** Treat them as a summary of an unrecorded production read until the original output is found.
2. **Owner to check the L8 research workspace directory** that was used for the L8 runs. If it holds raw query output, record its path, hash and contents here.
3. **Owner to confirm the authorisation and execution record of the L8.8 audit** before citing it in any decision.
4. **Keep D8 (G1) pending.** The approved D8 extraction, as documented in the procedure, remains the only route to a per-date result that can be checked.
5. **Correct the summaries** (15:28 versus 15:29, the "14 bars every day" wording in L8.7, and the L8.1 coverage line) after owner review. This is a documentation change and is outside this investigation.

---

## 8. Repository state

- Git HEAD: `17e3802`.
- This report is the only new file. No existing file was modified by this investigation.
- Nothing was committed or pushed.
- Pre-existing uncommitted work, including `config/nse_calendar.json` (SHA-256 `bb1e3b80…`), was not touched.
