import { PlugZap } from 'lucide-react'
import type { ComponentType, ReactNode } from 'react'
import ConnectAI from './ConnectAI'

/** Fulato Studio: the studio is the whole app, with one page more for the AI apps. */
export type StudioPage = { key: string; label: string; icon: ReactNode; Page: ComponentType }
export const EDITION: { alone: boolean; name: string; pages: StudioPage[] } = {
  alone: true, name: 'Fulato Studio', pages: [{ key: 'connect', label: 'Connect AI', icon: <PlugZap size={17} />, Page: ConnectAI }],
}
