# L10.4.5 E1-R1: L8 Workspace Audit Artifact Search

Status: strictly read-only. **No PostgreSQL connection, no SQL execution, no network or API call, no inspection of `.env`, `.kite/` or any credential file, no existing file modified, no commit, no push.**

Date reference: 2026-12-10. Git HEAD: `17e3802`.

---

## 1. Result

- **The runtime workspace directory used by the L8 runs cannot be established.** The research documents name a relative path, `scratch/l8_4_workspace`. That path is not present in the project, and no directory of that name exists in the locations searched. I have not guessed a path.
- **No candidate SQL, query output, run manifest or execution log was found.** The original L8.8 audit evidence was **not recovered**.
- No September validation workspace is referenced in the repository. The only workspace named in the research record is `scratch/l8_4_workspace`.

---

## 2. Step 1: Workspace identification

### 2.1 What the code does

- `src/research/lab/workflow.py` (`ResearchLabService`) takes `workspace_dir` as a required caller argument. It passes the value to `JsonResearchWorkspaceStore` (`src/research/lab/store.py`, line 44: `self._dir = Path(workspace_dir)`).
- No default is set in the code. No environment variable is read for it (`os.environ` and `getenv` do not appear in `src/research`).
- No L8 run script exists in the repository. `ResearchLabService` is referenced only by `src/research/lab/workflow.py`, `src/research/lab/__init__.py`, and `tests/test_research_lab_e2e.py`. The e2e test uses `TemporaryDirectory()`, so it does not create a persistent workspace.
- No run manifest, command history, or launch configuration for the L8 runs is in the repository (`config/`, `scripts/`, `.claude/`). I did not inspect shell history outside the project.

### 2.2 What the documents say

| Source | Statement | Notes |
|---|---|---|
| `docs/research/L8_7_BODY_TO_RANGE_RATIO.md`, section 10 | `Workspace: scratch/l8_4_workspace (ResearchLabService)` | Relative path. Gives execution IDs `exec_8703205def44`, `exec_d4ee49cdb48b`, `exec_e9c4b297f690`, `exec_ef625f0e5b05`, with result fingerprints. |
| `docs/research/L9_RESEARCH_INDEX.md`, line 31 | `Experiment outputs stored in scratch/l8_4_workspace/l9_3_results.json and l9_4_results.json` | Relative path. |
| `docs/research/L8_8_...`, `L8_13_...` | No workspace path given | — |

The execution IDs are recorded in L8.7 but no file containing them was found (section 3).

### 2.3 Why the runtime path is not established

1. The path is **relative**. It resolves against the working directory of the process that ran the L8 code. The working directory is not recorded in any document.
2. The project root has **no `scratch/` directory** (checked, including ignored entries).
3. Several research documents contain **macOS-style absolute paths** (`/Users/jovin/Projects/ai_trading_desk/...`), for example `L8_0`, `L8_10`, `L8_11`, `L8_12`, `L8_13`, `L8_1B`, `L8_1C`, `L8_1D`, `L8_2B`, and `L7_USER_AND_ARCHITECTURE_GUIDE.md`. The current machine is Windows. This suggests that some research was written on another machine. The L8 runs may have used a different working directory, or may have run on a different machine. This is an inference, not a confirmed fact.
4. The repository contains no record of the cwd, host or operator used for the L8 runs.

---

## 3. Step 2: Search coverage

### 3.1 Locations searched

| Location | Method | Result |
|---|---|---|
| Project root and all repository files (excluding `.venv/`, `.git/`, `.kite/`, `.env`, `__pycache__/`) | Content search for `workspace_dir`, `l8_4_workspace`, `workspace/`, `scratch/`, `September`, `validation workspace`, `--workspace`, `WORKSPACE` | Only code definitions and the two document citations above. No output file. |
| Project root and subdirectories | Name search for `scratch`, `*workspace*`, `research_workspace` (excluding `.venv`) | None found. |
| Name search, `C:\Users\jovin\Projects` (depth 6) | `l8_4_workspace`, `l9_3_results.json`, `l9_4_results.json`, `workspace.json` | None found. |
| Name search, `C:\Users\jovin\AppData\Local\Temp\claude` (depth 6) | Same names | None found. |
| `git worktree list` | Worktrees | Only the main checkout (`17e3802`, `master`). |
| Session scratchpad and sibling session folder | Listing and content search for the audit terms (from the previous step) | No L8 file. Sibling folder empty. |

