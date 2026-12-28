"""QORVEX order management system (M4.2).

Deterministic broker-order lifecycle: enforced state transitions, idempotent submission,
write-ahead persistence, fills-only positions and stranded-order recovery. The OMS talks to a
broker only through :class:`~src.execution.oms.broker.BrokerOrderPort`; in this repository the
only implementation is the deterministic mock. Real execution stays gated by
``src.execution.gates``.
"""
