# L10.4.5 E1-R1: Final L8 Workspace and L8.8 Artifact Recovery

Status: strictly read-only. **No PostgreSQL connection, no SQL execution, no network or API call, no inspection of `.env`, `.kite/`, credential files, browser data or unrelated private files. No existing file was modified, moved, renamed or deleted. No commit, no push.**

Date reference: 2026-12-10. Git HEAD: `17e3802`.

Scope note: the paths below are under the user profile (`C:\Users\jovin\.gemini\...`), outside the project. They were read because the L8 runs were confirmed to have been performed on this laptop and the workspace name was specifically requested.

---

## 1. Result

- **Runtime workspace established.** The L8 runs wrote to `C:\Users\jovin\.gemini\antigravity\brain\294ad3ff-0f4a-42f2-856f-821b69016d5b\scratch\l8_4_workspace`. This is an absolute path hard-coded in the run scripts, which resolves the earlier relative `scratch/l8_4_workspace` reference.
- **Original L8.8 audit SQL recovered.** The script `audit_2026_zero_range.py` in the same `scratch` folder contains the query text.
- **Original L8.8 raw output recovered.** The audit's stdout is preserved verbatim in two agent step-output files, from two runs (23:46 and 23:48 on 2026-12-09). Both files are reproduced in the agent transcript logs.
- **Limitation that remains.** The database the audit connected to is **not identified** by any accessible record. The output shows no database identity. The script connects through `get_connection()`, which takes its target from `DB_*` environment variables at run time. Those values are not recorded in the output, and I did not inspect them (see section 6).
- **Per-date data is limited.** The raw output gives the 85 affected dates as a span and a count, and the 3 unaffected dates by name. It does not give a per-date table of counts. The 15:00–15:14 control window is shown as zero for the period from 2026-08-03 onward (section 4.3), but not per date.

---

## 2. Search coverage

| Source | Searched | Result |
|---|---|---|
| PowerShell history `AppData\Roaming\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt` (313 lines, last modified 2026-12-09 22:44) | Full text, terms `l8`, `research`, `workspace`, `scratch`, `ResearchLab`, `backtest`, `paper_test`, `psql` | Two matches only, both a `git clone` of an external repository and `cd`. **No L8 run commands.** Expected: the L8 runs were executed by a different agent tool that does not write to PSReadLine. |
| CMD history | Not present. No CMD history file exists in an accessible location. | Not recoverable. |
| Claude Code transcript `C:\Users\jovin\.claude\projects\C--Users-jovin-Projects-ai-trading-desk\c8171738-…jsonl` (covers 2026-12-10 05:48 to 17:22 only) and its subagent transcript | Terms: all L8.7 execution IDs, `l8_4_workspace`, `L8.8` | The matches are my own earlier document reads and reports. **No tool command in this transcript ran an L8 experiment or the audit.** The L8 runs of 2026-12-09 are not in this transcript. |
| `.claude\projects` and `.claude` top level | Name listing | Only the two transcript files above. |
| Windows user profile `C:\Users\jovin` (depth 8), name search for `l8_4_workspace`, `*l8*workspace*`, `l9_3_results.json`, `l9_4_results.json`, excluding browser, credential, `.venv`, `.kite`, `.git` and package folders | Name search | **One match:** `C:\Users\jovin\.gemini\antigravity\brain\294ad3ff-0f4a-42f2-856f-821b69016d5b\scratch\l8_4_workspace`. |
| Agent step outputs and logs in the same brain folder (`.system_generated\steps\2759`, `2768`, `logs\transcript*.jsonl`) | Content search for audit output and command records | Raw audit output and the invoking command. |
| Project and research execution logs (`docs/research/evidence/`, `docs/research/`) | Content search, `ZERO-RANGE AUDIT`, `Affected date span`, the four execution IDs | No copy of the audit output in the project. |
| Four L8.7 execution IDs | Matched in `executions.json`, `history.jsonl`, `l8_7_results.json`, `statistical_evaluations.json`; fingerprints matched in the same files | All four confirmed (section 3.3). |

Not searched: the agent's conversation database (`C:\Users\jovin\.gemini\antigravity\conversations\…db`). It is an application store and was excluded as unrelated private data. Browser data, `.env`, `.kite/` and credential files were not opened.

---

## 3. Candidate artifacts

### 3.1 Original SQL (the audit script)

