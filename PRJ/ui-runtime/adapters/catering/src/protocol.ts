// Studio screen protocol v1. Studio's copy of these types lives in PRJ/frontend/src/types.ts.
export type BlockType = "heading" | "text" | "input" | "button" | "card" | "list" | "stat" | "navigation" | "table"
export type Region = "header" | "navigation" | "filters" | "actions" | "content" | "detail"
export type Block = {
  id: string
  type: BlockType
  label: string
  content: string
  region?: Region | null
  columns?: string[]
  column_widths?: number[]
  rows?: string[][]
  target_screen_id?: string | null
  presentation?: { control?: string | null; options?: string[] } | null
}
export type Screen = { id: string; title: string; layout?: string | null; blocks: Block[] }
export type Variant = "full" | "content"
export type ScreenMessage = {
  type: "studio-screen"
  version: 1
  variant: Variant
  screen: Screen
  screens: { id: string; title: string }[]
}

export function post(message: { type: string; [key: string]: unknown }) {
  // The frame has an opaque origin and holds no secrets, so "*" leaks nothing.
  window.parent.postMessage(message, "*")
}

export function parseScreenMessage(data: unknown): ScreenMessage | null {
  const m = data as Partial<ScreenMessage> | null
  if (!m || m.type !== "studio-screen" || m.version !== 1) return null
  if (!m.screen || !Array.isArray(m.screen.blocks) || !Array.isArray(m.screens)) return null
  return { ...m, variant: m.variant === "content" ? "content" : "full" } as ScreenMessage
}

// ?variant=content&screen=<url-encoded Screen JSON> renders without a parent, for screenshots.
export function screenFromQuery(search: string): ScreenMessage | null {
  const q = new URLSearchParams(search)
  const raw = q.get("screen")
  if (!raw) return null
  let screen: Screen
  try {
    screen = JSON.parse(raw) as Screen
  } catch {
    post({ type: "studio-error", message: "screen query is not valid JSON" })
    return null
  }
  return parseScreenMessage({
    type: "studio-screen", version: 1, variant: q.get("variant"), screen,
    screens: [{ id: screen.id, title: screen.title }],
  })
}
