import type { ReactNode } from "react"
import { Box, Button, Group, NumberInput, Paper, PasswordInput, Select, SimpleGrid, Stack, Text, TextInput, Textarea, Checkbox } from "@mantine/core"
import { MainContentTemplate } from "@/layout/components/MainContentTemplate"
import { ScreenToolbar } from "@/layout/components/ScreenToolbar"
import { DataGrid } from "@/shared/components/grid"
import { setExtraToolbarLabels } from "./stubs/useScreenButtonPermissions"
import type { Block, BlockType, Region, Screen } from "./protocol"

export type Navigate = (screenId: string) => void

const region = (b: Block): Region => b.region ?? "content"
const blocksIn = (s: Screen, r: Region) => s.blocks.filter((b) => region(b) === r)
const go = (b: Block, navigate: Navigate) => () => {
  if (b.target_screen_id) navigate(b.target_screen_id)
}

type Control = "text" | "password" | "number" | "date" | "select" | "textarea" | "checkbox"
const PASSWORD_LABEL = /비밀번호|password/i
const SELECT_LABEL = /상태|여부|구분|유형/

export function controlOf(b: Block): Control {
  const declared = b.presentation?.control
  if (declared === "password" || PASSWORD_LABEL.test(b.label)) return "password"
  if (declared && declared in INPUTS) return declared as Control
  return "text"
}

// Studio input control -> target (Mantine) component, used in forms and detail panels.
const INPUTS: Record<Control, (b: Block) => ReactNode> = {
  text: (b) => <TextInput label={b.label} placeholder={b.content} size="xs" />,
  password: (b) => <PasswordInput label={b.label} placeholder={b.content} size="xs" />,
  number: (b) => <NumberInput label={b.label} placeholder={b.content} size="xs" />,
  date: (b) => <TextInput type="date" label={b.label} size="xs" />,
  select: (b) => <Select label={b.label} placeholder={b.content || "선택"} data={b.presentation?.options ?? []} size="xs" />,
  textarea: (b) => <Textarea label={b.label} placeholder={b.content} size="xs" autosize minRows={2} />,
  checkbox: (b) => <Checkbox label={b.label} size="xs" />,
}

// Search-area fields follow the target's compact horizontal filter style.
function FilterField({ b }: { b: Block }) {
  const select = controlOf(b) === "select" || SELECT_LABEL.test(b.label)
  return (
    <Stack gap={4} style={{ flexShrink: 0 }}>
      <Text size="xs" fw={600} c="dimmed">{b.label}</Text>
      {select
        ? <Select placeholder="전체" data={b.presentation?.options ?? []} size="xs" style={{ width: 120 }} />
        : <TextInput placeholder={b.content} size="xs" style={{ width: 180 }} />}
    </Stack>
  )
}

function Table({ b }: { b: Block }) {
  const columns = b.columns ?? []
  const data = (b.rows ?? []).map((row, i) => ({
    __k: String(i), ...Object.fromEntries(columns.map((_, j) => ["c" + j, row[j] ?? ""])),
  }))
  return (
    <Paper withBorder p="sm" style={{ display: "flex", flexDirection: "column", minHeight: 0 }}>
      <Group justify="space-between" mb={6}>
        <Text size="xs" fw={600}>{b.label}</Text>
        <Text size="xs" c="dimmed">총 {data.length}건</Text>
      </Group>
      <DataGrid<Record<string, string>>
        columns={columns.map((header, j) => ({
          key: "c" + j, header, accessor: "c" + j, align: "left" as const, width: b.column_widths?.[j],
        }))}
        data={data}
        rowKey="__k"
        showRowNumber
        showSelectAll={false}
        style={{ height: 260 }}
      />
    </Paper>
  )
}

const lines = (text: string) => text.split(/\n|,|·/).map((t) => t.trim()).filter(Boolean)

// Studio block type -> target component. Every block type has exactly one entry.
const BLOCKS: Record<BlockType, (b: Block, navigate: Navigate) => ReactNode> = {
  heading: (b) => <Text size="sm" fw={600}>{b.label}</Text>,
  text: (b) => (
    <Box>
      <Text size="xs" fw={600}>{b.label}</Text>
      <Text size="sm" c="dimmed">{b.content}</Text>
    </Box>
  ),
  card: (b) => (
    <Paper withBorder p="sm">
      <Text size="xs" fw={600}>{b.label}</Text>
      <Text size="sm" c="dimmed">{b.content}</Text>
    </Paper>
  ),
  input: (b) => INPUTS[controlOf(b)](b),
  button: (b, navigate) => <Button variant="default" size="xs" onClick={go(b, navigate)}>{b.label}</Button>,
  stat: (b) => (
    <Paper withBorder p="sm">
      <Text size="xs" c="dimmed" fw={600}>{b.label}</Text>
      <Text size="lg" fw={700}>{b.content}</Text>
    </Paper>
  ),
  list: (b) => (
    <Stack gap={2}>
      <Text size="xs" fw={600}>{b.label}</Text>
      {lines(b.content).map((t, i) => <Text key={i} size="sm">• {t}</Text>)}
    </Stack>
  ),
  navigation: (b) => (
    <Box>
      <Text size="xs" fw={600}>{b.label}</Text>
      <Text size="sm" c="dimmed">{b.content}</Text>
    </Box>
  ),
  table: (b) => <Table b={b} />,
}

