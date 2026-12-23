import type { ComponentType, ReactNode } from 'react'

/** Which app this page belongs to. FULATO shows the studio as one of its sections; Fulato Studio is the studio alone and has its own copy of this file. */
export type StudioPage = { key: string; label: string; icon: ReactNode; Page: ComponentType }
export const EDITION: { alone: boolean; name: string; pages: StudioPage[] } = { alone: false, name: 'Video Studio', pages: [] }
