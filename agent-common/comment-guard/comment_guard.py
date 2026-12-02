#!/usr/bin/env python3
"""Agent comment guard shared by the Claude Code hook and the pi extension.

Modes:
  check    stdin {"path", "edits": [{"old", "new"}]} or {"path", "content"} -> stdout findings JSON
  cc-pre   Claude Code PreToolUse adapter
  cc-post  Claude Code PostToolUse adapter
  report   summarize the local event log (--days N, default 7)

Every checked code-file write is appended to ~/.local/state/comment-guard/events.jsonl.
"""
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter

C_LIKE = {"ts", "tsx", "js", "jsx", "mjs", "cjs", "mts", "cts", "go", "rs", "java", "kt", "kts",
          "swift", "c", "h", "cc", "cpp", "hpp", "cs", "scala", "dart", "vue", "svelte"}
HASH = {"py", "rb"}
DASH = {"lua", "sql"}

DIRECTIVE = re.compile(
    r"^(eslint|oxlint|biome-ignore|deno-lint-ignore|prettier-ignore|@ts-|@jsx|@refresh|@flow|@format"
    r"|@generated|@license|@preserve|@vitest-environment|@jest-environment|istanbul|c8 |v8 |webpack"
    r"|<reference|#?region\b|#?endregion\b|noqa|type:\s*ignore|pylint:|pyright:|mypy:|fmt:|isort:|ruff:"
    r"|-\*-|go:|nolint|swiftlint|ktlint|SPDX-|copyright|@orca-managed|frozen_string_literal)",
    re.IGNORECASE,
)

CODE_PATTERNS = [
    re.compile(r"^(const|let|var|function|return|import|export|class|interface|type|enum|await|async"
               r"|throw|try|catch|finally|switch|case|yield|def|elif|lambda|from|raise|pass|fn|pub"
               r"|impl|struct|func|package|val|local)\b[^ㄱ-힣]*$"),
    re.compile(r"^(if|for|while|else)\b.*[({:]\s*$"),
    re.compile(r"[;{}]\s*$"),
    re.compile(r"^\}"),
    re.compile(r"^[\w$.\[\]'\"]+\s*([+\-*/%|&]|\?\?|\|\||&&)?=(?!=)\s*\S"),
    re.compile(r"^(await\s+)?[\w$.]+(\?\.)?\(.*\)\s*[;,]?$"),
    re.compile(r"=>"),
    re.compile(r"^(console|print|logger|log|self|this)\b[.(]"),
    re.compile(r"^<\/?[A-Za-z][\w.]*(\s[^>]*)?\/?>\s*$"),
]
PROSE = re.compile(r"[ㄱ-힣]|^[A-Z][a-z]+( [a-z]+){3,}")


def ext_of(path):
    return os.path.splitext(path or "")[1].lstrip(".").lower()


def markers(ext):
    if ext in C_LIKE:
        return "//", ("/*", "*/")
    if ext in HASH:
        return "#", None
    if ext in DASH:
        return "--", None
    return None, None


def extract_comments(text, ext):
    """Return [(line_no, body)] for comment lines in text, quote-aware."""
    line_mark, block = markers(ext)
    if not line_mark or not text:
        return []
    out = []
    in_block = False
    quote = None
    for no, line in enumerate(text.splitlines(), 1):
        if no == 1 and line.startswith("#!"):
            continue
        i = 0
        body = None
        if in_block:
            end = line.find(block[1])
            if end == -1:
                out.append((no, line.strip().lstrip("*").strip()))
                continue
            out.append((no, line[:end].strip().lstrip("*").strip()))
            in_block = False
            i = end + len(block[1])
        if quote != "`":
            quote = None
        while i < len(line):
            ch = line[i]
            if quote:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote:
                    quote = None
                i += 1
                continue
            if ch in "'\"`" and not (ch == "'" and ext in C_LIKE and i > 0 and line[i - 1].isalnum()):
                quote = ch
                i += 1
                continue
            if line.startswith(line_mark, i):
                if line_mark == "//" and i > 0 and line[i - 1] == ":":
                    i += 2
                    continue
                body = line[i + len(line_mark):].lstrip("/!").strip()
                break
            if block and line.startswith(block[0], i):
                end = line.find(block[1], i + 2)
                if end == -1:
                    body = line[i + 2:].lstrip("*!").strip()
                    in_block = True
                    break
                out.append((no, line[i + 2:end].strip("*! ").strip()))
                i = end + 2
                continue
            i += 1
        if body is not None:
            out.append((no, body))
    return out


