import { Code2, PlugZap } from 'lucide-react'
import type { ComponentType, ReactNode } from 'react'
import ConnectAI from './ConnectAI'
import Scenes from './Scenes'
import Review from './studio/Review'

/** Fulato Studio: the studio is the whole app, with two pages more: scenes made from code, and the AI apps. */
export type StudioPage = { key: string; label: string; icon: ReactNode; Page: ComponentType }
export type ReviewPart = ComponentType<{ pid: string; t: number; ids: string[]; seek: (t: number) => void }>
export const EDITION: { alone: boolean; name: string; pages: StudioPage[]; Review?: ReviewPart } = {
  alone: true, name: 'Fulato Studio', Review, pages: [{ key: 'scenes', label: 'Scenes', icon: <Code2 size={17} />, Page: Scenes }, { key: 'connect', label: 'Connect AI', icon: <PlugZap size={17} />, Page: ConnectAI }],
}
