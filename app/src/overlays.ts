import { create } from 'zustand'

export type WsId = 'write' | 'docs' | 'code' | 'research' | 'apps' | 'visual'
export type WsTurn = { role: 'user' | 'ai' | 'error'; text: string; model?: string; ms?: number }
export type WsModel = { value: string; label: string; group: string; vision?: boolean; online?: boolean; note?: string }
export type WsInfo = { capabilities: Record<string, string>; models: WsModel[]; online: boolean; main: string }

type WsState = {
  open: WsId | null
  info: WsInfo | null
  model: string
  chats: Partial<Record<WsId, WsTurn[]>>
  set: (p: Partial<WsState>) => void
  say: (id: WsId, t: WsTurn) => void
}

export const useWs = create<WsState>((set) => ({
  open: null,
  info: null,
  model: 'auto',
  chats: {},
  set: (p) => set(p),
  say: (id, t) => set((s) => ({ chats: { ...s.chats, [id]: [...(s.chats[id] || []).slice(-40), t] } })),
}))

export const openWorkspace = (id: WsId) => useWs.getState().set({ open: id })

export const useAutopilot = create<{ open: boolean }>(() => ({ open: false }))
export const openAutopilot = () => useAutopilot.setState({ open: true })

export const useTranslate = create<{ open: boolean }>(() => ({ open: false }))
export const openTranslate = () => useTranslate.setState({ open: true })

export const useCompare = create<{ open: boolean }>(() => ({ open: false }))
export const openCompare = () => useCompare.setState({ open: true })

export const useMeetings = create<{ open: boolean }>(() => ({ open: false }))
export const openMeetings = () => useMeetings.setState({ open: true })

/** Editing videos is a program of its own, Fulato Studio: this opens its page. */
export const openStudio = () => { window.open('https://fulato.com/studio', '_blank', 'noopener') }
