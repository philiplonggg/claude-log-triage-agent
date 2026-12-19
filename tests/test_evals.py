import json
from typing import get_args

from evals.run_evals import GROUND_TRUTH, ROOT, cost, grade, summarize
from src.schemas import IncidentReport, RootCause
from src.tools import CaseTools


def test_ground_truth_matches_fixtures():
    truth = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))
    assert set(truth) == {p.name for p in (ROOT / "fixtures").iterdir()}
    assert all(t["root_cause_category"] in get_args(RootCause) for t in truth.values())


def test_grade_counts_valid_citations():
    case = ROOT / "fixtures" / "case_04_bad_config"
    good = {"file": "shop.conf", "line_number": 9, "excerpt": "proxy_passs http://127.0.0.1:9002;"}
    report = IncidentReport(
        root_cause_category="config_error", severity="medium", summary="s",
        evidence_citations=[good, good | {"line_number": 1}],
        recommended_fix="f", needs_more_evidence=True,
    )
    expected = {"root_cause_category": "config_error", "needs_more_evidence": False}
    assert grade(report, expected, CaseTools(case)) == {
        "root_cause_correct": True, "abstention_correct": False,
        "citations_valid": 1, "citations_total": 2,
    }


def test_summary_and_cost():
    row = {"root_cause_correct": True, "abstention_correct": False, "citations_valid": 1,
           "citations_total": 2, "tool_turns": 3, "seconds": 4.0,
           "input_tokens": 1_000_000, "output_tokens": 100_000}
    summary = summarize("claude-sonnet-5-5", [row])
    assert summary["cost_usd"] == cost("claude-sonnet-5-5", 1_000_000, 100_000) == 3.0
    assert summary["citation_validity"] == 0.5