export const renderBlock = (b: Block, navigate: Navigate) => (
  <Box key={b.id}>{(BLOCKS[b.type] ?? BLOCKS.text)(b, navigate)}</Box>
)

// Labels the target toolbar prints itself -> its fixed slots. Any other label keeps its text in an extra slot.
const TOOLBAR_SLOTS: [RegExp, string][] = [
  [/^(조회|검색)$/, "onInq"], [/^(신규|추가)$/, "onNew"], [/^저장$/, "onSave"], [/^삭제$/, "onDelete"],
  [/^(엑셀|엑셀 ?다운로드)$/, "onExcel"],
]

function Toolbar({ buttons, navigate }: { buttons: Block[]; navigate: Navigate }) {
  const handlers: Record<string, () => void> = {}
  const extra: Block[] = []
  for (const b of buttons) {
    const slot = TOOLBAR_SLOTS.find(([re]) => re.test(b.label.trim()))?.[1]
    if (slot && !handlers[slot]) handlers[slot] = go(b, navigate)
    else extra.push(b)
  }
  setExtraToolbarLabels(extra.slice(0, 5).map((b) => b.label))
  extra.slice(0, 5).forEach((b, i) => (handlers["onAdd" + (i + 1)] = go(b, navigate)))
  return <ScreenToolbar pgmId="STUDIO_PREVIEW" {...handlers} />
}

export function ScreenContent({ screen, navigate }: { screen: Screen; navigate: Navigate }) {
  const header = blocksIn(screen, "header")
  const filters = blocksIn(screen, "filters")
  const actions = blocksIn(screen, "actions")
  const content = [...blocksIn(screen, "navigation"), ...header.slice(1), ...blocksIn(screen, "content")]
  const detail = blocksIn(screen, "detail")
  const searchArea = filters.length
    ? <Group gap="md" wrap="wrap" align="flex-end">{filters.map((b) => <FilterField key={b.id} b={b} />)}</Group>
    : undefined
  const toolbar = actions.length ? <Toolbar buttons={actions} navigate={navigate} /> : undefined
  const stats = content.filter((b) => b.type === "stat")
  const rest = content.filter((b) => b.type !== "stat")
  const main = (
    <Stack gap="sm" style={{ flex: 1, minHeight: 0, overflowY: "auto" }}>
      {!searchArea && toolbar && <Group justify="flex-end">{toolbar}</Group>}
      {header[0]?.content && <Text size="sm" c="dimmed">{header[0].content}</Text>}
      {stats.length > 0 && (
        <SimpleGrid cols={Math.min(stats.length, 4)} spacing="sm">{stats.map((b) => renderBlock(b, navigate))}</SimpleGrid>
      )}
      {rest.map((b) => renderBlock(b, navigate))}
    </Stack>
  )
  return (
    <MainContentTemplate title={header[0]?.label ?? screen.title} searchArea={searchArea} actions={searchArea ? toolbar : undefined}>
      {detail.length ? (
        <SimpleGrid cols={2} spacing="sm" style={{ flex: 1, minHeight: 0 }}>
          {main}
          <Paper withBorder p="sm">
            <Text size="xs" fw={600} mb={6}>상세</Text>
            <Stack gap="xs">{detail.map((b) => renderBlock(b, navigate))}</Stack>
          </Paper>
        </SimpleGrid>
      ) : main}
    </MainContentTemplate>
  )
}

// Login-like screens use the target's sign-in frame (LoginPage) instead of the work shell.
export function isLoginLike(screen: Screen) {
  const passwordField = screen.blocks.some((b) => b.type === "input" && controlOf(b) === "password")
  return ((screen.layout ?? "form") === "form" && passwordField) || screen.title.includes("로그인")
}

export function LoginContent({ screen, navigate }: { screen: Screen; navigate: Navigate }) {
  const heading = screen.blocks.find((b) => b.type === "heading")
  const body = screen.blocks.filter((b) => b !== heading && b.type !== "button")
  const buttons = screen.blocks.filter((b) => b.type === "button")
  return (
    <Box
      style={{
        minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center",
        background: "linear-gradient(135deg, var(--mantine-color-brand-8) 0%, var(--mantine-color-brand-6) 50%, var(--mantine-color-brand-4) 100%)",
      }}
    >
      <Paper p="xl" shadow="lg" radius="md" withBorder style={{ width: 380 }}>
        <Stack align="center" gap={4} mb="xl">
          <Text size="xl" fw={700} c="brand.8">{heading?.label ?? screen.title}</Text>
          {heading?.content && <Text size="xs" c="dimmed" ta="center">{heading.content}</Text>}
        </Stack>
        <Stack gap="md">
          {body.map((b) => renderBlock(b, navigate))}
          {buttons.map((b, i) => (
            <Button key={b.id} fullWidth size="sm" variant={i === 0 ? "filled" : "default"} onClick={go(b, navigate)}>{b.label}</Button>
          ))}
        </Stack>
      </Paper>
    </Box>
  )
}
