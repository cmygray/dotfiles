import { execFileSync } from "node:child_process"
import { homedir } from "node:os"
import { isAbsolute, join, resolve } from "node:path"

const CHECKER = join(homedir(), "dotfiles/agent-common/comment-guard/comment_guard.py")

type Finding = { error_message?: string; warning_message?: string }

function check(payload: unknown): Finding {
  try {
    const out = execFileSync("python3", [CHECKER, "check"], {
      input: JSON.stringify(payload),
      encoding: "utf8",
      timeout: 5000,
    })
    return JSON.parse(out)
  } catch {
    return {}
  }
}

export default function (pi: any) {
  const pending = new Map<string, string>()

  pi.on("tool_call", async (event: any, ctx: any) => {
    const input = event.input ?? {}
    if (typeof input.path !== "string") return
    const path = isAbsolute(input.path) ? input.path : resolve(ctx?.cwd ?? process.cwd(), input.path)
    let payload: unknown
    if (event.toolName === "write") {
      payload = { path, content: input.content }
    } else if (event.toolName === "edit" && Array.isArray(input.edits)) {
      payload = { path, edits: input.edits.map((e: any) => ({ old: e.oldText, new: e.newText })) }
    } else {
      return
    }
    const session = ctx?.sessionManager?.getSessionId?.()
    const result = check({ ...(payload as object), agent: "pi", session })
    if (result.error_message) return { block: true, reason: result.error_message }
    if (result.warning_message) pending.set(event.toolCallId, result.warning_message)
  })

  pi.on("tool_result", async (event: any) => {
    const message = pending.get(event.toolCallId)
    if (!message) return
    pending.delete(event.toolCallId)
    if (event.isError) return
    return { content: [...(event.content ?? []), { type: "text", text: message }] }
  })
}