def is_code(body):
    if PROSE.search(body):
        return False
    return any(p.search(body) for p in CODE_PATTERNS)


def added_comments(path, pairs):
    ext = ext_of(path)
    found = []
    for old, new, offset in pairs:
        before = Counter(b for _, b in extract_comments(old, ext))
        for no, body in extract_comments(new, ext):
            if before[body] > 0:
                before[body] -= 1
                continue
            found.append((no + offset, body))
    return found


def classify(path, pairs):
    errors, warnings = [], []
    last_warn_line = -10
    for no, body in added_comments(path, pairs):
        if not body or DIRECTIVE.search(body) or re.fullmatch(r"[*/=\-#_~ ]*", body):
            continue
        if is_code(body):
            errors.append({"line": no, "text": body})
        else:
            if no != last_warn_line + 1:
                warnings.append({"line": no, "text": body})
            last_warn_line = no
    return {"errors": errors, "warnings": warnings}


def read_file(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def pairs_from(payload):
    path = payload.get("path") or ""
    if "edits" in payload:
        existing = read_file(path)
        pairs = []
        for e in payload["edits"]:
            old = e.get("old") or ""
            idx = existing.find(old) if old else -1
            pairs.append((old, e.get("new") or "", existing.count("\n", 0, idx) if idx >= 0 else 0))
        return path, pairs
    return path, [(read_file(path), payload.get("content") or "", 0)]


def short(text, n=80):
    return text if len(text) <= n else text[: n - 1] + "…"


def error_message(path, errors):
    lines = [f"[comment-guard] 주석 처리된 코드는 금지입니다. 이 변경은 적용되지 않았습니다. "
             f"해당 줄을 지우고 다시 시도하세요. 이전 코드가 필요하면 git 이력에서 찾으면 됩니다."]
    lines += [f"- {path}:{e['line']}  {short(e['text'])}" for e in errors[:10]]
    return "\n".join(lines)


def warning_message(path, warnings):
    lines = [f"[comment-guard] {path}에 새 주석 {len(warnings)}곳을 넣었습니다. 변경은 적용됐습니다. "
             "주석마다 아래로 옮길 수 있는지 검토하고, 옮길 수 있으면 주석을 지우세요.",
             "1. 동작·입력·경계 조건 설명 → 테스트 케이스(이름이 그 문장, 단언이 그 기대값)",
             "2. 이 코드가 하는 일 → 함수·변수 이름으로 추출",
             "3. TODO·나중에 할 일 → 이슈나 작업 목록",
             "남겨도 되는 것은 코드로 표현할 수 없는 '왜'(외부 제약, 비직관적 결정의 이유)뿐입니다."]
    lines += [f"- {path}:{w['line']}  {short(w['text'])}" for w in warnings[:10]]
    return "\n".join(lines)


def stash_path(tool_use_id):
    d = os.path.join(tempfile.gettempdir(), "comment-guard")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, re.sub(r"[^\w-]", "_", tool_use_id or "none") + ".txt")


LOG = os.path.join(os.path.expanduser("~"), ".local/state/comment-guard/events.jsonl")


