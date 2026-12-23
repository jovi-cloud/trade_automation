"""M3.3 discovery engine: one orchestrator over the shared measurement, validation and publication services.

Run order (each step uses only what the previous steps produced):
 1. Frame and periods (discovery / confirmation / holdout by session).
 2. Hypotheses: the pre-specified library plus autonomous candidates generated from the DISCOVERY frame.
 3. Direction fixing from DISCOVERY data only (or the pre-declared sign of trade-like setups).
 4. Registration (definitions, fingerprints, full screening log) before any confirmation/holdout use.
 5. Evaluation of every hypothesis once; Bonferroni over m testable hypotheses; statuses.
 6. Descriptive analyses, combination comparisons and ranking dimensions.
 7. Atomic publication; earlier runs with a different configuration are marked STALE.
Re-running the same dataset and configuration reproduces the results hash and is not republished.
Nothing here reads or writes live trading, risk, execution or the M3.2 evidence store.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

import numpy as np

from .descriptive import describe_all
from .evaluation import (
    DISCOVERY_VALIDATION_VERSION,
    DiscoveryValidationConfig,
    Periods,
    decide,
    discovery_direction,
    economic_verdict,
    evaluate_raw,
)
from .frame import FEATURE_VERSION, FRAME_VERSION, MarketFrame
from .generator import GENERATOR_VERSION, GeneratorConfig, generate
from .hypotheses import (
    CLAIM_ECONOMIC,
    HYPOTHESIS_SCHEMA_VERSION,
    KIND_EVENT,
    KIND_UNTESTABLE,
    STATUS_STALE,
    STATUS_TIER,
    HypothesisSpec,
    registry_fingerprint,
)
from .library import LIBRARY_VERSION, Context, build, prespecified_specs
from .measures import MEASURE_VERSION, measure_events
from .stats import STATS_METHOD_VERSION, bh_qvalues
from .store import DiscoveryStore

DISCOVERY_ENGINE_VERSION = "discovery_engine.m33.v1"
RESULT_BASIS = "UNDERLYING_INDEX_RESEARCH"
DISCOVERY_LIMITATIONS = (
    "UNDERLYING_INDEX_RESEARCH: NIFTY 50 index candles with the approved research cost model on a notional "
    "INR 10,000 index position; not option prices, spreads, fills or options strategy returns.",
    "OHLC only; volume is zero throughout: no volume, order-flow, participant or institutional inference.",
    "NSE calendar verified only from 2024-01-01; earlier holidays/closures are derived from the data (unverified); "
    "no verified expiry or economic-event dates exist, so those effects were not tested.",
    "Thresholds are PROVISIONAL; PROMISING is not tradable and VALIDATED is historical evidence, not a signal.",
    "Discovery research never feeds the live engine: results live in a separate store the provider does not read.",
)
_DIRECTIONAL_BUILDERS = {"slot_drift", "every_session_bar", "sequence_regime", "feature_extreme"}


@dataclass(frozen=True)
class DiscoveryRunConfig:
    validation: DiscoveryValidationConfig = field(default_factory=DiscoveryValidationConfig)
    generator: GeneratorConfig = field(default_factory=GeneratorConfig)
    include_autonomous: bool = True
    only_ids: tuple[str, ...] = ()

    def describe(self, cost_model) -> dict[str, Any]:
        return {"validation": asdict(self.validation), "generator": asdict(self.generator),
                "include_autonomous": self.include_autonomous, "only_ids": list(self.only_ids),
                "cost_model": cost_model.describe(),
                "versions": {"engine": DISCOVERY_ENGINE_VERSION, "frame": FRAME_VERSION, "features": FEATURE_VERSION,
                             "library": LIBRARY_VERSION, "generator": GENERATOR_VERSION, "measures": MEASURE_VERSION,
                             "validation": DISCOVERY_VALIDATION_VERSION, "stats": STATS_METHOD_VERSION,
                             "hypothesis_schema": HYPOTHESIS_SCHEMA_VERSION}}


@dataclass
class DiscoveryReport:
    run_id: str
    published: bool
    duplicate_of: str | None
    config_fingerprint: str
    registry_fingerprint: str
    results_hash: str
    m: int
    adjusted_alpha: float
    periods: dict[str, Any]
    status_counts: dict[str, int]
    results: list[dict[str, Any]]
    screening: list[dict[str, Any]]
    descriptive: dict[str, Any]
    frame: dict[str, Any]
    stale_marked: int = 0


def _clean(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return None if not math.isfinite(v) else round(v, 10)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    return o


def _hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def _tested_direction(spec: HypothesisSpec) -> str:
    s = spec.expected_sign or 1
    if spec.builder in _DIRECTIONAL_BUILDERS:
        return "LONG" if s > 0 else "SHORT"
    if spec.kind == KIND_EVENT:
        return "WITH the condition's direction (continuation)" if s > 0 else "AGAINST the condition (reversal/fade)"
    return "positive" if s > 0 else "negative"


def _explain(spec: HypothesisSpec, raw: dict[str, Any], dec: dict[str, Any], econ: str, periods: dict) -> str:
    if spec.kind == KIND_UNTESTABLE:
        return f"{spec.title}: not tested — {spec.untestable_reason}"
    h = raw["blocks"]["HOLDOUT"]
    hp = periods["HOLDOUT"]
    if spec.kind == KIND_EVENT:
        g, n_, nt = h.get("gross_mean"), h.get("n"), h.get("net_mean")
        body = (f"Tested {_tested_direction(spec)} ({spec.direction_source.replace('_', ' ').lower()}). In the holdout "
                f"({hp['first_session']} to {hp['last_session']}) {n_} trades averaged "
                f"{'n/a' if g is None else f'{g:+.4f}%'} gross and {'n/a' if nt is None else f'{nt:+.4f}%'} net per "
                f"trade after the approved 0.60% round-trip cost ({econ.replace('_', ' ').lower()}).")
    else:
        e, n_ = h.get("effect"), h.get("n")
        corr = h.get("corr")
        body = (f"Discovery fixed a {_tested_direction(spec)} {'mean deviation' if raw.get('mode') == 'MEAN' else 'slope'}. "
                f"Holdout ({hp['first_session']} to {hp['last_session']}): effect "
                f"{'n/a' if e is None else f'{e:+.4g}'}"
                f"{'' if corr is None else f' (correlation {corr:+.3f})'}, z={h.get('z') or float('nan'):.2f}, n={n_}.")
    return f"{spec.title}. {body} Status {dec['status']}: {dec['reasons'][0]}"


def _rank_dims(spec, raw, dec, econ, q) -> dict[str, Any]:
    if spec.kind == KIND_UNTESTABLE:
        return {}
    b = raw["blocks"]
    d, h = b["DISCOVERY"], b["HOLDOUT"]
    eff = (lambda x: x.get("mean")) if spec.kind == KIND_EVENT else (lambda x: x.get("oriented_effect"))
    ret = (eff(h) / eff(d)) if eff(d) and eff(h) is not None and eff(d) > 0 else None
    wf = [f for f in raw["walk_forward"] if f["evaluable"]]
    yrs = [y for y in raw["years"].values() if y["evaluable"]]
    reg = raw.get("regimes_holdout", {})
    key = "mean" if spec.kind == KIND_EVENT else "effect"
    min_n = 20 if spec.kind == KIND_EVENT else 100
    signs = {np.sign(v[key]) for v in reg.values() if v.get(key) is not None and v["n"] >= min_n and v[key] != 0}
    return {
        "statistical_evidence": {"holdout_p": h.get("p"), "holdout_z": h.get("z"), "bh_q": q},
        "oos_retention": ret,
        "sample_size": {"discovery": d["n"], "confirmation": b["CONFIRMATION"]["n"], "holdout": h["n"]},
        "net_economic_value": {"holdout_net_mean_pct": h.get("net_mean"), "verdict": econ},
        "stability": {"walk_forward": f"{sum(f['passed'] for f in wf)}/{len(wf)}",
                      "years": f"{sum(y['passed'] for y in yrs)}/{len(yrs)}"},
        "drawdown": (h.get("economics") or {}).get("max_drawdown_pct"),
        "robustness": {"sensitivity": f"{sum(v['passed'] for v in raw['sensitivity'])}/{len(raw['sensitivity'])}",
                       "regime_dependent": len(signs) > 1,
                       "symmetry": next((c["passed"] for c in dec["checks"] if c["name"] == "direction_symmetry"), None)},
    }


class DiscoveryEngine:
    def __init__(self, store: DiscoveryStore | None = None) -> None:
        self.store = store

    def build_specs(self, frame: MarketFrame, periods: Periods, config: DiscoveryRunConfig
                    ) -> tuple[list[HypothesisSpec], list[dict[str, Any]]]:
        specs = prespecified_specs()
        screening: list[dict[str, Any]] = []
        if config.include_autonomous:
            auto, screening = generate(frame.head(periods.discovery_end), config.generator)
            specs += auto
        if config.only_ids:
            specs = [s for s in specs if s.hypothesis_id in config.only_ids]
        for s in specs:
            s.validate()
        return specs, screening

    def run(self, frame: MarketFrame, *, dataset: dict[str, Any], cost_model, config: DiscoveryRunConfig = DiscoveryRunConfig(),
            m32_events: dict[str, list[tuple[int, int]]] | None = None, publish: bool = True,
            progress: Callable[[str], None] | None = None, program: Any = None,
            extra_artifacts: dict[str, Any] | None = None) -> DiscoveryReport:
        """Run the M3.3 library, or a separate research program (M3.4+) through the same services.

        A program supplies prepare(frame, ctx, periods), build_specs(frame, periods, ctx, config),
        descriptive(frame, periods, ctx), describe() and limitations; its description joins the
        configuration fingerprint, so its runs never collide with M3.3 runs.
        """
        log = progress or (lambda _m: None)
        config.validation.validate()
        cost_model.validate()
        periods = Periods.for_sessions(frame.S, config.validation)
        ctx = Context(discovery_end=periods.discovery_end)
        if m32_events is not None:
            ctx.cache["m32_events"] = m32_events
        if program is not None:
            program.prepare(frame, ctx, periods)
            specs, screening = program.build_specs(frame, periods, ctx, config)
        else:
            specs, screening = self.build_specs(frame, periods, config)
        if m32_events is None:
            specs = [s for s in specs if s.builder != "m32_pattern"]
        log(f"hypotheses: {len(specs)} ({sum(s.origin != 'PRE_SPECIFIED' for s in specs)} autonomous); "
            f"screened candidates: {len(screening)}")
        resolved = []
        for s in specs:
            if s.kind == KIND_UNTESTABLE:
                resolved.append(s)
                continue
            sign, disc = discovery_direction(s, frame, ctx, cost_model, periods)
            resolved.append(s.with_sign(sign, "PRE_DECLARED" if s.fixed_sign else "DISCOVERY_PERIOD", _clean(disc)))
        specs = resolved
        reg_fp = registry_fingerprint(specs)
        cfg_desc = config.describe(cost_model)
        cfg_desc["dataset"] = {k: dataset.get(k) for k in ("dataset_id", "file_sha256", "content_hash")}
        cfg_desc["frame_content_hash"] = frame.content_hash()
        if program is not None:
            cfg_desc["program"] = program.describe()
        cfg_fp = _hash(cfg_desc)
        run_id = f"D-{uuid.uuid4().hex[:12]}"
        period_desc = periods.describe(frame)

        duplicate_of = None
        if publish and self.store is not None:
            for prior in self.store.runs():
                if (prior["dataset_id"] == dataset["dataset_id"] and prior["config_fingerprint"] == cfg_fp
                        and prior["registry_fingerprint"] == reg_fp and prior["results_hash"]):
                    duplicate_of = prior["run_id"]
                    break
        will_publish = publish and self.store is not None and duplicate_of is None
        spec_dicts = [s.describe() for s in specs]
        if will_publish:
            self.store.register(run_id, dataset_id=dataset["dataset_id"], dataset_partition=dataset["partition"],
                                config_fingerprint=cfg_fp, registry_fingerprint=reg_fp, config=_clean(cfg_desc),
                                specs=_clean(spec_dicts), screening=_clean(screening))
            log(f"registered {len(specs)} hypotheses in run {run_id} before evaluation")

        raws = {}
        for i, s in enumerate(specs, start=1):
            raws[s.hypothesis_id] = evaluate_raw(s, frame, ctx, cost_model, periods, config.validation)
            if i % 25 == 0:
                log(f"evaluated {i}/{len(specs)}")
        testable = [s for s in specs if s.kind != KIND_UNTESTABLE]
        m = len(testable)
        adj = config.validation.alpha / max(1, m)
        decisions = {s.hypothesis_id: decide(s, raws[s.hypothesis_id], config.validation, m) for s in specs}
        hold_p = [raws[s.hypothesis_id]["blocks"]["HOLDOUT"].get("p") if s.kind != KIND_UNTESTABLE else None
                  for s in specs]
        qvals = dict(zip([s.hypothesis_id for s in specs], bh_qvalues(hold_p)))
        comparisons = self._combination_comparisons(specs, raws, frame, ctx, cost_model, periods)

        results = []
        for s in specs:
            raw, dec = raws[s.hypothesis_id], decisions[s.hypothesis_id]
            econ = economic_verdict(s, raw, adj) if s.kind != KIND_UNTESTABLE else "NOT_TESTED"
            res = {"hypothesis_id": s.hypothesis_id, "fingerprint": s.fingerprint(), "title": s.title,
                   "domain": s.domain, "origin": s.origin, "kind": s.kind, "claim": s.claim,
                   "expected_sign": s.expected_sign, "direction_source": s.direction_source,
                   "tested_direction": _tested_direction(s) if s.kind != KIND_UNTESTABLE else None,
                   "status": dec["status"], "reasons": dec["reasons"], "checks": dec["checks"],
                   "economic_verdict": econ, "bh_q": qvals.get(s.hypothesis_id),
                   "explanation": _explain(s, raw, dec, econ, period_desc),
                   "ranking": _rank_dims(s, raw, dec, econ, qvals.get(s.hypothesis_id)),
                   "comparison": comparisons.get(s.hypothesis_id), "raw": raw,
                   "discovery_stats": s.discovery, "result_basis": RESULT_BASIS}
            results.append(_clean(res))
        results.sort(key=lambda r: (STATUS_TIER[r["status"]], r["ranking"].get("statistical_evidence", {})
                                    .get("holdout_p") if r["ranking"] and r["ranking"]["statistical_evidence"]
                                    ["holdout_p"] is not None else 2.0, r["hypothesis_id"]))
        for rank, r in enumerate(results, start=1):
            r["rank"] = rank
        log("descriptive analyses")
        descriptive = _clean(describe_all(frame, periods, ctx) if program is None
                             else program.descriptive(frame, periods, ctx))
        rhash = _hash([{k: v for k, v in r.items() if k not in ("rank",)} for r in
                       sorted(results, key=lambda r: r["hypothesis_id"])] + [descriptive])
        counts = dict(Counter(r["status"] for r in results))

        if duplicate_of is not None:
            prior = next(p for p in self.store.runs() if p["run_id"] == duplicate_of)
            if prior["results_hash"] != rhash:
                raise RuntimeError(f"non-reproducible results: run {duplicate_of} hash {prior['results_hash']} != {rhash}")
        stale_events: list[tuple[str, str, str]] = []
        if will_publish:
            for prior in self.store.runs():
                if prior["run_id"] == run_id or not prior["results_hash"] or prior["dataset_id"] != dataset["dataset_id"]:
                    continue
                for r in self.store.results(prior["run_id"]):
                    cur = self.store.current_status(prior["run_id"], r["hypothesis_id"])
                    if cur != STATUS_STALE:
                        stale_events.append((prior["run_id"], r["hypothesis_id"], cur))
            summary = {"status_counts": counts, "m": m, "adjusted_alpha": adj, "periods": period_desc,
                       "config_fingerprint": cfg_fp, "registry_fingerprint": reg_fp, "results_hash": rhash,
                       "frame": frame.describe(), "dataset": dataset,
                       "limitations": list(DISCOVERY_LIMITATIONS) + list(getattr(program, "limitations", ())),
                       "screened_candidates": len(screening),
                       "autonomous_hypotheses": sum(1 for s in specs if s.origin != "PRE_SPECIFIED")}
            if program is not None:
                summary["program"] = program.describe()
            self.store.publish_results(run_id, results=results, results_hash=rhash, summary=_clean(summary),
                                       artifacts={"descriptive": descriptive, **_clean(extra_artifacts or {})},
                                       stale=stale_events)
            log(f"published run {run_id}: {counts}")
        return DiscoveryReport(run_id=duplicate_of or run_id, published=will_publish, duplicate_of=duplicate_of,
                               config_fingerprint=cfg_fp, registry_fingerprint=reg_fp, results_hash=rhash, m=m,
                               adjusted_alpha=adj, periods=period_desc, status_counts=counts, results=results,
                               screening=_clean(screening), descriptive=descriptive, frame=frame.describe(),
                               stale_marked=len(stale_events))

    @staticmethod
    def _combination_comparisons(specs, raws, frame, ctx, cost_model, periods) -> dict[str, Any]:
        """Holdout effect of each multi-condition hypothesis next to its components (descriptive comparison)."""
        by_id = {s.hypothesis_id: s for s in specs}
        out: dict[str, Any] = {}

        def hold(sid):
            b = raws[sid]["blocks"]["HOLDOUT"]
            return b.get("mean") if by_id[sid].kind == KIND_EVENT else b.get("oriented_effect")

        for s in specs:
            if s.kind != KIND_EVENT:
                continue
            comps = []
            for cid in s.components:
                if cid in by_id and by_id[cid].kind == KIND_EVENT:
                    comps.append({"component": cid, "holdout_effect": hold(cid), "holdout_n":
                                  raws[cid]["blocks"]["HOLDOUT"]["n"],
                                  "same_tested_direction": by_id[cid].expected_sign == s.expected_sign})
            if s.builder == "condition_in_context":
                from .library import BASE_CONDITIONS

                name, bparams = BASE_CONDITIONS[s.params["base"]]
                ev = build(name, frame, ctx, {**bparams, "horizon": s.params["horizon"]})
                t = measure_events(frame, ev, s.expected_sign, cost_model)
                keep = periods.code(t.session) == 2
                vals = t.gross[keep] if s.claim != CLAIM_ECONOMIC else t.net[keep]
                comps.append({"component": f"{s.params['base']} alone (same horizon and direction)",
                              "holdout_effect": float(vals.mean()) if keep.any() else None,
                              "holdout_n": int(keep.sum()), "same_tested_direction": True})
            if comps:
                ce = hold(s.hypothesis_id)
                valid = [c["holdout_effect"] for c in comps if c["same_tested_direction"] and c["holdout_effect"] is not None]
                out[s.hypothesis_id] = {"combination_holdout_effect": ce, "components": comps,
                                        "combination_outperforms_components": (
                                            None if ce is None or not valid else bool(ce > max(valid)))}
        return out


__all__ = ["DISCOVERY_ENGINE_VERSION", "DISCOVERY_LIMITATIONS", "DiscoveryEngine", "DiscoveryReport",
           "DiscoveryRunConfig", "RESULT_BASIS"]
