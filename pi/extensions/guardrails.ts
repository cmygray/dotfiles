import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { type ExtensionAPI, isToolCallEventType } from "@earendil-works/pi-coding-agent";

const NOTION_WRITE_RE =
  /^mcp__.*[Nn]otion.*__notion-(create-pages|update-page|create-comment|update-comment|create-suggested-edit|create-database|create-meeting-note)$/;

const NOTION_GATE_PY = join(homedir(), "dotfiles/claude/hooks/notion-local-path-gate.py");

function checkBlockNodeModulesSymlink(command: string): string | null {
  if (/(?:^|[\s;&|])ln\s+-(?:s|sf|fs)\b[^\n]*node_modules/.test(command)) {
    return "node_modules 심링크 금지: worktree는 자체 node_modules를 가져야 합니다(메인으로 심링크 시 .vite 캐시 공유 → 다중 ct app 인스턴스 충돌·Box.js 깨짐). 대신 worktree에서 yarn install로 실제 설치하세요.";
  }
  return null;
}

function checkDdbReadonly(command: string): string | null {
  const normalized = command.replace(/\s+/g, " ").trim();
  if (normalized.includes("aws dynamodb") || /aws --region[^\n]*dynamodb/.test(normalized)) {
    return "aws dynamodb 직접 호출은 차단됩니다. dy CLI를 사용하세요.";
  }
  if (
    /\bdy\s+(put|del|upd|bwrite|admin|bootstrap|import|export|backup|restore)\b/.test(normalized)
  ) {
    return "dy 쓰기/관리 명령은 차단됩니다. 읽기 전용 명령만 허용: list, desc, get, query, scan";
  }
  return null;
}

function checkRequireIssueLink(command: string): string | null {
  if (!command.includes("gh pr create")) return null;
  if (/(closes|fixes|resolves)\s+#[0-9]+/i.test(command)) return null;
  if (/(closes|fixes|resolves)\s+https:\/\/github\.com\//i.test(command)) return null;
  if (/https:\/\/(app\.)?notion\.com\/|https:\/\/(www\.)?notion\.so\//i.test(command)) return null;
  return "PR body에 GitHub 이슈 링크 또는 Notion 태스크 링크가 없습니다. closes/fixes/resolves #<number>나 Notion URL을 포함하세요.";
}

function checkPrePushGate(command: string, cwd: string): string | null {
  if (!command.includes("git push")) return null;

  let projectRoot = "";
  try {
    projectRoot = execFileSync("git", ["rev-parse", "--show-toplevel"], {
      cwd,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
  } catch {
    return null;
  }
  if (!projectRoot) return null;

  const pkgPath = join(projectRoot, "package.json");
  if (existsSync(pkgPath)) {
    try {
      const pkg = JSON.parse(readFileSync(pkgPath, "utf8"));
      const scripts = pkg?.scripts ?? {};
      let pkgMgr = "npm";
      if (existsSync(join(projectRoot, "pnpm-lock.yaml"))) pkgMgr = "pnpm";
      else if (existsSync(join(projectRoot, "yarn.lock"))) pkgMgr = "yarn";
      else if (existsSync(join(projectRoot, "bun.lockb"))) pkgMgr = "bun";

      if ("lint" in scripts) {
        const res = spawnSync(pkgMgr, ["run", "lint"], { cwd: projectRoot, encoding: "utf8" });
        if (res.status !== 0) return `lint 실패 (${pkgMgr} run lint)`;
      }
      if ("test" in scripts) {
        const res = spawnSync(pkgMgr, ["run", "test"], { cwd: projectRoot, encoding: "utf8" });
        if (res.status !== 0) return `test 실패 (${pkgMgr} run test)`;
      }
    } catch {
      // ignore malformed package.json
    }
    return null;
  }

  const makefilePath = join(projectRoot, "Makefile");
  if (existsSync(makefilePath)) {
    try {
      const mk = readFileSync(makefilePath, "utf8");
      if (/^lint:/m.test(mk)) {
        const res = spawnSync("make", ["lint"], { cwd: projectRoot, encoding: "utf8" });
        if (res.status !== 0) return "lint 실패 (make lint)";
      }
      if (/^test:/m.test(mk)) {
        const res = spawnSync("make", ["test"], { cwd: projectRoot, encoding: "utf8" });
        if (res.status !== 0) return "test 실패 (make test)";
      }
    } catch {
      // ignore
    }
  }
  return null;
}

function checkNotionLocalPath(toolName: string, input: unknown): string | null {
  if (!existsSync(NOTION_GATE_PY)) return null;
  try {
    const out = execFileSync("python3", [NOTION_GATE_PY], {
      input: JSON.stringify({ tool_name: toolName, tool_input: input }),
      encoding: "utf8",
      timeout: 5000,
    }).trim();
    if (!out) return null;
    const parsed = JSON.parse(out);
    const hookOut = parsed?.hookSpecificOutput;
    if (hookOut?.permissionDecision === "deny") {
      return hookOut.permissionDecisionReason || "Notion 본문에 허용되지 않는 로컬 경로 또는 기호가 포함되어 있습니다.";
    }
    if (parsed?.decision === "deny") {
      return parsed.reason || "Notion 본문 검사를 통과하지 못했습니다.";
    }
  } catch {
    // fail-open on script errors
  }
  return null;
}

export default function (pi: ExtensionAPI) {
  pi.on("tool_call", async (event, ctx) => {
    if (isToolCallEventType("bash", event)) {
      const command = event.input.command ?? "";
      const cwd = ctx.cwd ?? process.cwd();

      const reason =
        checkBlockNodeModulesSymlink(command) ??
        checkDdbReadonly(command) ??
        checkRequireIssueLink(command) ??
        checkPrePushGate(command, cwd);

      if (reason) return { block: true, reason };
      return;
    }

    if (NOTION_WRITE_RE.test(event.toolName)) {
      const reason = checkNotionLocalPath(event.toolName, event.input);
      if (reason) return { block: true, reason };
    }
  });
}