| Field | Value |
|---|---|
| Path | `C:\Users\jovin\.gemini\antigravity\brain\294ad3ff-0f4a-42f2-856f-821b69016d5b\scratch\audit_2026_zero_range.py` |
| Type | Python script (UTF-8 text) |
| Size | 4,498 bytes |
| Modified | 2026-12-09 23:48:31 |
| SHA-256 | `13a9a25ab84753d1b10256698ce3a0bc8fe53f774458e433658f025929492a1a` |
| Content | **Original SQL.** Sets `SET TRANSACTION READ ONLY`. Queries `market_bars` for `symbol = 'NIFTY'`, timeframes `1m` and `5m`, with `high = low` and `open = high = low = close`. Reports counts by time, date span, unaffected dates, and a 15:13 sample for 2026-08-03. |
| Link to an actual run | Invoked by two `run_command` calls in the agent transcript: a `.\.venv\Scripts\python.exe "…\audit_2026_zero_range.py"` with `PYTHONPATH="."`, executed from the project folder (the relative `.venv` path requires it). Step 2759 (created 23:44:35, completed 23:46:24) and step 2768 (created 23:48:30, completed 23:48:47). |
| Timing caveat | The script's modification time (23:48:31) is one second after step 2768 was created. Step 2768's output includes the "Unaffected dates" line, which is only in the later version, so the later version was used for that run. The exact code state at step 2768's start is not fully established; this is a one-second overlap. |

### 3.2 Raw query output (the audit's stdout)

| Field | Step 2759 output | Step 2768 output |
|---|---|---|
| Path | `…\brain\294ad3ff-…\.system_generated\steps\2759\output.txt` | `…\brain\294ad3ff-…\.system_generated\steps\2768\output.txt` |
| Type | Plain text (agent tool output) | Plain text (agent tool output) |
| Size | 4,371 bytes | 4,625 bytes |
| Modified | 2026-12-09 23:46:24 | 2026-12-09 23:48:47 |
| SHA-256 | `02d8efb9522a3e7ff3e6278d220367be492188a363c6f86ab71f39ae2ecdc9eb` | `bf27117ad0dc72f6bcc3a9a8dd46801e947e3a5e54ac58a25535a0d9e2068a11` |
| Classification | **Original raw output.** Created 23:44:35, completed 23:46:24, exit code 0. | **Original raw output.** Created 23:48:30, completed 23:48:47, exit code 0. Contains the unaffected-dates line. |

Both outputs are reproduced in the agent transcript logs (listed in 3.4).

### 3.3 Workspace (the L8 runtime directory)

Workspace folder: `…\brain\294ad3ff-…\scratch\l8_4_workspace`. The run scripts set `WS_DIR` to this absolute path (`run_l8_4_experiment.py` line 32, `run_l8_7_experiment.py` line 31, `finalize_l8_7_results.py` line 17).

| File | Size | Modified | SHA-256 | Content |
|---|---|---|---|---|
| `executions.json` | 140,263,066 bytes | 2026-12-10 00:18:24 | `6fee881c4a9daa787bc86df37b67b7c0573988ae3758987ac27d010633602610` | 26 execution records. Includes the four L8.7 IDs. Each record has a dataset fingerprint, observation fingerprint, result fingerprint and `executed_at`. |
| `l8_7_results.json` | 18,336 bytes | 2026-12-09 23:32:43 | `56bee0f25bdc4bbab31a9368b68728fe9933e8779fba1cdd488ed8631e5d9db6` | L8.7 derived results. Contains the IDs and result fingerprints. |
| `history.jsonl` | 24,780 bytes | 2026-12-10 00:19:55 | `add1b65ba25c73c52197774bb5f9e281d3055aae97cf147c3ef983c4b02459a9` | Workspace event history. Contains the IDs. |
| `workspace.json` | 7,510 bytes | 2026-12-10 00:17:53 | `4225ff3c9604e5b437bf1f7e240fadbe4655b1eb559ee2ab2f7db6b1a6f30b02` | Question records (`L8-Q-D1-01` and others). |
| `statistical_evaluations.json` | 72,064 bytes | 2026-12-10 00:19:55 | `f1e1ede80ff7adfb3533fbac24693b77fb5974a3be51cd6db4c6654f9a485f24` | Statistical evaluations. Contains the IDs. |
| `l9_3_results.json` | 87,328 bytes | 2026-12-10 00:45:34 | `94bf1b90af25cb213081ae00f85f650fdd63685f7c9208ed4b81ddd381a0a869` | L9 derived results. |

