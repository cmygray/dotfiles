import { execFileSync } from "node:child_process";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

let cachedRexContext: string | null | undefined = undefined;

function getRexSessionContext(): string | null {
  if (cachedRexContext !== undefined) return cachedRexContext;
  if (!process.env.REX_BLOCK && !process.env.REX_SERVER) {
    cachedRexContext = null;
    return null;
  }
  try {
    const out = execFileSync(
      "rex",
      ["__internal", "session-start", "--agent", "pi", "--feature-session-naming=false"],
      { encoding: "utf8", timeout: 5000, stdio: ["ignore", "pipe", "ignore"] }
    ).trim();
    cachedRexContext = out || null;
  } catch {
    cachedRexContext = null;
  }
  return cachedRexContext;
}

export default function (pi: ExtensionAPI) {
  pi.on("before_agent_start", async (event) => {
    const rexContext = getRexSessionContext();
    if (!rexContext) return;
    if (event.systemPromptOptions?.sections) {
      event.systemPromptOptions.sections["rex_terminal"] = rexContext;
    }
  });
}
