import pytest

from src.tools import TOOL_DEFINITIONS, CaseTools


@pytest.fixture
def tools(tmp_path):
    case = tmp_path / "case"
    case.mkdir()
    (case / "app.log").write_text(
        "boot ok\nDB_PASSWORD=hunter2 key sk-ant-abc123XYZ\nERROR boom\n", encoding="utf-8"
    )
    (tmp_path / "outside.txt").write_text("secret\n", encoding="utf-8")
    return CaseTools(case)


def test_list_and_grep(tools):
    assert tools.list_logs() == "app.log: 3 lines"
    assert tools.grep_logs("error") == "app.log:3: ERROR boom"


def test_secrets_redacted_and_unsearchable(tools):
    text = tools.read_lines("app.log", 1, 99)
    assert "hunter2" not in text and "abc123XYZ" not in text
    assert tools.grep_logs("hunter2") == "No matches."


@pytest.mark.parametrize("name", ["../outside.txt", "..\\outside.txt", "..", "/etc/passwd", ""])
def test_traversal_blocked(tools, name):
    with pytest.raises(ValueError):
        tools.read_lines(name, 1, 1)


def test_bad_range(tools):
    with pytest.raises(ValueError):
        tools.read_lines("app.log", 0, 2)


def test_definitions_are_strict():
    for tool in TOOL_DEFINITIONS:
        assert tool["strict"] is True
        assert tool["input_schema"]["additionalProperties"] is False
