# Cursor Next Task Brief: M2.4 — NIFTY Breadth and Constituent Participation Foundation

> **STOP RULE:** Do NOT start M2.4 until the owner explicitly instructs Cursor to begin.

## 1. Objective

Enable QORVEX to distinguish broad NIFTY 50 constituent participation from index movements concentrated in a small number of heavyweight stocks.

## 2. Required Research Areas

- Point-in-time NIFTY 50 constituent membership.
- Effective dates (`effective_from`, `effective_to`) and historical membership changes.
- Advancing, declining, and unchanged constituents.
- Breadth ratios (advance/decline ratio, net advances).
- Percentage of constituents above moving averages.
- Participation and concentration (top-N contributor share).
- Constituent contribution analysis where authorised weights exist.
- Leadership persistence.
- Breadth regimes.
- Historical validation without survivorship bias.
- Source permissions and provenance.

## 3. Critical Limitations & Rules

- Do **not** use today's constituents to represent historical membership (no survivorship bias).
- Do **not** fabricate constituent weights or membership.
- Do **not** scrape NSE websites without authorisation.
- Do **not** assume Kite access grants permanent storage/replay rights.
- Do **not** purchase subscriptions or activate external services.
- If historical membership or weights are unavailable, implement the permission-gated research foundation and `SYNTHETIC_TEST_FIXTURE` tests only.
- Never represent synthetic breadth as actual market breadth.

## 4. Expected Deliverables

- Independent `src/breadth_intelligence/` module (or justified equivalent after repository inspection).
- Source registry and fail-closed permission checks.
- Point-in-time constituent membership model.
- Independent SQLite WAL research storage.
- Breadth & concentration analytics.
- Quality and provenance controls.
- Read-only research inspection service.
- Focused deterministic tests (`tests/test_m2_4_breadth_intelligence.py`).
- Implementation, source permissions, and final verification documentation in `docs/research/`.

## 5. Acceptance Criteria

- Zero survivorship bias in historical membership queries (`as_of`).
- Zero look-ahead bias.
- Zero fabricated genuine observations.
- Synthetic fixtures clearly separated (`allow_synthetic=False` by default).
- Permission checks fail closed (`AVAILABLE_AND_AUTHORISED` required).
- Missing data remains missing (`None` / `MISSING_DATA`), never `0`.
- `as_of` queries behave correctly.
- Focused and regression tests pass.
- Existing databases, datasets, and risk settings (`7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`) remain untouched.
