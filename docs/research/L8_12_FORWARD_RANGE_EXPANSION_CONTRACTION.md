# L8.12: Controlled NIFTY 50 Forward 30-Minute Range Expansion/Contraction Research (`L8-Q-D5-01`)

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Executive Summary
This final Tier 2 experiment investigated **`L8-Q-D5-01`** (*Forward 6-Bar / 30-Minute Range Expansion/Contraction After Top-Decile `5m` Range Bars*) across complete 75-bar regular `NSE:NIFTY 50` `5m` sessions (`2024–2025` Exploratory: `492` sessions; `2026` Confirmation: `230` sessions). Using the top-decile threshold (`P90 = 39.20` pts) frozen strictly from Exploratory (`2024–2025`, `36,900` bars) prior to Confirmation evaluation, **two complementary facts** emerged:
1. **Elevated Post-Event Volatility vs Control:** Forward 6-bar (`30m`) mean `5m` bar range after top-decile bars was substantially higher than after non-top-decile control bars in both Exploratory (`36.80` vs `19.85` pts; session-level `diff = +7.69` pts, Cohen's $d = 0.9227$, `p_adj = 0.00400`) and Confirmation (`33.92` vs `21.40` pts; session-level `diff = +6.17` pts, $d = 0.9202$, `p_adj = 0.00400`). Non-overlapping declustered events (`31.97` pts exp; `31.35` pts conf) confirmed this is not an overlap artifact.
2. **Contraction Relative to the Spike Bar Itself:** Relative to the qualifying top-decile bar (`> 39.20` pts), **91.3%** (Exploratory) and **94.5%** (Confirmation) of forward 6-bar mean ranges **contracted** (`median ratio = 0.60–0.61×` of the anchor bar range), with `~40%` of top-decile events occurring in the opening `09:15–10:00 IST` (`B1`) bucket.

---

## 2. Exact Research Question & Threshold Methodology
- **ID:** `L8-Q-D5-01` (Domain **D5 — Range Expansion & Contraction**, [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md) & [L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md))
- **Exact Objective:** *Compare forward 6-bar (`30m`) mean range following wide-range `5m` bars vs non-wide bars.*
- **Top-Decile Threshold (`P90_exp = 39.20` pts):** Computed strictly from `2024–2025` Exploratory complete 75-bar sessions (`n = 36,900` bars) before protocol freeze; applied unchanged to `2026` Confirmation (zero confirmation leakage).
- **Hypothesis (`hyp_7b72bfd966ab`, user-approved):**
  - **Null Hypothesis ($H_0$):** Forward 6-bar (`30m`) mean `5m` range following top-decile range bars (`bar_range > 39.20` pts) does not differ from non-top-decile bars (`bar_range <= 39.20` pts), nor between `2024–2025` and `2026`.
  - **Alternative Hypothesis ($H_1$):** Non-directional — forward 6-bar mean range differs between top-decile and non-top-decile bars and/or between `2024–2025` and `2026`.

---

## 3. Frozen Protocol Details & Hash
- **Protocol ID / Version:** `proto_l8_q_d5_01` `v1` (`frozen = True`, `VALID`)
- **Protocol SHA-256 Fingerprint:** `eda5fd12cad7edc544eae0f0b017b45d740c85a19c189fcff52b359481bd1b24`
- **Variables, Event & Horizon:** `bar_range = high - low`, `top_decile_range_bar` (`bar_range > 39.20`), `fwd_6_bars` (`unit="bars", offset=1, length=6`, anchor bar excluded), `comparison_groups = ("event_bars", "non_event_bars")`.

---

## 4. Dataset Identifiers, Event Construction & Exclusions

| Period | Dataset ID | Eligible Sessions (Paired) | Excluded Sessions | Insufficient Lookahead Excl. | Event Bars (`> 39.20`) | Control Bars (`<= 39.20`) |
|---|---|---:|---|---:|---:|---:|
| **Exploratory (`2024–2025`, `5m`)** | `nifty-5m-8f0144920a769546` | `492` (`485`) | `2025-10-21` (`12` bars) | `2,952` (final `6` bars/sess) | `3,461` (`40.7%` in `B1`) | `30,487` |
| **Confirmation (`2026`, `5m`)** | `nifty-5m-f9968da35afa149a` | `230` (`228`) | `0` | `1,380` (final `6` bars/sess) | `1,806` (`39.8%` in `B1`) | `14,064` |

- **Overlap & Boundary Rules:** Forward 6-bar windows (`t+1..t+6`) never cross session boundaries; anchor bars `15:00–15:25` are excluded (`insufficient_lookahead`). Overlapping events are handled via (a) `overlapping_windows=True` + session-level pairing (`485` exp, `228` conf sessions) and (b) non-overlapping declustering (`min 7-bar spacing`). `0` zero-range bars occurred in anchor positions (`15:15`/`15:20` fall in the excluded `15:00–15:25` tail). `VOLUME_UNAVAILABLE` respected.

---

## 5. Exploratory & Confirmation Forward 6-Bar (`30m`) Findings

| Metric | Exp Event (`n=3,461`) | Exp Control (`n=30,487`) | Conf Event (`n=1,806`) | Conf Control (`n=14,064`) |
|---|---:|---:|---:|---:|
| **Forward 6-Bar Mean Range (pts)** | `36.80` | `19.85` | `33.92` | `21.40` |
| **Forward 6-Bar Median Range (pts)** | `32.37` | `18.09` | `32.37` | `19.98` |
| **Std Dev / IQR (pts)** | `20.77 / 16.09` | `8.28 / 9.22` | `10.96 / 13.58` | `8.10 / 10.18` |
| **P05 / P95 (pts)** | `18.67 / 65.81` | `10.38 / 34.91` | `19.29 / 53.79` | `11.35 / 36.46` |
| **Session-Mean 95% CI (pts)** | `[27.72, 29.38]` | `[20.16, 21.48]` | `[27.53, 29.25]` | `[21.39, 22.97]` |
| **6-Bar Window `max(H)-min(L)` Mean** | `94.78` (`med 79.30`) | `50.71` (`med 43.60`) | `88.70` (`med 80.50`) | `54.92` (`med 48.90`) |
| **Declustered Non-Overlapping Mean** | `31.97` (`n=1,487`) | `—` | `31.35` (`n=782`) | `—` |
| **Expansion / Contraction vs Anchor** | `8.7%` / `91.3%` (`med 0.60×`) | `—` | `5.5%` / `94.5%` (`med 0.61×`) | `—` |

---

## 6. Statistical Evaluation (Session-Level Permutation Tests, Holm-Adjusted, `R=1000, seed=42`)

| Comparison | Mean Diff (pts) | Rel Diff | Cohen's $d$ | Hedges' $g$ | Cliff's $\delta$ | $p_{\text{raw}}$ | $p_{\text{adj}}$ (Holm) | Rejected ($\alpha=0.05$) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `exp_event_vs_control_fwd6` | `+7.6906` | `+36.95%` | `+0.9227` | `+0.9219` | `+0.6059` | `0.00100` | `0.00400` | `True` |
| `conf_event_vs_control_fwd6` | `+6.1662` | `+27.74%` | `+0.9202` | `+0.9187` | `+0.4911` | `0.00100` | `0.00400` | `True` |
| `exp_vs_conf_event_fwd6` | `+0.1139` | `+0.40%` | `+0.0134` | `+0.0134` | `-0.0237` | `0.87313` | `0.87313` | `False` |
| `exp_vs_conf_control_fwd6` | `-1.4105` | `-6.35%` | `-0.1976` | `-0.1974` | `-0.1716` | `0.01399` | `0.02797` | `True` |

---

## 7. Qualified Comparison with Earlier L8 Findings
- **Vs D4 (`L8.6`):** `D4` established static positive lag-1 bar-range autocorrelation (`0.40–0.53`). `D5` measures conditional **30-minute (6-bar)** range following **top-decile spikes (`> 39.20` pts)**, showing that elevated range persists for 30 minutes above baseline (`+28%–37%` session-level, $d = 0.92$) even though `91%–95%` of sequences contract relative to the initial spike bar.
- **Vs D2 (`L8.5`):** `~40%` of top-decile bars occur in `B1` (`09:15–10:00 IST`), so part of the post-event elevation reflects opening-session volatility regime (`D2`) alongside volatility clustering (`D4`).
- **Vs D6 (`L8.11`):** Unlike directional persistence (`D6`, which was mixed/null at `~50/50`), **range volatility persistence (`D5`) is large and replicates cleanly (`p_adj = 0.00400`, `exp_vs_conf p_adj = 0.87313`)**. Volatility magnitude persists; bar direction does not.

---

## 8. Limitations, Final Verdict & Reproducibility
- **Limitations:** `2025-10-21` Muhurat excluded; `~40%` `B1` time-of-day concentration; cross-session volatility clustering; `VOLUME_UNAVAILABLE`; post-spike range elevation is a volatility property and does **not** imply directional predictability or trading profitability.
- **Final Verdict:** **Supported (for post-top-decile 30m range elevation above control, $d = 0.92$, `p_adj = 0.00400`, with `91%–95%` relative contraction from the initial spike bar and full `2026` replication)**.
- **Reproducibility:** `exec_1d0717c3f8b5` (`exp`, `stat_fp = 444dd818...`), `exec_d06be9d4512e` (`conf`, `stat_fp = 41e55e5d...`; repeated non-persisted run matched `result_fingerprint` identically: `True`).
- **Regression & Isolation:** L7 regression suite: **`52/52` passed** (`3.690s`); `git diff --stat 17e3802 -- src/ tests/ config/nse_calendar.json` confirmed `0` changes in `src/` and `tests/`.

---

## 9. Recommended L8 Closure Plan (L8.13)
All Tier 1 (`D1`, `D2`, `D4`, `D7`) and core Tier 2 (`D3`, `D7-02`, `D6`, `D5`) research questions are now complete, while `D8` (`VOLUME_UNAVAILABLE`) and Tier 3 `D9`–`D12` (L7.4 single-session/timeframe AST scope) are formally documented as blocked. Upon explicit user approval, proceed to **L8.13: Final L8 Programme Synthesis, Archive & Closure**.
