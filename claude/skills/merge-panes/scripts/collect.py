#!/usr/bin/env python3
"""Rex 창 하나의 칸들에서 돌고 있는 Claude 세션을 찾아, 칸마다 대화 요지 파일을 만든다.

  collect.py [--window WINDOW_ID | --session SESSION] [--out DIR] [--include-self]

기본 대상은 이 스크립트를 부른 칸(REX_BLOCK)이 있는 창이고, 부른 칸 자신은 뺀다.
출력: DIR/manifest.json, DIR/pane-<n>.md (Claude 칸만). manifest를 표준 출력에도 찍는다.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import time

HOME = os.path.expanduser("~")
TOOL_ARG_KEYS = ("file_path", "path", "command", "pattern", "url", "skill", "description")


def sh(*args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"실패: {' '.join(args)}\n{r.stderr.strip()}")
    return r.stdout


def rex_json(*args):
    return json.loads(sh("rex", *args))


def claude_map():
    """살아 있는 Claude 프로세스 pid -> 세션 정보 (~/.claude/sessions/*.json)"""
    res = {}
    for f in glob.glob(f"{HOME}/.claude/sessions/*.json"):
        try:
            d = json.load(open(f))
            os.kill(d["pid"], 0)
        except Exception:
            continue
        args = subprocess.run(["ps", "-o", "args=", "-p", str(d["pid"])], capture_output=True, text=True).stdout
        if "claude" in args:
            res[d["pid"]] = d
    return res


def block_call(sid, bid, method):
    try:
        return rex_json("block", "call", "-s", sid, "-b", bid, method)
    except SystemExit:
        return {}


def leaves(node):
    if "block_id" in node:
        return [node["block_id"]]
    s = node["split"]
    return leaves(s["before"]) + leaves(s["after"])


def find_window(args):
    me = rex_json("whoami", "--json")
    sid = args.session or me.get("session_id")
    if args.session and not args.session.startswith("session:"):
        for s in rex_json("api", "call", "session.list")["sessions"]:
            if s.get("label") == args.session:
                sid = s["session_id"]
                break
        else:
            raise SystemExit(f"세션 라벨을 찾지 못함: {args.session}")
    view = rex_json("api", "call", "session.view", "-s", sid)
    wid = args.window or (me.get("window_id") if not args.session else None)
    for w in view["windows"]:
        if wid is None or w["window_id"] == wid:
            tiled = [l for l in w["layers"] if l["kind"] == "tiled"]
            if tiled:
                return sid, view.get("label"), w, leaves(tiled[0]["layout"])
    raise SystemExit("대상 창을 찾지 못함")


def text_of(content):
    if isinstance(content, str):
        return content
    out = []
    for c in content or []:
        if c.get("type") == "text":
            out.append(c["text"])
    return "\n".join(out)


def tool_line(c):
    inp = c.get("input") or {}
    arg = next((str(inp[k]) for k in TOOL_ARG_KEYS if inp.get(k)), "")
    return f"[{c.get('name')}] {arg.splitlines()[0][:160] if arg else ''}".rstrip()


def digest(path):
    """사용자 말, Claude의 답, 도구 호출 한 줄을 시간순으로. 압축 요약이 있으면 그 뒤부터."""
    rows = []
    for line in open(path):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("isSidechain"):
            continue
        t, m = d.get("type"), d.get("message")
        if not isinstance(m, dict):
            continue
        if t == "user":
            if d.get("isCompactSummary"):
                rows = [("요약", text_of(m.get("content")))]
                continue
            if d.get("isMeta"):
                continue
            txt = text_of(m.get("content")).strip()
            if txt and not txt.startswith("<"):
                rows.append(("원", txt))
            elif "<bash-input>" in txt or "<command-name>" in txt:
                rows.append(("원", re.sub(r"<[^>]+>", " ", txt).strip()[:300]))
        elif t == "assistant":
            for c in m.get("content") or []:
                if c.get("type") == "text" and c["text"].strip():
                    rows.append(("Claude", c["text"].strip()))
                elif c.get("type") == "tool_use":
                    rows.append(("도구", tool_line(c)))
    out = []
    for who, txt in rows:
        out.append(f"- {txt}" if who == "도구" else f"\n### {who}\n{txt}\n")
    return "\n".join(out).strip() + "\n"


def transcript_path(session_id):
    hits = glob.glob(f"{HOME}/.claude/projects/*/{session_id}.jsonl")
    return max(hits, key=os.path.getmtime) if hits else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window")
    ap.add_argument("--session", help="세션 ID나 라벨. 그 세션의 첫 창(--window가 없으면)")
    ap.add_argument("--out")
    ap.add_argument("--include-self", action="store_true")
    args = ap.parse_args()

    sid, slabel, win, blocks = find_window(args)
    me = os.environ.get("REX_BLOCK")
    stamp = time.strftime("%Y%m%d-%H%M")
    out = args.out or f"{HOME}/.local/state/merge-panes/{re.sub(r'[^0-9A-Za-z가-힣_-]+', '-', slabel or 'window')}-{stamp}"
    os.makedirs(out, exist_ok=True)

    claudes = claude_map()
    panes = []
    for i, bid in enumerate(blocks, 1):
        if bid == me and not args.include_self:
            continue
        fg = block_call(sid, bid, "process").get("foreground") or {}
        pwd = re.sub(r"^file://[^/]*", "", block_call(sid, bid, "pwd").get("pwd") or "")
        pane = {"n": i, "block": bid, "cwd": pwd or fg.get("cwd"), "foreground": fg.get("name"), "claude": None}
        c = claudes.get(fg.get("pid"))
        if c:
            tp = transcript_path(c["sessionId"])
            pane["claude"] = {"session_id": c["sessionId"], "name": c.get("name"), "transcript": tp}
            pane["cwd"] = c.get("cwd") or pane["cwd"]
            if tp:
                body = digest(tp)
                f = f"{out}/pane-{i}.md"
                open(f, "w").write(f"# 칸 {i} · {c.get('name') or ''} · {c['sessionId']}\n\ncwd: {pane['cwd']}\n\n{body}")
                pane["digest"] = f
                pane["digest_chars"] = len(body)
        panes.append(pane)

    manifest = {"session": slabel, "session_id": sid, "window_id": win["window_id"], "out": out, "panes": panes}
    json.dump(manifest, open(f"{out}/manifest.json", "w"), ensure_ascii=False, indent=2)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
