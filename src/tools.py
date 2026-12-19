"""Deterministic, read-only tools scoped to a single case folder."""

import re
from pathlib import Path

MAX_MATCHES = 50
MAX_LINES = 100

_SECRETS = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{6,}"), "[REDACTED_KEY]"),
    (re.compile(r"(?i)(password\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1[REDACTED]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _SECRETS:
        text = pattern.sub(replacement, text)
    return text


class CaseTools:
    def __init__(self, case_dir: str | Path):
        self.case_dir = Path(case_dir).resolve()
        if not self.case_dir.is_dir():
            raise ValueError(f"Not a case folder: {case_dir}")

    def _path(self, filename: str) -> Path:
        # Only a bare filename that resolves to a file directly inside the case folder.
        if Path(filename).name != filename or filename in ("", ".", ".."):
            raise ValueError(f"Invalid filename: {filename!r}. Use a name from list_logs.")
        path = (self.case_dir / filename).resolve()
        if path.parent != self.case_dir or not path.is_file():
            raise ValueError(f"No such log file: {filename!r}. Use a name from list_logs.")
        return path

    def filenames(self) -> list[str]:
        return sorted(
            p.name
            for p in self.case_dir.iterdir()
            if not p.name.startswith(".") and p.is_file() and p.resolve().parent == self.case_dir
        )

    def lines(self, filename: str) -> list[str]:
        """Redacted lines of one file. Every read goes through here."""
        text = self._path(filename).read_text(encoding="utf-8", errors="replace")
        return [redact(line) for line in text.splitlines()]

    def list_logs(self) -> str:
        return "\n".join(f"{n}: {len(self.lines(n))} lines" for n in self.filenames()) or "No files."

    def grep_logs(self, query: str) -> str:
        if not query:
            raise ValueError("query must not be empty")
        needle = query.lower()
        matches = [
            f"{name}:{number}: {line}"
            for name in self.filenames()
            for number, line in enumerate(self.lines(name), 1)
            if needle in line.lower()
        ]
        if len(matches) > MAX_MATCHES:
            extra = len(matches) - MAX_MATCHES
            matches = matches[:MAX_MATCHES] + [f"... {extra} more matches; narrow the query."]
        return "\n".join(matches) or "No matches."

    def read_lines(self, filename: str, start_line: int, end_line: int) -> str:
        lines = self.lines(filename)
        if start_line < 1 or end_line < start_line:
            raise ValueError("Need 1 <= start_line <= end_line")
        end_line = min(end_line, start_line + MAX_LINES - 1, len(lines))
        numbered = [f"{n}: {lines[n - 1]}" for n in range(start_line, end_line + 1)]
        return "\n".join(numbered) or f"{filename} has only {len(lines)} lines."

    def run(self, name: str, args: dict) -> str:
        handlers = {
            "list_logs": self.list_logs,
            "grep_logs": self.grep_logs,
            "read_lines": self.read_lines,
        }
        if name not in handlers:
            raise ValueError(f"Unknown tool: {name}")
        return handlers[name](**args)


def _tool(name: str, description: str, properties: dict) -> dict:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


# No minimum/maximum/maxLength here: strict schemas reject them. Python enforces the bounds.
TOOL_DEFINITIONS = [
    _tool("list_logs", "List the available log files and their line counts.", {}),
    _tool(
        "grep_logs",
        "Case-insensitive substring search (not regex) across all log files. "
        f"Returns file:line_number: text, at most {MAX_MATCHES} matches.",
        {"query": {"type": "string", "description": "Non-empty text to search for."}},
    ),
    _tool(
        "read_lines",
        "Read numbered lines from one log file, to confirm exact citations.",
        {
            "filename": {"type": "string", "description": "A name returned by list_logs."},
            "start_line": {"type": "integer", "description": "First line, 1 or greater."},
            "end_line": {
                "type": "integer",
                "description": f"Last line, inclusive. At most {MAX_LINES} lines per call.",
            },
        },
    ),
]
