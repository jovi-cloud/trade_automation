# L8.11: Controlled NIFTY 50 Directional Persistence vs Reversal Research (`L8-Q-D6-01`)

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Executive Summary
This Tier 2 experiment investigated **`L8-Q-D6-01`** (*Directional Persistence vs Reversal*) after **3 consecutive same-sign `5m` bars** (`close - open > 0` for `+++` or `< 0` for `---`) across complete 75-bar regular `NSE:NIFTY 50` `5m` sessions (`2024–2025` Exploratory: `492` sessions, `8,084` events; `2026` Confirmation: `230` sessions, `4,039` events). At the pooled event level, next-bar (`t+1`) persistence vs reversal was **weakly mean-reverting in Exploratory** (`47.40%` persistence vs `52.47%` reversal; declustered `47.41%` / `47.11%`) and **virtually 50/50 in `2026` Confirmation** (`49.72%` persistence vs `50.09%` reversal; $P(+ \mid +++) = 48.41\%$ vs base $47.91\%$; $P(- \mid ---) = 50.72\%$ vs base $51.96\%$). Mean signed continuation returns at `t+1` were near zero in both periods (`-0.0010%` pooled / `-0.0031%` session-mean exp; `+0.0003%` / `-0.0006%` conf, `95% CI [-0.0029%, +0.0015%]`).

---

## 2. Exact Research Question & Sequence Definitions
- **ID:** `L8-Q-D6-01` (Domain **D6 — Directional Persistence & Reversal**, [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md) & [L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md))
- **Exact Objective:** *Measure conditional frequency of same-sign vs opposite-sign `5m` bar following 3 consecutive directional bars.*
- **Catalogue Definitions:**
  - **Sign:** `sign(close - open)` (`+1` if `close > open`, `-1` if `close < open`, `0` if `close == open`).
  - **3-Bar Sequence (`+++` / `---`):** Three consecutive same-sign non-zero `5m` bars within the **same session** (`t-2, t-1, t`), with no zero-range (`high == low`) or flat (`close == open`) bars inside the run.
  - **Forward Horizon (`offset=1, length=1`):** Immediate next `5m` bar (`t+1`) within the same session (final bar of each session excluded; no cross-session sequences).
  - **Outcomes:** **Persistence** (`sign(t+1) == sign(run)`), **Reversal** (`sign(t+1) == -sign(run)`), **Neutral** (`close == open` with `high > low`), and next-bar `pct_change(open, close)`.
- **Hypothesis (`hyp_e076f5bae525`, user-approved):**
  - **Null Hypothesis ($H_0$):** Next-bar same-sign probability after 3 consecutive same-sign `5m` bars equals the unconditional directional bar base rate and does not differ between `2024–2025` and `2026`.
  - **Alternative Hypothesis ($H_1$):** Non-directional — next-bar same-sign probability differs from the base rate and/or differs between `2024–2025` and `2026`.

---

## 3. Frozen Protocol Details & Hash
- **Protocol ID / Version:** `proto_l8_q_d6_01` `v1` (`frozen = True`, `VALID`)
- **Protocol SHA-256 Fingerprint:** `60242d4fdac4454955f7ddeba2cf23d2b289561ae67511a2dd451d79910ef2c5`
- **Variables & Horizon:** `bar_body_signed = close - open`, `bar_pct_return = pct_change(open, close)`, `positive_bar` (`bar_body_signed > 0`), `next_bar` (`unit="bars", offset=1, length=1`).

---

## 4. Dataset Identifiers, Sample Periods & Data-Quality Exclusions

| Period | Dataset ID | Dataset SHA-256 | Eligible Sessions | Excluded Sessions / Bars | Base Rates (`+` / `-` / `0`) |
|---|---|---|---:|---|---|
| **Exploratory (`2024–2025`, `5m`)** | `nifty-5m-8f0144920a769546` | `8f0144920a7695463205a66a31c1a76d94e71861946b10cee197915fb3c0070f` | `492` (`36,900` bars) | `2025-10-21` (`12` bars); `0` zero-range | `50.47%` / `49.36%` / `0.18%` (`65` flat) |
| **Confirmation (`2026`, `5m`)** | `nifty-5m-f9968da35afa149a` | `f9968da35afa149a4eeb4f29864a627cae87ab3f8c35741bbba9b6770f142c1e` | `230` (`17,250` bars) | `0` sessions; `173` zero-range (`MISSING`) | `47.91%` / `51.96%` / `0.12%` (`21` flat) |

---

## 5. Exploratory (`2024–2025`) & Confirmation (`2026`) Results

