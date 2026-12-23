import { Code2, PlugZap } from 'lucide-react'
import type { ComponentType, ReactNode } from 'react'
import ConnectAI from './ConnectAI'
import Scenes from './Scenes'

/** Fulato Studio: the studio is the whole app, with two pages more: scenes made from code, and the AI apps. */
export type StudioPage = { key: string; label: string; icon: ReactNode; Page: ComponentType }
export const EDITION: { alone: boolean; name: string; pages: StudioPage[] } = {
  alone: true, name: 'Fulato Studio', pages: [{ key: 'scenes', label: 'Scenes', icon: <Code2 size={17} />, Page: Scenes }, { key: 'connect', label: 'Connect AI', icon: <PlugZap size={17} />, Page: ConnectAI }],
}
