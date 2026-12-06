import "./netGuard"
import { Component, useEffect, useMemo, useState } from "react"
import type { ReactNode } from "react"
import ReactDOM from "react-dom/client"
import { Box, MantineProvider } from "@mantine/core"
import { DatesProvider } from "@mantine/dates"
import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css"
import "@mantine/core/styles.css"
import "@mantine/dates/styles.css"
import "dayjs/locale/ko"
import "@/global.css"
import { buildTheme } from "@/theme"
import { useSettingsStore } from "@/store/useSettingsStore"
import { useAuthStore } from "@/store/useAuthStore"
import { useViewStore } from "@/store/useViewStore"
import { MainLayout } from "@/layout/MainLayout"
import { LoginContent, ScreenContent, isLoginLike } from "./blocks"
import { parseScreenMessage, post, screenFromQuery } from "./protocol"
import type { ScreenMessage } from "./protocol"

const navigate = (screenId: string) => post({ type: "studio-navigate", screenId })
let shownScreenId: string | null = null

// The target shell reads its menu, user and tabs from these stores; seed them instead of its API.
function seedShell({ screen, screens }: ScreenMessage) {
  useAuthStore.setState({
    user: { userId: "preview", userName: "Studio 미리보기", role: "USER" },
    authChecked: true,
    menuItems: [{ id: "studio-screens", label: "업무 화면", children: screens.map((s) => ({ id: s.id, label: s.title })) }],
    openableTabIds: screens.map((s) => s.id),
    menuLoading: false, menuError: null, favorites: [], favoriteMenuIds: new Set(),
  } as never)
  useViewStore.setState({ tabs: [{ id: screen.id, label: screen.title }], activeTabId: screen.id, sidebarVisible: true } as never)
}

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  componentDidCatch(error: unknown) {
    post({ type: "studio-error", message: error instanceof Error ? error.message : String(error) })
  }
  render() {
    return this.state.failed ? null : this.props.children
  }
}

function Frame({ message }: { message: ScreenMessage }) {
  const { screen, variant } = message
  useEffect(() => {
    const id = requestAnimationFrame(() => post({ type: "studio-rendered", screenId: screen.id }))
    return () => cancelAnimationFrame(id)
  }, [message, screen.id])
  if (isLoginLike(screen)) return <LoginContent screen={screen} navigate={navigate} />
  if (variant === "content") {
    return (
      <Box style={{ height: "100vh", display: "flex", flexDirection: "column", background: "var(--mantine-color-white)" }}>
        <ScreenContent screen={screen} navigate={navigate} />
      </Box>
    )
  }
  return (
    <Box style={{ height: "100vh" }}>
      <MainLayout renderTabContent={(id) => (id === screen.id ? <ScreenContent screen={screen} navigate={navigate} /> : null)} />
    </Box>
  )
}

function prepare(message: ScreenMessage | null) {
  if (!message) return null
  shownScreenId = message.screen.id
  if (message.variant === "full" && !isLoginLike(message.screen)) seedShell(message)
  return message
}

// A menu or tab click in the real shell activates another tab: ask Studio for that screen.
useViewStore.subscribe((state) => {
  if (shownScreenId && state.activeTabId && state.activeTabId !== shownScreenId) navigate(state.activeTabId)
})

function Root() {
  const [message, setMessage] = useState<ScreenMessage | null>(() => prepare(screenFromQuery(location.search)))
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (event.source !== window.parent) return
      const next = parseScreenMessage(event.data)
      if (next) setMessage(prepare(next))
    }
    window.addEventListener("message", onMessage)
    post({ type: "studio-ready" })
    return () => window.removeEventListener("message", onMessage)
  }, [])
  const primaryColor = useSettingsStore((s) => s.primaryColor)
  const fontSizeLevel = useSettingsStore((s) => s.fontSizeLevel)
  const theme = useMemo(() => buildTheme(primaryColor, fontSizeLevel), [primaryColor, fontSizeLevel])
  return (
    <MantineProvider theme={theme} defaultColorScheme="light">
      <DatesProvider settings={{ locale: "ko", firstDayOfWeek: 0 }}>
        <Boundary key={message?.screen.id}>{message && <Frame message={message} />}</Boundary>
      </DatesProvider>
    </MantineProvider>
  )
}

ReactDOM.createRoot(document.getElementById("root")!).render(<Root />)
