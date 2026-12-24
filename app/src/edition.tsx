import type { ComponentType, ReactNode } from 'react'

/** Which app this page belongs to. FULATO shows the studio as one of its sections; Fulato Studio is the studio alone and has its own copy of this file. */
export type StudioPage = { key: string; label: string; icon: ReactNode; Page: ComponentType }
export type ReviewPart = ComponentType<{ pid: string; t: number; ids: string[]; seek: (t: number) => void }>
export const EDITION: { alone: boolean; name: string; pages: StudioPage[]; Review?: ReviewPart } = { alone: false, name: 'Video Studio', pages: [] }