Classification: **derived research outputs, not raw database output.** They do not contain the audit output, the audit query, or per-date anomaly counts. The zero-range text in these files refers to the L8 protocol's handling of the anomaly, not to the audit.

Scripts in the same folder (`run_l8_4_experiment.py`, `run_l8_7_experiment.py`, `finalize_l8_7_results.py`) have SHA-256 values `91fdbc96…f4f1c3` (run_l8_7, 16,127 bytes, 23:30:45) and `ee3ae2ae…ddbaf` (finalize_l8_7, 7,687 bytes, 23:32:18). They use `get_connection()` in the same way as the audit script.

### 3.4 Agent transcript logs (duplicate copies of the audit output)

| Path | Size | Modified | SHA-256 |
|---|---|---|---|
| `…\brain\294ad3ff-…\.system_generated\logs\transcript.jsonl` | 5,158,644 bytes | 2026-12-10 10:31:55 | `1a827ff06b91ace57a86b13960023f4d1e0d0e88b0ef0f02b86ddba2cf45c4d1` |
| `…\.system_generated\logs\transcript_full.jsonl` | 8,265,387 bytes | 2026-12-10 10:31:55 | `b8a916ce148034363f3048688205f7a352d562bceef770c832d5ce2a67b65073` |
| `…\.system_generated\logs\chunks\transcript\00000042.jsonl` | 102,400 bytes | 2026-12-09 23:59:44 | `5bdef6a4aae88de3becea3b760b758d5b8608bbfefd03416febc93a4247ffec8` |
| `…\.system_generated\logs\chunks\transcript_full\00000065.jsonl` | 102,400 bytes | 2026-12-09 23:48:24 | `d345102aab33544cc365f9240a5559dcc0cbbb947b72bbe79655575cf5a71c8a` |
| `…\.system_generated\logs\chunks\transcript_full\00000066.jsonl` | 102,400 bytes | 2026-12-10 00:00:02 | `4358efd41fa3b0dabfd8bb64ddd383fe675773737be673902e34ee3b8c4d4965` |

These contain the same output and the audit invocation. The step output files in 3.2 are the cleaner copies.

---

## 4. Verification of the anomaly claims against the recovered output

### 4.1 Original summary (from step 2768, 1-minute)

- Total zero-range 1-minute bars: **1,194**, all with `open = high = low = close`, `is_complete = True`, `source = 'kite_historical'`, `volume_status = 'UNAVAILABLE'`.
- Before 2026-08-03: **1 bar**, on 2025-12-15 at 15:16 (26026.65).
- Time distribution from 2026-08-03: 15:15–15:27 on **85 days each**, 15:28 on **47 days**, 15:29 on **41 days**. Total 13×85 + 47 + 41 = **1,193**. This matches the L8.8 counts.
- Affected date span: **2026-08-03 to 2026-12-04**, **85** distinct affected days, out of **88** trading days from 2026-08-03.
- Unaffected dates: **2026-12-07, 2026-12-08, 2026-12-09**.

### 4.2 Original summary (step 2768, 5-minute)

- Total zero-range 5-minute bars: **173**, all with the same flags.
- Before 2026-08-03: **0**.
- Time distribution: 15:15 on 85 days, 15:20 on 85 days, 15:25 on **3 days**. Total 173.
- Same span and unaffected dates as the 1-minute result.

### 4.3 Control window 15:00–15:14

The time-distribution queries cover all zero-range bars from 2026-08-03 onward. Neither the 1-minute nor the 5-minute distribution includes any time before 15:15. **Therefore no zero-range bar at 15:00–15:14 exists in the audited data from 2026-08-03 onward.** This is an aggregate result. The output does not give a per-date count of the control window, so a per-date check is not possible from this record.

The 15:13 and 15:14 sample for 2026-08-03 shows normal price movement (for example, 15:14 with a range of 24569.00 to 24584.05), which is consistent with the control window being clean on that date.

### 4.4 Per-date counts

**Not present.** The output gives totals, time-of-day distributions, a date span, and the unaffected dates. It does not list the affected dates, nor the number of anomaly bars per date. The per-date table required by D8 is therefore still not available from this record.

### 4.5 Comparison with the earlier summaries

- The per-minute pattern matches the L8.8 document exactly (13×85, 47, 41, and the 5-minute 85/85/3).
- L8.7's statement "every trading day exhibits 14 consecutive zero-range 1m bars (15:15–15:28)" is **not** supported by the output: 15:28 occurs on 47 days only. L8.8 is correct; L8.7 is wrong on this point.
- The 2025-12-15 15:16 bar matches L8.8.

