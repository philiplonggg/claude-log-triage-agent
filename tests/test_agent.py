"""Runs the agent through the real SDK with a fake HTTP transport. No key, no network."""

import json
from pathlib import Path

import httpx2
from anthropic import Anthropic

from src.agent import check_citations, triage
from src.schemas import IncidentReport
from src.tools import CaseTools

CASE = Path(__file__).parents[1] / "fixtures" / "case_01_mysql_oom"


OOM_LINE = (CASE / "syslog.log").read_text().splitlines()[4]


def report(line_number=5, excerpt=OOM_LINE):
    return {
        "root_cause_category": "mysql_oom",
        "severity": "high",
        "summary": "The kernel killed mysqld.",
        "evidence_citations": [
            {"file": "syslog.log", "line_number": line_number, "excerpt": excerpt}
        ],
        "recommended_fix": "Add swap and restart MySQL.",
        "needs_more_evidence": False,
    }


def fake_client(requests):
    replies = [
        ([{"type": "tool_use", "id": "toolu_1", "name": "grep_logs",
           "input": {"query": "out of memory"}}], "tool_use"),
        ([{"type": "text", "text": "Found it."}], "end_turn"),
        ([{"type": "text", "text": json.dumps(report())}], "end_turn"),
    ]

    def handler(request):
        requests.append(json.loads(request.content))
        content, stop_reason = replies[len(requests) - 1]
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "test",
            "content": content, "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    transport = httpx2.MockTransport(handler)
    return Anthropic(api_key="test", http_client=httpx2.Client(transport=transport))


def test_end_to_end_with_fake_api():
    requests = []
    result, problems = triage(CASE, client=fake_client(requests))

    assert result.root_cause_category == "mysql_oom"
    assert problems == []
    tool_result = requests[1]["messages"][-1]["content"][0]
    assert "syslog.log:5:" in tool_result["content"]
    assert requests[2]["tool_choice"] == {"type": "none"}
    assert requests[2]["output_config"]["format"]["type"] == "json_schema"


def test_citation_checker_rejects_bad_citations():
    tools = CaseTools(CASE)
    for bad in (
        report(line_number=99),
        report(line_number=1),
        report(excerpt="made up"),
        report(excerpt="Out of memory"),  # real, but only a fragment
    ):
        assert check_citations(IncidentReport.model_validate(bad), tools)
