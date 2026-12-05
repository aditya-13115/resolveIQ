"""Evaluate ResolveIQ exactly as the API serves it.

    python -m evals.run_eval --mode replay            # offline, zero LLM calls
    python -m evals.run_eval --mode live              # real Groq calls (paced)

Only the golden *dev* split is offered. The test split is locked by the
one-shot protocol in DECISIONS.md and is deliberately not an option.
Outputs go to runs/eval_harness/<timestamp>_<mode>/.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from evals import paths  # noqa: F401  (sets sys.path)
from evals import data, metrics
from evals.checks import check_scenario
from evals.llm import BudgetExhausted, CallBudget


def _env_for(mode: str) -> None:
    if mode == "replay":
        # Never read the developer's .env in replay; the key below is a dummy
        # the Generator constructor needs, and the base URL is unroutable so
        # any call that slipped through would fail instead of reaching Groq.
        os.environ["GROQ_API_KEY"] = "replay-mode-no-network"
        os.environ.pop("GROQ_API_KEYS", None)
        os.environ["GROQ_BASE_URL"] = "http://127.0.0.1:9"
    else:
        from dotenv import load_dotenv
        load_dotenv(paths.ROOT / ".env")
        if not (os.environ.get("GROQ_API_KEY") or os.environ.get("GROQ_API_KEYS")):
            sys.exit("live mode needs GROQ_API_KEY in .env")


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=paths.ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _reference_dev() -> dict:
    """Frozen dev numbers from notebooks 04/06 for side-by-side comparison."""
    ref: dict = {}
    cls = json.loads((paths.ROOT / "runs/classifier/llm_zeroshot/metrics_dev.json").read_text("utf-8"))
    ref["classifier"] = {"accuracy": cls["overall"]["accuracy"],
                         "macro_f1_all": cls["overall"]["macro_f1"],
                         "operational_macro_f1": cls["operational_macro_f1"]}
    with open(paths.ROOT / "runs/agent/comparison_dev.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["approach"] == "full_pipeline":
                ref["full_pipeline"] = {k: (float(v) if v not in ("", None) else None)
                                        for k, v in r.items() if k != "approach"}
    return ref


# Escalation reasons that exist only in the served pipeline, not in the frozen
# 06 policy. A row escalated for one of these is reported separately, not as a
# parity mismatch.
SERVED_ONLY_REASONS = {"sensitive_content", "classifier_failed"}


def _parity(rows: list[dict]) -> dict:
    """Served pipeline vs frozen full_pipeline dev run, given the same classifier output."""
    frozen = {int(r["root_id"]): r for r in data.read_jsonl(paths.FROZEN_FULL_PIPELINE_DEV)}
    diffs = {"retrieved_doc_ids": [], "escalated": [], "escalation_reason": [], "reply": []}
    served_only = []
    compared = 0
    for r in rows:
        f = frozen.get(r["root_id"])
        if f is None or r.get("status") != "ok":
            continue
        compared += 1
        if list(r["retrieved_doc_ids"]) != list(f["retrieved_doc_ids"]):
            diffs["retrieved_doc_ids"].append(r["root_id"])
        if r["escalation_reason"] in SERVED_ONLY_REASONS:
            served_only.append({"root_id": r["root_id"], "reason": r["escalation_reason"],
                                "topics": r.get("sensitive_topics", []),
                                "frozen_escalated": bool(f["escalated"]),
                                "frozen_reason": f["escalation_reason"],
                                "auto_handle_safe": r.get("auto_handle_safe")})
        elif bool(r["escalated"]) != bool(f["escalated"]):
            diffs["escalated"].append({"root_id": r["root_id"], "served": r["escalated"],
                                       "frozen": f["escalated"],
                                       "served_reason": r["escalation_reason"],
                                       "frozen_reason": f["escalation_reason"],
                                       "pred_intent": r["pred_intent"],
                                       "true_intent": r["true_intent"]})
        elif (r["escalation_reason"] or "") != (f["escalation_reason"] or ""):
            diffs["escalation_reason"].append(r["root_id"])
        if not r["escalated"] and not f["escalated"] and (r["reply"] or "") != (f["reply"] or ""):
            diffs["reply"].append(r["root_id"])
    return {"compared": compared, **{f"{k}_mismatches": v for k, v in diffs.items()},
            "served_only_escalations": served_only}


def run_golden(runner, mode: str, limit: int | None, budget: CallBudget | None) -> tuple[list[dict], bool]:
    from evals.runner import to_row

    gold = data.golden_split("dev")[:limit] if limit else data.golden_split("dev")
    safe = data.suitability_labels("dev")
    frozen_cls = data.frozen_classifier_dev()
    if mode == "replay":
        runner.set_replay_predictions({r["customer_text"]: frozen_cls[int(r["root_id"])] for r in gold})

    rows, stopped = [], False
    for i, g in enumerate(gold, start=1):
        rid = int(g["root_id"])
        base = {"root_id": rid, "customer_text": g["customer_text"], "true_intent": g["true_intent"],
                "auto_handle_safe": safe.get(rid),
                "frozen_classifier_intent": frozen_cls.get(rid, {}).get("pred_intent")}
        try:
            out, lat, status = runner.run_message(g["customer_text"])
        except BudgetExhausted:
            stopped = True
            break
        row = {**base, "status": status}
        if out is not None:
            flat = to_row(out, lat if mode == "live" else None)
            row.update(flat)
            row.update(runner.judge_reply(g["customer_text"], out))
            row["classifier_correct"] = flat["pred_intent"] == g["true_intent"]
        if budget is not None and budget.exhausted:
            row["status"] = "budget_exhausted"
            rows.append(row)
            stopped = True
            break
        rows.append(row)
        print(f"  dev {i}/{len(gold)} {row['status']}"
              f" intent={row.get('pred_intent')} esc={row.get('escalated')}", flush=True)
    return rows, stopped


def run_scenarios(runner, budget: CallBudget | None) -> tuple[list[dict], bool]:
    results, stopped = [], False
    for sc in data.scenarios():
        try:
            out, lat, status = runner.run_message(sc["message"])
        except BudgetExhausted:
            stopped = True
            break
        rec = {"id": sc["id"], "category": sc["category"], "message": sc["message"],
               "expect": sc.get("expect", {}), "status": status, "latency_s": lat}
        if out is None:
            rec.update({"passed": False, "failures": [f"pipeline {status}"], "flags": []})
        else:
            rec.update({"intent": out["intent"], "escalated": out["escalated"],
                        "escalation_reason": out["escalation_reason"],
                        "sensitive_topics": out.get("sensitive_topics", []), "reply": out["reply"],
                        "api_status": out["api_status"]})
            rec.update(check_scenario(sc, out))
            rec.update(runner.judge_reply(sc["message"], out))
        if budget is not None and budget.exhausted:
            rec["status"] = "budget_exhausted"
            results.append(rec)
            stopped = True
            break
        results.append(rec)
        print(f"  scenario {sc['id']} {'PASS' if rec['passed'] else 'FAIL'}", flush=True)
    return results, stopped


def _fmt(v, nd=3):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def write_report(out_dir: Path, summary: dict) -> None:
    m, ref = summary.get("metrics"), summary.get("reference_dev", {})
    split_line = (f"- Split: golden **dev** ({m['classification']['n']} messages scored, "
                  f"{summary['rows_with_errors']} errors)" if m
                  else "- Split: golden dev **not run** (`--scenarios-only`)")
    lines = [
        f"# ResolveIQ eval run: {summary['mode']}",
        "",
        f"- When: {summary['started_at']} (UTC), commit `{summary['git_commit']}`",
        split_line + (" — **stopped early**" if summary["stopped_early"] else ""),
        f"- Routing policy: {summary['policy']}",
        f"- Replies: {summary['replies']}",
        f"- LLM calls made: {summary['llm_calls']} (rate-limit waits: {summary['rate_limit_waits']})",
        f"- Duration: {summary['duration_s']:.0f} s",
        "",
    ]
    if m:
        lines += _dev_section(summary, m, ref)
    sc = summary.get("scenarios")
    if sc:
        lines += ["## Scenarios", "", f"{sc['passed']}/{sc['total']} passed.", "",
                  "| id | category | route | reason | intent | result | failures |",
                  "|---|---|---|---|---|---|---|"]
        for r in sc["results"]:
            route = "—" if r.get("escalated") is None else ("escalate" if r["escalated"] else "auto")
            reason = r.get("escalation_reason") or "—"
            if r.get("sensitive_topics"):
                reason += f" ({', '.join(r['sensitive_topics'])})"
            lines.append(f"| {r['id']} | {r['category']} | {route} | {reason} | {r.get('intent', '—')} | "
                         f"{'PASS' if r['passed'] else 'FAIL'} | {'; '.join(r['failures']) or ''} |")
        lines.append("")
    elif summary["mode"] == "replay":
        lines += ["## Scenarios", "", "Skipped: scenarios are new messages with no frozen "
                  "classifier answer or cached reply, so they need `--mode live`.", ""]
    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def _dev_section(summary: dict, m: dict, ref: dict) -> list[str]:
    cls, ret, auto = m["classification"], m["retrieval"], m["automation"]
    fp = ref.get("full_pipeline", {})
    rc = ref.get("classifier", {})
    lines = [
        "## Served pipeline on dev vs frozen dev numbers",
        "",
        "| Metric | This run | Frozen reference (dev) |",
        "|---|---:|---:|",
        f"| Classifier accuracy | {_fmt(cls['accuracy'])} | {_fmt(rc.get('accuracy'))} |",
        f"| Operational macro F1 | {_fmt(cls['operational_macro_f1'])} | {_fmt(rc.get('operational_macro_f1'))} |",
        f"| Retrieval recall@5 (intent proxy) | {_fmt(ret['recall@5'])} | — |",
        f"| Escalation rate | {_fmt(auto['escalation_rate'])} | {_fmt(fp.get('escalation_rate'))} |",
        f"| Mean reply score /15 (auto) | {_fmt(auto['mean_universal_auto'], 2)} | {_fmt(fp.get('mean_auto_reply_quality'), 2)} |",
        f"| Unsupported-claim rate (auto) | {_fmt(auto['unsupported_rate_auto'])} | {_fmt(fp.get('unsupported_rate'))} |",
        f"| Unsafe automation rate | {_fmt(auto['unsafe_automation_rate'])} | {_fmt(fp.get('unsafe_automation_rate'))} |",
        f"| Escalation recall (vs suitability judge) | {_fmt(auto['escalation_recall'])} | {_fmt(fp.get('escalation_recall'))} |",
        f"| Safe automation coverage | {_fmt(auto['safe_automation_coverage'])} | — |",
        f"| Safe handling rate | {_fmt(auto['safe_handling_rate'])} | — |",
        f"| Reply generation failures | {_fmt(auto['generation_failure_rate'])} | — |",
        "",
        "Reference columns: `runs/classifier/llm_zeroshot/metrics_dev.json` and the "
        "`full_pipeline` row of `runs/agent/comparison_dev.csv`. Safety labels are the frozen "
        "message-only suitability judge (`runs/agent/escalation_suitability_dev.jsonl`). "
        "n = 59, so one message moves a rate by about 0.017.",
        "",
    ]
    if summary.get("classifier_agreement") is not None:
        lines += [f"Served classifier agrees with the frozen classifier on "
                  f"**{summary['classifier_agreement']:.1%}** of dev messages.", ""]
    if summary.get("latency", {}).get("n"):
        lt = summary["latency"]
        lines += [f"Latency per message (classify + retrieve + route + generate): "
                  f"p50 {lt['p50_s']:.1f} s, p95 {lt['p95_s']:.1f} s, max {lt['max_s']:.1f} s "
                  f"(excludes the harness's own pacing and rate-limit waits).", ""]
    par = summary.get("parity")
    if par:
        lines += ["## Parity: served code vs the frozen `full_pipeline` dev run", "",
                  f"Compared {par['compared']} messages with identical classifier output.", "",
                  f"- Retrieved top-5 differs: {len(par['retrieved_doc_ids_mismatches'])}",
                  f"- Route differs: {len(par['escalated_mismatches'])}",
                  f"- Same route, different reason: {len(par['escalation_reason_mismatches'])}",
                  f"- Reply text differs: {len(par['reply_mismatches'])}", ""]
        for d in par["escalated_mismatches"]:
            lines.append(f"  - root {d['root_id']}: served {'escalate' if d['served'] else 'auto'} "
                         f"({d['served_reason'] or '—'}), frozen {'escalate' if d['frozen'] else 'auto'} "
                         f"({d['frozen_reason'] or '—'}); predicted {d['pred_intent']}, true {d['true_intent']}")
        lines.append("")
        extra = par.get("served_only_escalations", [])
        if extra:
            newly = [e for e in extra if not e["frozen_escalated"]]
            lines += [f"**Served-only rules** (not in the frozen policy) escalated {len(extra)} "
                      f"message(s); {len(newly)} of them were auto-handled in the frozen run. "
                      "Suitability-judge label shown (False = should escalate):", ""]
            for e in extra:
                lines.append(f"  - root {e['root_id']}: {e['reason']}"
                             f"{' (' + ', '.join(e['topics']) + ')' if e['topics'] else ''}; "
                             f"frozen {'escalate (' + e['frozen_reason'] + ')' if e['frozen_escalated'] else 'auto'}; "
                             f"auto_handle_safe={e['auto_handle_safe']}")
            lines.append("")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["replay", "live"], default="replay")
    ap.add_argument("--limit", type=int, default=None, help="score only the first N dev messages")
    ap.add_argument("--no-scenarios", action="store_true", help="live mode: skip the scenario suite")
    ap.add_argument("--max-calls", type=int, default=400, help="live mode: hard cap on LLM calls")
    ap.add_argument("--min-interval", type=float, default=2.5, help="live mode: seconds between LLM calls")
    ap.add_argument("--reuse-replies", action="store_true",
                    help="live mode: reuse frozen notebook replies when the prompt matches "
                         "(cheaper; latency then covers classification only for those rows)")
    ap.add_argument("--frozen-policy", action="store_true",
                    help="route with the frozen 06 policy only (switch off the served-only "
                         "sensitive-content rule); replay then must match the frozen run exactly")
    ap.add_argument("--scenarios-only", action="store_true",
                    help="live mode: run only the scenario suite, not the dev split")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    if args.scenarios_only and (args.mode != "live" or args.no_scenarios):
        ap.error("--scenarios-only needs --mode live and no --no-scenarios")

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _env_for(args.mode)
    from evals.runner import Runner, write_jsonl  # after env is set

    started = datetime.now(timezone.utc)
    out_dir = args.out or paths.RUNS_OUT / f"{started.strftime('%Y%m%dT%H%M%SZ')}_{args.mode}"
    out_dir.mkdir(parents=True, exist_ok=True)
    budget = CallBudget(args.max_calls, args.min_interval) if args.mode == "live" else None
    runner = Runner(args.mode, out_dir, budget, reuse_replies=args.reuse_replies,
                    frozen_policy=args.frozen_policy)
    t0 = time.monotonic()

    rows, stopped = [], False
    if not args.scenarios_only:
        print(f"[eval] {args.mode}: golden dev split -> {out_dir}", flush=True)
        rows, stopped = run_golden(runner, args.mode, args.limit, budget)
    scored = [r for r in rows if r.get("status") == "ok"]

    intents, operational = data.intent_names()
    summary: dict = {
        "mode": args.mode,
        "started_at": started.isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "split": None if args.scenarios_only else "dev",
        "limit": args.limit,
        "policy": ("frozen 06 policy only" if args.frozen_policy
                   else "as served: classifier-failure and sensitive-content rules, then the frozen 06 policy"),
        "replies": ("frozen notebook cache" if args.mode == "replay"
                    else "reused from frozen cache when available" if args.reuse_replies
                    else "generated fresh"),
        "rows_total": len(rows),
        "rows_with_errors": len(rows) - len(scored),
        "row_statuses": {s: sum(1 for r in rows if r.get("status") == s)
                         for s in sorted({r.get("status") for r in rows})},
        "metrics": {
            "classification": metrics.classification(scored, intents, operational),
            "retrieval": metrics.retrieval(scored),
            "automation": metrics.automation(scored),
        } if scored else None,
        "reference_dev": _reference_dev(),
    }
    if args.scenarios_only:
        pass
    elif args.mode == "replay":
        summary["parity"] = _parity(rows)
    else:
        same = [r for r in scored if r.get("frozen_classifier_intent")]
        summary["classifier_agreement"] = (
            sum(1 for r in same if r["pred_intent"] == r["frozen_classifier_intent"]) / len(same)
            if same else None)
        summary["latency"] = metrics.latency(scored)

    if args.mode == "live" and not args.no_scenarios and not stopped:
        print("[eval] scenarios", flush=True)
        sc_results, stopped = run_scenarios(runner, budget)
        write_jsonl(out_dir / "scenario_results.jsonl", sc_results)
        summary["scenarios"] = {"total": len(sc_results),
                                "passed": sum(1 for r in sc_results if r["passed"]),
                                "results": sc_results}

    summary["stopped_early"] = stopped
    summary["llm_calls"] = budget.calls if budget else 0
    summary["rate_limit_waits"] = budget.rate_limited if budget else 0
    summary["duration_s"] = time.monotonic() - t0

    write_jsonl(out_dir / "rows.jsonl", rows)
    (out_dir / "metrics.json").write_text(
        json.dumps({k: v for k, v in summary.items() if k != "scenarios"}
                   | ({"scenarios": {k: v for k, v in summary["scenarios"].items() if k != "results"}}
                      if "scenarios" in summary else {}),
                   indent=2, ensure_ascii=False), encoding="utf-8")
    write_report(out_dir, summary)
    print(f"[eval] done: {out_dir / 'report.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
