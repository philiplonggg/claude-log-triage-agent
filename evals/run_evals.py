"""Run every case against a model and grade it deterministically.

    python -m evals.run_evals --model claude-haiku-5-5
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from anthropic import Anthropic, APIError
from dotenv import load_dotenv

from src.agent import DEFAULT_MODEL, citation_problem, triage
from src.tools import CaseTools

ROOT = Path(__file__).resolve().parents[1]
GROUND_TRUTH = ROOT / "evals" / "ground_truth.json"
RESULTS = ROOT / "evals" / "results"

# USD per million tokens (input, output). Haiku's rate is for prompts up to 100K tokens.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00)}


class Metered:
    """Wraps a client so every call's token usage is counted without changing the agent."""

    def __init__(self, client):
        self._client = client
        self.messages = self
        self.input_tokens = self.output_tokens = self.tool_turns = 0

    def create(self, **kwargs):
        return self._count(self._client.messages.create(**kwargs))

    def parse(self, **kwargs):
        return self._count(self._client.messages.parse(**kwargs))

    def _count(self, response):
        usage = response.usage
        self.input_tokens += (
            usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0)
        )
        self.output_tokens += usage.output_tokens
        self.tool_turns += response.stop_reason == "tool_use"
        return response


def cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    if model not in PRICES:
        return None
    price_in, price_out = PRICES[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def grade(report, expected: dict, tools: CaseTools) -> dict:
    citations = report.evidence_citations
    valid = sum(citation_problem(c, tools) is None for c in citations)
    return {
        "root_cause_correct": report.root_cause_category == expected["root_cause_category"],
        "abstention_correct": report.needs_more_evidence == expected["needs_more_evidence"],
        "citations_valid": valid,
        "citations_total": len(citations),
    }


def run_case(client, model: str, name: str, expected: dict) -> dict:
    case_dir = ROOT / "fixtures" / name
    meter = Metered(client)
    result = {"case": name}
    started = time.perf_counter()
    try:
        report, _ = triage(case_dir, client=meter, model=model, ticket=expected["ticket"])
        result |= grade(report, expected, CaseTools(case_dir))
        result["report"] = report.model_dump()
    except (RuntimeError, ValueError, APIError) as error:
        # A run that produces no valid report fails that case; the suite carries on.
        result |= {"root_cause_correct": False, "abstention_correct": False,
                   "citations_valid": 0, "citations_total": 0,
                   "error": f"{type(error).__name__}: {error}"}
    result |= {
        "seconds": round(time.perf_counter() - started, 1),
        "tool_turns": meter.tool_turns,
        "input_tokens": meter.input_tokens,
        "output_tokens": meter.output_tokens,
    }
    return result


def summarize(model: str, results: list[dict]) -> dict:
    n = len(results)
    total = sum(r["citations_total"] for r in results)
    tokens_in = sum(r["input_tokens"] for r in results)
    tokens_out = sum(r["output_tokens"] for r in results)
    return {
        "model": model,
        "runs": n,
        "root_cause_accuracy": sum(r["root_cause_correct"] for r in results) / n,
        "abstention_accuracy": sum(r["abstention_correct"] for r in results) / n,
        "citation_validity": sum(r["citations_valid"] for r in results) / total if total else 0.0,
        "avg_tool_turns": sum(r["tool_turns"] for r in results) / n,
        "avg_seconds": sum(r["seconds"] for r in results) / n,
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "cost_usd": cost(model, tokens_in, tokens_out),
    }


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Run the triage eval suite.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--trials", type=int, default=1, help="runs per case")
    parser.add_argument("--case", help="run only this case; results go to a separate file")
    parser.add_argument("--workers", type=int, default=3, help="cases run at once")
    args = parser.parse_args()

    expected = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))
    client = Anthropic()
    if args.case:
        expected = {args.case: expected[args.case]}
    jobs = [(trial, name) for trial in range(1, args.trials + 1) for name in expected]

    def run(job):
        trial, name = job
        result = run_case(client, args.model, name, expected[name]) | {"trial": trial}
        print(
            f"{args.model} trial {trial} {name}: cause={result['root_cause_correct']} "
            f"abstain={result['abstention_correct']} "
            f"citations={result['citations_valid']}/{result['citations_total']}",
            flush=True,
        )
        return result

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(run, jobs))

    summary = summarize(args.model, results)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{args.model}{'-' + '_'.join(args.case.split('_')[:2]) if args.case else ''}.json").write_text(
        json.dumps({"summary": summary, "results": results}, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
