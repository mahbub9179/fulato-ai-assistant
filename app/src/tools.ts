/** Single source of truth for composer tools (shared across mobile bottom sheet and desktop popover). */
import { Code2, FileText, Image as ImageIcon, PenLine, Search } from 'lucide-react'
import type { WsId } from './Workspace'

export type ToolItem = {
  id: WsId
  label: string
  desc: string
  icon: any
  color: string
}

export type ToolGroup = {
  id: 'create' | 'analyze'
  label: string
  tools: ToolItem[]
}

export const TOOL_GROUPS: ToolGroup[] = [
  {
    id: 'create',
    label: 'Create',
    tools: [
      { id: 'write', label: 'Write & Create', desc: 'Draft, rewrite & polish', icon: PenLine, color: 'text-[var(--text-2)]' },
      { id: 'code', label: 'Code & Debug', desc: 'Generate & fix code', icon: Code2, color: 'text-[var(--text-2)]' },
    ],
  },
  {
    id: 'analyze',
    label: 'Analyze',
    tools: [
      { id: 'docs', label: 'PDF & Docs', desc: 'Read & summarize files', icon: FileText, color: 'text-[var(--text-2)]' },
      { id: 'research', label: 'Research', desc: 'Structured topic reports', icon: Search, color: 'text-[var(--text-2)]' },
      { id: 'visual', label: 'Analyze Image', desc: 'Ask about a picture', icon: ImageIcon, color: 'text-[var(--text-2)]' },
    ],
  },
]

export const ALL_TOOLS: ToolItem[] = TOOL_GROUPS.flatMap((g) => g.tools)
