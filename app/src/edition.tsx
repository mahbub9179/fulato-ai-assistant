import { Code2, PlugZap } from 'lucide-react'
import type { ComponentType, ReactNode } from 'react'
import { isStandaloneConn, useStore } from './api'
import { later } from './later'

/** What the Video Studio has besides the editor. Scenes made from code, AI apps and drafts for other people run on the PC itself, so only an admin of that PC has them. */
export type StudioPage = { key: string; label: string; icon: ReactNode; Page: ComponentType }
export type ReviewPart = ComponentType<{ pid: string; t: number; ids: string[]; seek: (t: number) => void; save?: () => Promise<unknown>; pro?: boolean }>
/** True for an admin who is connected to a PC. */
export const useMore = () => useStore((s) => s.user?.role === 'admin' && !!s.conn && !isStandaloneConn(s.conn))
const Motion = later<{ pid: string; t: number }>(() => import('./studio/Motion')), Review = later<any>(() => import('./studio/Review'))
const Tools: ReviewPart = (x) => useMore() ? <>{x.pro && <Motion pid={x.pid} t={x.t} />}<Review {...x} /></> : null
export const EDITION: { alone: boolean; name: string; pages: StudioPage[]; Review?: ReviewPart } = {
  alone: false, name: 'Video Studio', Review: Tools, pages: [{ key: 'scenes', label: 'Scenes', icon: <Code2 size={17} />, Page: later(() => import('./Scenes')) }, { key: 'connect', label: 'Connect AI', icon: <PlugZap size={17} />, Page: later(() => import('./ConnectAI')) }],
}
const asked = new URLSearchParams(location.search), id = (k: string) => (/^[0-9a-f]{6,16}$/.test(asked.get(k) || '') ? asked.get(k)! : '')
/** A project an AI app wants to show: from the address (?project= to edit, ?watch= for the finished video), or while FULATO is open. */
export const link = { project: id('project'), watch: id('watch') }
