import { create } from 'zustand'

/** The answer that is being made into a picture; empty: none. */
export const useShareCard = create<{ text: string; question: string }>(() => ({ text: '', question: '' }))
