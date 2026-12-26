"""Independent Builder -> Critic Verification Loop (Pillar 3 of Pi-Style Agent Harness)."""

from __future__ import annotations

import argparse
import ast
import json
import re
import shlex
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

IGNORE_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pi_harness", "dist", "build"}
SECRET_PATTERNS = [
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_pem", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]
CODE_SMELL_PATTERNS = [
    ("bare_except", re.compile(r"^\s*except\s*:\s*$")),
    ("dynamic_eval", re.compile(r"\b(?:eval|exec)\s*\(")),
]


@dataclass
class Finding:
    severity: str
    kind: str
    file: str
    line: int
    message: str


def scan_workspace(root: str | Path, max_lines: int = 1500, max_bytes: int = 1_048_576) -> list[Finding]:
    root_path = Path(root).resolve()
    findings: list[Finding] = []
    for path in sorted(root_path.rglob("*")):
        if path.is_symlink() or not path.is_file() or any(part in IGNORE_DIRS for part in path.relative_to(root_path).parts):
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pyc", ".db", ".sqlite"}:
            continue
        rel = str(path.relative_to(root_path))
        try:
            if path.stat().st_size > max_bytes:
                findings.append(Finding("warning", "large_file_bytes", rel, 1, f"Skipped file exceeding {max_bytes} bytes."))
                continue
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        lines = text.splitlines()
        if len(lines) > max_lines:
            findings.append(Finding("warning", "large_file", rel, len(lines), f"File has {len(lines)} lines."))
        for lineno, line in enumerate(lines, start=1):
            for secret_name, pat in SECRET_PATTERNS:
                if pat.search(line):
                    findings.append(Finding("critical", f"secret:{secret_name}", rel, lineno, f"Possible hardcoded {secret_name}."))
            if path.suffix == ".py":
                for smell_name, pat in CODE_SMELL_PATTERNS:
                    if pat.search(line):
                        findings.append(Finding("warning", f"smell:{smell_name}", rel, lineno, f"Detected {smell_name}."))
        if path.suffix == ".py":
            try:
                ast.parse(text, filename=rel)
            except SyntaxError as exc:
                findings.append(Finding("critical", "syntax_error", rel, exc.lineno or 1, f"Python syntax error: {exc.msg}"))
    return findings


def run_test_command(cmd: str, cwd: str | Path, timeout_s: int = 60) -> dict[str, Any]:
    try:
        argv_cmd = shlex.split(cmd)
        if not argv_cmd:
            return {"command": cmd, "exit_code": 2, "passed": False, "tail": "Empty test command"}
        proc = subprocess.run(argv_cmd, shell=False, cwd=str(cwd), capture_output=True, text=True, timeout=timeout_s)
        combined = (proc.stdout + "\n" + proc.stderr).strip()
        return {"command": cmd, "exit_code": proc.returncode, "passed": proc.returncode == 0, "tail": "\n".join(combined.splitlines()[-40:])}
    except subprocess.TimeoutExpired:
        return {"command": cmd, "exit_code": 124, "passed": False, "tail": f"Timed out after {timeout_s}s"}


def build_critic_packet(root: str | Path, test_cmd: str | None = None) -> dict[str, Any]:
    root_path = Path(root).resolve()
    findings = scan_workspace(root_path)
    test_result = run_test_command(test_cmd, root_path) if test_cmd else None
    critical_count = sum(1 for f in findings if f.severity == "critical")
    warning_count = sum(1 for f in findings if f.severity == "warning")
    gate_passed = critical_count == 0 and (test_result is None or test_result["passed"])
    return {
        "root": str(root_path),
        "summary": {"critical": critical_count, "warning": warning_count, "tests_passed": test_result["passed"] if test_result else None, "gate_passed": gate_passed},
        "findings": [asdict(f) for f in findings],
        "test_result": test_result,
        "critic_prompt": f"You are a cold, independent code reviewer. Inspect {root_path} for security, race conditions, bounds checks, and CLI ergonomics. End with `VERDICT: APPROVE` or `VERDICT: REQUEST_CHANGES`.",
    }


def parse_verdict(review_text: str) -> str:
    m = re.search(r"VERDICT\s*:\s*(APPROVE|REQUEST_CHANGES)\b", review_text, re.IGNORECASE)
    return m.group(1).upper() if m else "UNKNOWN"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pi-critic")
    parser.add_argument("--root", default=".")
    parser.add_argument("--test-cmd", default=None)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    packet = build_critic_packet(args.root, args.test_cmd)
    print(json.dumps(packet, indent=2))
    return 0 if packet["summary"]["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
