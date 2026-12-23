/** The windows of the creator tools, loaded when the first one opens. */
import { lazy, Suspense } from 'react'
import type { P } from '../prod/ui'

const w = (f: () => Promise<any>, n: string) => lazy(async () => ({ default: (await f())[n] as React.ComponentType<any> }))
const pics = () => import('./Graphics'), rec = () => import('./Record')
const ALL: Record<string, React.LazyExoticComponent<any>> = { graphic: w(pics, 'GraphicWin'), device: w(pics, 'DeviceWin'), record: w(rec, 'RecordWin'), room: w(rec, 'RoomWin'), live: w(rec, 'LiveWin') }
export const KITS = Object.keys(ALL)
export default function Kit({ k, ...x }: P & { k: string }) { const C = ALL[k] as any; return <Suspense fallback={null}><C {...x} /></Suspense> }
