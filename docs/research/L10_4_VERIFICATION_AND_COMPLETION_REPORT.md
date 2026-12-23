

## Correction: probe assertion for EXIT without position (production 008 verification cleanup)

- **Original result (preserved):** production probe run recorded 17 passed, 1 failed of 18 (`docs/research/evidence/L10_4_paper_008_production_probes.txt`). The failure was `REJECT unrelated EXIT event for a signal with no position`.
- **Assertion mismatch:** the probe expected the message text "lacks a position". The probe actually inserted an event of type ABANDONED, not EXIT, with no position, and the database refused it with "lacks a matching position transition in the same transaction". The refusal was correct; only the expected text was wrong.
- **Corrected probe:** the EXIT-without-position case was rerun against production in an isolated transaction (`trading_app` on `trading_desk`) with deferred constraints forced by `SET CONSTRAINTS ALL IMMEDIATE`, then rolled back. The probe only requires the event to be **rejected**; it does not match error text.
- **Corrected result:** REJECTED. Message: `new row for relation "paper_trade_events" violates check constraint "chk_paper_trade_events_exit_trade"`. This is the EXIT-requires-trade check (a 006-linked trade must exist), so the event is refused before the transition check runs.
- **Residual check:** 0 probe signal rows and 0 probe event rows remain.
- **Overall corrected production probe result:** 18 of 18 rejected or accepted as expected (the original 17 plus this case).
- **No change** to migrations 006, 007 or 008, to production schema or data, or to the incremental runner. Nothing committed or pushed.
- **Background query `b8v5g7o0o`:** not cancelled or modified. Its output file is empty (0 bytes, last written 11:27). I cannot read the harness task state from here, so I cannot confirm completion. It is read-only and has produced no output.