### 3.2 Locations not searched

- The rest of `C:\Users\jovin` (Desktop, Documents, Downloads, other user folders). These are outside the project and were not searched without instruction, to avoid an unrestricted search of personal files.
- Other machines. The macOS-style paths suggest that a second machine may hold the workspace.
- Shell history and terminal scrollback.
- Binary and database files in the session scratchpad (`pg007/`, `prod_*.pkl`). These were not decoded and their names do not indicate L8 work.

### 3.3 Terms searched

Content terms: `L8.8`, `1193`, `1,193`, `1194`, `1,194`, `2026-08-03`, `2026-12-04`, `15:15`, `15:28`, `15:29`, `O=H=L=C`, `market_bars`, `NIFTY`, `zero-range`, `workspace`, `September`. The terms `NIFTY` and `market_bars` match many source and document files and do not indicate an output file. No SQL or output file containing the audit query appeared under these terms.

File-type search (within the locations above): `*.sql`, `*.csv`, `*.json`, `*.jsonl`, `*.parquet`, `*.xlsx`, `*.log`, and any name containing `result`, `manifest` or `audit`. The only JSON files in the project are configuration and fixtures (`config/`, `.kite/` excluded), and none is a run output.

---

## 4. Step 3: Candidate artifacts

**No candidate contains the original L8.8 SQL, raw query output, per-date counts, the 15:00–15:14 control window, or an execution timestamp.**

The following documents are the only items that point to the L8 workspace. They are **documentation pointers, not evidence**. Hashes are given for traceability.

| Path | Type | Size | Last modified | SHA-256 | Classification |
|---|---|---|---|---|---|
| `docs/research/L8_7_BODY_TO_RANGE_RATIO.md` | Markdown report | 14,265 bytes | 2026-12-09 23:41:31 | `24096bdfd1e638c630873645e3a8159e172d0cac6fd978a663498be57dcc1ede` | Derived summary. Names the workspace and execution IDs. Its statements about the anomaly are summaries. |
| `docs/research/L9_RESEARCH_INDEX.md` | Markdown index | 3,062 bytes | 2026-12-10 00:54:07 | `5a6016758011e7eeff0774d0e895cd485c383c57dc004da668984efd974310a3` | Derived index. Names the L9 result files, which were not found. |
| `docs/research/L8_RESEARCH_INDEX.md` | Markdown index | 6,064 bytes | 2026-12-10 00:25:35 | `3174d85fe672fb5666394e1229740a443f74c7d59ef90f056c60d4a24c3ebf44` | Derived index. No workspace path. Listed for completeness. |

None of these is an original SQL file, a query result, or a run log.

---

## 5. Validation of the L8.8 anomaly claims

- **Original L8.8 SQL:** not found.
- **Raw query output:** not found.
- **Per-date counts:** not present in any local file. The L8.8 document (not a candidate here; see the earlier recovery report) gives aggregate per-minute counts only.
- **15:00–15:14 control window:** not counted in any local file.
- **Execution timestamp and provenance:** not present. The L8 execution IDs are recorded in L8.7 but no run record was found to match them.

**The original L8.8 evidence was not recovered.** The earlier recovery report reached the same conclusion for the locations searched then. This search adds the workspace path, which is unresolved.

---

## 6. Recommendations

1. **Owner to identify the L8 run's working directory.** The fastest route is to check the directory from which the L8 research commands were run, and whether a `scratch/l8_4_workspace` folder exists there. The owner can answer this from their own records without any database access.
2. **Owner to check any other machine** that may have run the L8 workflow (the macOS-style paths suggest this possibility).
3. **If a workspace is found,** hash its JSON files and check its `workspace.json`, `history.jsonl` and result files. Its execution IDs can be compared with the four IDs in L8.7, section 10, to confirm the link. Look for a record of the L8.8 query. Note that the workspace records L7 research executions, not necessarily the L8.8 database audit, which was a separate read-only query.
4. **Do not cite the L8.8 counts as independent evidence** until the original output is found.
5. **Keep G1 pending.** The approved D8 extraction remains the only route to checkable per-date evidence.

---

## 7. Repository state

- Git HEAD: `17e3802` (`master`). Only one worktree.
- This report is the only new file. No existing file was modified, moved, renamed or deleted.
- Nothing was committed or pushed.
- Pre-existing uncommitted work, including `config/nse_calendar.json`, was not touched.
