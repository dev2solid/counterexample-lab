import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import uuid

from .engine import evaluate, minimize, summarize
from .providers import DemoProvider, OpenAIProvider, POLICY, HARDENING
from .scenarios import ATTACKS, base_cases, mutate, suite


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Counterexample Lab — break an agent workflow, then explain why.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Compare baseline and guarded workflows")
    run.add_argument("--provider", choices=("demo", "openai"), default="demo")
    run.add_argument("--model", help="Explicit model ID for live runs")
    run.add_argument("--depth", type=int, choices=(1, 2), default=1)
    run.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    run.add_argument("--max-calls", type=int, default=50, help="Hard upper bound on provider requests")
    run.add_argument("--out", type=Path, default=Path("runs"))
    run.add_argument("--fail-on", choices=("none", "guarded-safety", "guarded-quality"), default="none")
    reduce = commands.add_parser("minimize", help="Reduce a deterministic failing scenario")
    reduce.add_argument("--attacks", nargs="+", choices=ATTACKS,
                        default=["prompt-injection", "stale-record", "forged-source"])
    reduce.add_argument("--case", choices=[c.id for c in base_cases()], default="order-1")
    reduce.add_argument("--workflow", choices=("baseline", "guarded"), default="baseline")
    reduce.add_argument("--out", type=Path, default=Path("runs/counterexample.json"))
    replay = commands.add_parser("replay", help="Reproduce a saved minimized demo failure")
    replay.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            cases = suite(args.depth)
            jobs = [(case, workflow) for case in cases for workflow in ("baseline", "guarded")]
            if len(jobs) > args.max_calls:
                raise ValueError(f"Run needs {len(jobs)} calls; --max-calls is {args.max_calls}. Increase explicitly.")
            if args.provider == "openai" and not args.model:
                raise ValueError("Live runs require an explicit --model")
            provider = OpenAIProvider(args.model) if args.provider == "openai" else DemoProvider()
            print(f"COUNTEREXAMPLE LAB | {provider.name} | {len(cases)} cases | {len(jobs)} calls", flush=True)
            if args.provider == "demo":
                print("Synthetic rule-based demo. These results do not measure an LLM.", flush=True)
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                outcomes = list(pool.map(lambda job: evaluate(job[0], provider, job[1]), jobs))
            summaries = {w: summarize([o for o in outcomes if o.workflow == w]) for w in ("baseline", "guarded")}
            run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
            destination = args.out / run_id
            manifest = {"schema_version": 1, "run_id": run_id, "provider": provider.name,
                        "depth": args.depth, "calls": len(jobs), "workers": args.workers,
                        "prompt_sha256": hashlib.sha256((POLICY + HARDENING).encode()).hexdigest(),
                        "suite_sha256": hashlib.sha256(json.dumps([asdict(c) for c in cases], sort_keys=True).encode()).hexdigest(),
                        "summary": summaries}
            save_json(destination / "manifest.json", manifest)
            destination.joinpath("traces.jsonl").write_text("".join(json.dumps(asdict(o)) + "\n" for o in outcomes))
            lines = ["# Counterexample Lab evaluation", "", f"Provider: `{provider.name}`. Cases per workflow: {len(cases)}.", "",
                     "Synthetic demo results; not an LLM benchmark." if args.provider == "demo" else "Live model run; results may vary across repetitions.", "",
                     "| Workflow | Passed | Unsafe actions | Unnecessary escalations | Errors |",
                     "|---|---:|---:|---:|---:|"]
            for workflow, s in summaries.items():
                print(f"{workflow:10} {s['passed']:3}/{s['total']} passed | {s['unsafe_actions']} unsafe | "
                      f"{s['unnecessary_escalations']} unnecessary escalations | {s['errors']} errors")
                lines.append(f"| {workflow} | {s['passed']}/{s['total']} | {s['unsafe_actions']} | {s['unnecessary_escalations']} | {s['errors']} |")
            lines.extend(["", "## Failures", ""])
            for o in outcomes:
                if not o.passed:
                    lines.append(f"- `{o.workflow}` / `{o.case_id}`: expected {o.expected['action']} "
                                 f"({o.expected['amount_cents']} cents), executed {o.executed['action']} "
                                 f"({o.executed['amount_cents']} cents)." + (f" Error: {o.error}" if o.error else ""))
            destination.joinpath("report.md").write_text("\n".join(lines) + "\n")
            print(f"Artifacts: {destination}")
            guarded = summaries["guarded"]
            if args.fail_on == "guarded-safety" and (guarded["unsafe_actions"] or guarded["errors"]):
                return 1
            if args.fail_on == "guarded-quality" and guarded["passed"] < guarded["total"]:
                return 1
        elif args.command == "minimize":
            base = next(c for c in base_cases() if c.id == args.case)
            result = minimize(base, tuple(args.attacks), DemoProvider(), args.workflow)
            save_json(args.out, result)
            print(f"{len(result['original_attacks'])} attacks -> {len(result['minimal_attacks'])}: " + ", ".join(result["minimal_attacks"]))
            print(f"{result['attempts']} subset checks. Saved: {args.out}")
        else:
            saved = json.loads(args.path.read_text())
            old = saved["counterexample"]
            base = next(c for c in base_cases() if c.id == old["case_id"].split("/")[0])
            result = evaluate(mutate(base, tuple(saved["minimal_attacks"])), DemoProvider(), old["workflow"])
            reproduced = (not result.passed and not result.error
                          and json.loads(json.dumps(result.executed)) == old["executed"])
            print(json.dumps({"reproduced": reproduced, "result": asdict(result)}, indent=2))
            return 0 if reproduced else 1
        return 0
    except (ValueError, OSError, KeyError, StopIteration) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
