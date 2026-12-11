import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const HOME = homedir();
const ORCH_DIR = join(HOME, "src/orch-personal");
const TEMPLATE_PATH = join(HOME, "dotfiles/claude/commands/activities.md");

function runScript(scriptName: string, args: string[]): string {
  const fullPath = join(ORCH_DIR, scriptName);
  if (!existsSync(fullPath)) return `(script not found: ${fullPath})`;
  try {
    return execFileSync(fullPath, args, {
      encoding: "utf8",
      timeout: 30000,
    }).trim();
  } catch (err: any) {
    const out = (err?.stdout || "").toString().trim();
    const errText = (err?.stderr || err?.message || "unknown error").toString().trim();
    return [out, `[error: ${errText}]`].filter(Boolean).join("\n");
  }
}

function stripFrontmatter(md: string): string {
  return md.replace(/^---\n[\s\S]*?\n---\n*/, "");
}

export default function (pi: ExtensionAPI) {
  pi.registerCommand("activities", {
    description:
      "orchestration 한 바퀴. 새로 응답한 세션에서 정할 결정을 결정 노트로 쌓고 mdr로 열기 ([-a: 디버그용 세션 표])",
    handler: async (args, ctx) => {
      const trimmed = (args || "").trim();

      if (trimmed === "-a") {
        const table = runScript("activities.sh", ["-a"]);
        pi.sendUserMessage(
          `아래 \`~/src/orch-personal/activities.sh -a\` 출력만 코드블록으로 보여 주고 끝내십시오.\n\n\`\`\`\n${table}\n\`\`\``
        );
        return;
      }

      if (!existsSync(TEMPLATE_PATH)) {
        ctx.ui.notify(`activities.md를 찾을 수 없습니다: ${TEMPLATE_PATH}`, "error");
        return;
      }

      const raw = stripFrontmatter(readFileSync(TEMPLATE_PATH, "utf8"));
      const newSessions = runScript("activities.sh", ["--new"]);
      const waitingDecisions = runScript("ask-decisions.sh", ["--list"]);

      const expanded = raw
        .replace("!`~/src/orch-personal/activities.sh --new`", newSessions || "(없음)")
        .replace("!`~/src/orch-personal/ask-decisions.sh --list`", waitingDecisions || "(없음)");

      const prompt = trimmed ? `인자: ${trimmed}\n\n${expanded}` : expanded;
      pi.sendUserMessage(prompt);
    },
  });
}