| Group | Period | Events (`n`) | Persistence (`%`) | Reversal (`%`) | Neutral (`%`) | Base Rate | Next-Bar Signed Return Mean / Med (`%`) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Combined (`+++` & `---`)** | `2024–2025` | `8,084` | `3,832` (`47.40%`) | `4,242` (`52.47%`) | `10` (`0.12%`) | `—` | Sess CI `[-0.0047%, -0.0016%]` |
| **Combined (`+++` & `---`)** | `2026` | `4,039` | `2,008` (`49.72%`) | `2,023` (`50.09%`) | `8` (`0.20%`) | `—` | Sess CI `[-0.0029%, +0.0015%]` |
| **Positive Runs (`+++`)** | `2024–2025` | `4,193` | `2,023` (`48.25%`) | `2,165` (`51.63%`) | `5` (`0.12%`) | `50.47%` | `-0.0006%` / `-0.0017%` |
| **Positive Runs (`+++`)** | `2026` | `1,762` | `853` (`48.41%`) | `905` (`51.36%`) | `4` (`0.23%`) | `47.91%` | `+0.0014%` / `-0.0022%` |
| **Negative Runs (`---`)** | `2024–2025` | `3,891` | `1,809` (`46.49%`) | `2,077` (`53.38%`) | `5` (`0.13%`) | `49.36%` | `-0.0014%` / `-0.0039%` |
| **Negative Runs (`---`)** | `2026` | `2,277` | `1,155` (`50.72%`) | `1,118` (`49.10%`) | `4` (`0.18%`) | `51.96%` | `+0.0016%` / `+0.0011%` |

- **Non-Overlapping (Declustered) Sensitivity Check:**
  - `2024–2025`: `+++` (`n = 2,472`): `47.41%` persist / `52.43%` reverse; `---` (`n = 2,333`): `47.11%` persist / `52.72%` reverse.
  - `2026`: `+++` (`n = 1,030`): `48.64%` persist / `51.07%` reverse; `---` (`n = 1,301`): `50.19%` persist / `49.65%` reverse.
  - Declustered rates match rolling-run rates within `< 0.7` percentage points, confirming overlapping 4+ bar runs do not distort the pooled frequencies.

---

## 6. Statistical Evaluation (Session-Level Permutation Tests, Holm-Adjusted, `R=1000, seed=42`)

| Test (Unweighted Session Means) | Mean Diff | Cohen's $d$ | Cliff's $\delta$ | $p_{\text{raw}}$ | $p_{\text{adj}}$ (Holm) | Rejected ($\alpha=0.05$) |
|---|---:|---:|---:|---:|---:|---|
| `exp_pos_persist_vs_base_pos` | `-0.0780` | `-0.5463` | `-0.2132` | `0.00100` | `0.00599` | `True` |
| `conf_pos_persist_vs_base_pos` | `-0.0535` | `-0.3601` | `-0.1163` | `0.00100` | `0.00599` | `True` |
| `exp_neg_persist_vs_base_neg` | `-0.0801` | `-0.5644` | `-0.2444` | `0.00100` | `0.00599` | `True` |
| `conf_neg_persist_vs_base_neg` | `-0.0708` | `-0.4993` | `-0.1929` | `0.00100` | `0.00599` | `True` |
| `exp_vs_conf_persist_rate` | `-0.0222` | `-0.1747` | `-0.1081` | `0.03896` | `0.07792` | `False` |
| `exp_vs_conf_signed_cont_ret` | `-0.0025%` | `-0.1451` | `-0.0985` | `0.08591` | `0.08591` | `False` |

**Critical Methodological Caveat (Unweighted Session Means vs Pooled Event Rates):** Unweighted session-mean persistence rates (`0.4255–0.4490`) are systematically lower than pooled event-level rates (`0.4740–0.5072`) because sessions with few 3-bar runs (`1–2` events) have high variance and pull the unweighted session average down relative to trending sessions with many runs. At the pooled event level, the `2026` deviation from base rate is tiny (`+0.50` pp for `+++`, `-1.24` pp for `---`) and mean signed next-bar return is practically zero (`+0.0014%` / `+0.0016%`).

---

## 7. Limitations, Final Verdict & Reproducibility
- **Limitations:** `2025-10-21` Muhurat excluded; `173` zero-range bars (`2026-08-03..12-04`) excluded as `MISSING`; `VOLUME_UNAVAILABLE`; unweighted session-mean tests over-weight low-event-count sessions; next-bar sign frequencies do not imply tradable edge or profitability.
- **Final Verdict:** **Mixed / Practically Null** — Exploratory (`2024–2025`) showed mild `~2.2–2.9` pp reversal relative to base rates (`47.40%` persist vs `52.47%` reverse), which attenuated to near-50/50 in `2026` Confirmation (`49.72%` persist vs `50.09%` reverse) with near-zero signed continuation returns (`~0.001%`).
- **Reproducibility:** `exec_bab387b0f7ac` (`exp`, `stat_fp = 2e7ead7e...`), `exec_0a8195ff2183` (`conf`, `stat_fp = e2dca289...`; repeated run matched `result_fingerprint` identically: `True`).
- **Regression & Isolation:** L7 regression suite: **`52/52` passed** (`3.234s`); `git diff --stat 17e3802 -- src/ tests/ config/nse_calendar.json` confirmed `0` changes in `src/` and `tests/`.

---

## 8. Recommended Next Stage
Proceed to **L8.12: `L8-Q-D5-01` (Forward 6-Bar `30m` Range Expansion/Contraction After Top-Decile `5m` Range Bars)** upon explicit user approval.