def log_event(agent, path, result, session=None):
    decision = "block" if result["errors"] else "warn" if result["warnings"] else "pass"
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "agent": agent, "session": session, "cwd": os.getcwd(),
                                "path": path, "decision": decision, "errors": result["errors"],
                                "warnings": result["warnings"]}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def report(days):
    since = time.time() - days * 86400
    try:
        with open(LOG, encoding="utf-8") as f:
            events = [e for e in map(json.loads, f) if e["ts"] >= since]
    except OSError:
        events = []
    if not events:
        print(f"최근 {days}일 기록이 없습니다. ({LOG})")
        return
    by_agent = Counter((e["agent"], e["decision"]) for e in events)
    print(f"# comment-guard 최근 {days}일, 검사 {len(events)}건\n")
    print("에이전트  pass  warn  block")
    for agent in sorted({a for a, _ in by_agent}):
        print(f"{agent:<8}  {by_agent[(agent, 'pass')]:>4}  {by_agent[(agent, 'warn')]:>4}  {by_agent[(agent, 'block')]:>5}")

    blocks = [e for e in events if e["decision"] == "block"]
    if blocks:
        print(f"\n## 차단 {len(blocks)}건, 오탐인지 확인할 대상")
        for e in blocks:
            later = any(x["path"] == e["path"] and x["decision"] != "block" and 0 < x["ts"] - e["ts"] < 600
                        for x in events)
            when = time.strftime("%m-%d %H:%M", time.localtime(e["ts"]))
            print(f"- {when} {e['agent']} {e['path']} ({'10분 안에 재시도 통과' if later else '재시도 통과 없음'})")
            for x in e["errors"][:3]:
                print(f"    :{x['line']}  {short(x['text'])}")

    warns = [(e, w) for e in events if e["decision"] == "warn" for w in e["warnings"]]
    if warns:
        kept = removed = gone = 0
        kept_rows = []
        for e, w in warns:
            current = read_file(e["path"])
            if not current:
                gone += 1
            elif w["text"] in current:
                kept += 1
                kept_rows.append((e, w))
            else:
                removed += 1
        print(f"\n## warn 주석 {len(warns)}개의 현재 상태")
        print(f"지움 {removed} · 남김 {kept} · 파일 없음 {gone}")
        for e, w in kept_rows[-15:]:
            print(f"- 남김 {e['path']}:{w['line']}  {short(w['text'])}")


def cc_payload(event):
    tool = event.get("tool_name")
    ti = event.get("tool_input") or {}
    path = ti.get("file_path") or ""
    if tool == "Write":
        return {"path": path, "content": ti.get("content")}
    if tool == "Edit":
        return {"path": path, "edits": [{"old": ti.get("old_string"), "new": ti.get("new_string")}]}
    if tool == "MultiEdit":
        return {"path": path, "edits": [{"old": e.get("old_string"), "new": e.get("new_string")}
                                        for e in ti.get("edits") or []]}
    return None


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    if mode == "report":
        days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 7
        report(days)
        return 0
    if os.environ.get("COMMENT_GUARD") == "off":
        if mode == "check":
            print(json.dumps({"errors": [], "warnings": []}))
        return 0
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0

    if mode == "check":
        path, pairs = pairs_from(event)
        result = classify(path, pairs)
        if markers(ext_of(path))[0]:
            log_event(event.get("agent") or "check", path, result, event.get("session"))
        if result["errors"]:
            result["error_message"] = error_message(path, result["errors"])
        if result["warnings"]:
            result["warning_message"] = warning_message(path, result["warnings"])
        print(json.dumps(result, ensure_ascii=False))
        return 0

    if mode == "cc-pre":
        payload = cc_payload(event)
        if not payload or not markers(ext_of(payload["path"]))[0]:
            return 0
        path, pairs = pairs_from(payload)
        result = classify(path, pairs)
        log_event("cc", path, result, event.get("session_id"))
        if result["errors"]:
            print(error_message(path, result["errors"]), file=sys.stderr)
            return 2
        if result["warnings"]:
            with open(stash_path(event.get("tool_use_id")), "w", encoding="utf-8") as f:
                f.write(warning_message(path, result["warnings"]))
        return 0

    if mode == "cc-post":
        p = stash_path(event.get("tool_use_id"))
        if not os.path.exists(p):
            return 0
        with open(p, encoding="utf-8") as f:
            msg = f.read()
        os.remove(p)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}},
                         ensure_ascii=False))
        return 0

    print(f"unknown mode: {mode}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