---

## 5. Execution provenance

| Item | Evidence |
|---|---|
| Who/what ran the audit | An agent tool run from the project folder by the user's agent session on this laptop (`run_command` with `BypassSandbox: true`). The tool summary reads "Run read-only audit of 2026 zero-range anomaly". |
| When | Step 2759: created 2026-12-09 23:44:35 +05:30, completed 23:46:24. Step 2768: created 23:48:30, completed 23:48:47. |
| Connection | `from src.database.connection import get_connection`. Target from environment (see section 6). |
| Read-only | The script issues `SET TRANSACTION READ ONLY` and contains no write statement. |
| Authorisation | **Not recorded** in any accessible file. The summary in L8.8 (dated 2026-12-09) describes it as a "direct read-only PostgreSQL audit". |
| Relationship to the L8.7 execution IDs | None. The four L8.7 IDs are from `ResearchLabService` protocol runs (`proto_l8_q_d7_01_1m` and `_5m`, executed 23:29–23:30). The audit did not write to the workspace. Its output exists only in the step outputs above. |

---

## 6. Gaps and limitations

1. **Target database not identified.** `src/database/connection.py` reads `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and `DB_PASSWORD` from the environment, with no default. The audit command set only `PYTHONPATH`. The database that the environment named at 23:44 on 2026-12-09 is not recorded in any accessible record. The variable values were not inspected, because `.env` and credentials are excluded. **The audit therefore cannot be attributed to a specific database from this record.** The owner can confirm this from the environment in place at the time, if still available.
2. **Authorisation for the audit is not recorded** in any accessible file.
3. **No per-date table.** The 85 affected dates are not listed individually, and no per-date counts exist in any recovered file.
4. **Control window is aggregate only.** See section 4.3.
5. **One-second code-state overlap** between the script's last edit and step 2768's start (section 3.1).
6. **Antigravity conversation database not searched** (section 2).
7. **Binary and scratch files** not opened: `prod_*.pkl` and `pg007/` in the Claude scratchpad. These are unrelated to L8.

---

## 7. Conclusions

- **The L8 runtime working directory is established:** `C:\Users\jovin\.gemini\antigravity\brain\294ad3ff-0f4a-42f2-856f-821b69016d5b\scratch\l8_4_workspace`.
- **The original L8.8 audit SQL is recovered:** `audit_2026_zero_range.py` (SHA-256 `13a9a25a…92a1a`).
- **The original L8.8 raw output is recovered:** step outputs 2759 (`02d8efb9…dc9eb`) and 2768 (`bf27117a…8a11`), with the 2768 output being the complete run.
- **The 1,193 / 1,194 / 85-day / 15:15–15:29 figures are confirmed** by the raw output, and the 15:00–15:14 control window is shown as zero for 2026-08-03 onward.
- **Per-date counts are not available.** The D8 per-date table remains outstanding.
- **Target database is not identified.** This is the main provenance gap for the L8.8 evidence.

---

## 8. Recommendations

1. **Record the database identity for the audit.** The owner should confirm from the environment in place at 23:44 on 2026-12-09 which database `DB_NAME` and `DB_HOST` pointed to, and whether that was the production database. This should be recorded in the L8.8 document. Do not rely on the audit as independent evidence for any decision until this is confirmed.
2. **Record the audit's authorisation** in the L8.8 document.
3. **Keep the audit's raw output as the reference for the L8.8 aggregates**, citing the step-output paths and hashes in section 3.2.
4. **Correct L8.7's "14 bars every day" statement** to match the raw output (15:28 on 47 days; 15:29 on 41 days). This is a documentation change for owner review.
5. **Keep G1 pending.** The per-date evidence still needs the approved D8 extraction.
6. **Preserve the recovered files.** They are under the user profile and outside the repository. The owner may wish to copy the audit script and both step outputs into `docs/research/evidence/` under a new name, with a provenance note. This is not done by this report.

---

## 9. Repository state

- Git HEAD: `17e3802` (`master`).
- This report is the only new file created by this investigation. No existing file was modified, moved, renamed or deleted.
- Nothing was committed or pushed.
- Pre-existing uncommitted work, including `config/nse_calendar.json` (SHA-256 `bb1e3b80…`), was not touched.
