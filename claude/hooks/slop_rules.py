"""원이 읽는 글에 남으면 안 되는 것(슬롭) 규칙. 노션 훅, 결정 원장(decide.py), mdr-show가 함께 쓴다.

막는 것:
  - 절대 경로와 홈 경로: /Users/, ~/, /var/folders/, /private/tmp/, /tmp/, /home/
  - 백틱 안의 파일·폴더 경로: `a/b`, `x.md`, `scripts/run.py` 같은 것
  - 꺽쇠 괄호 「」 (원이 슬롭이라고 함. 인용은 큰따옴표로)
  - 이스케이프된 달러 기호 \\$ (셸 heredoc에서 새어 나온 것)
막지 않는 것:
  - URL(://가 있는 것). notion-file-block://, file-upload:// 첨부 소스 포함
  - 백틱 안의 낱말(`text`, `pick`)처럼 경로가 아닌 코드 표기
"""
import re

ABS = re.compile(r"(?<![\w:/])(?:/Users/|~/|/var/folders/|/private/tmp/|/tmp/|/home/)[^\s`)\]\"'<>]*")
TICK = re.compile(r"`([^`\n]+)`")
EXT = re.compile(r"\.(md|py|mjs|js|ts|tsx|json|jsonl|html|csv|tsv|yaml|yml|sh|txt|sql|ipynb|zip|pdf)$", re.I)


def looks_like_path(s):
    s = s.strip()
    if "://" in s or " " in s:
        return False
    if s.startswith(("/", "~/", "./", "../")):
        return True
    if "/" in s and re.search(r"[A-Za-z0-9_-]/[A-Za-z0-9_.-]", s):
        return True
    return bool(EXT.search(s))


def find(texts):
    """(경로 목록, 꺽쇠 괄호 있음, 이스케이프된 달러 있음)"""
    paths = []
    brackets = dollar = False
    for s in texts:
        paths += ABS.findall(s)
        paths += [m for m in TICK.findall(s) if looks_like_path(m)]
        brackets = brackets or "「" in s or "」" in s
        dollar = dollar or "\\$" in s
    return list(dict.fromkeys(p.strip() for p in paths)), brackets, dollar


def reasons(texts):
    paths, brackets, dollar = find(texts)
    out = []
    if paths:
        out.append("로컬 파일 경로(" + ", ".join(paths[:6]) + (" 외" if len(paths) > 6 else "") + ") → 무엇인지 말로")
    if brackets:
        out.append("꺽쇠 괄호 「」 → 큰따옴표로")
    if dollar:
        out.append("이스케이프된 달러 기호 \\$")
    return out
