/** Hardware control panels over Web MIDI: knobs and faders send c<channel>.<number>, buttons n<channel>.<number>. */
export const KNOBS: [string, string][] = [['scrub', 'Playhead'], ['tlzoom', 'Timeline zoom'], ['main', 'Main volume'], ['lift', 'Lift brightness'], ['gam', 'Gamma brightness'], ['gain', 'Gain brightness'], ['off', 'Offset brightness'], ['exp', 'Exposure'], ['con', 'Contrast'], ['sat', 'Saturation'], ['temp', 'Temperature'], ['tint', 'Tint']]
type Msg = (key: string, v: number, down: boolean) => void
let access: any = null
const subs = new Set<Msg>()
const hear = (e: any) => { const [s, n, v] = e.data as Uint8Array, k = s >> 4, ch = (s & 15) + 1; if (k === 11) subs.forEach((f) => f(`c${ch}.${n}`, v / 127, true)); else if (k === 9 || k === 8) subs.forEach((f) => f(`n${ch}.${n}`, v / 127, k === 9 && v > 0)) }
const wire = () => { for (const i of access.inputs.values()) i.onmidimessage = hear }
async function open() {
  if (access) return access
  const f = (navigator as any).requestMIDIAccess; if (!f) throw new Error('This browser cannot talk to control panels. Use FULATO in Chrome or Edge, or the desktop app.')
  try { access = await f.call(navigator) } catch { throw new Error('The browser did not allow control panels for this page.') }
  wire(); access.addEventListener?.('statechange', wire); return access
}
/** The names of the connected panels, again when one is plugged in or out. */
export async function midiInputs(on: (l: string[]) => void) {
  const a = await open(), tell = () => on([...a.inputs.values()].filter((i: any) => i.state !== 'disconnected').map((i: any) => i.name || 'MIDI')); tell(); a.addEventListener?.('statechange', tell)
}
let learning = false
/** Gives the next control that is moved. */
export function learnMidi(on: (key: string) => void) {
  learning = true; const f: Msg = (k, _, down) => { if (down) on(k) }; subs.add(f); void open().catch(() => {})
  return () => { subs.delete(f); setTimeout(() => { learning = false }, 400) }
}
/** Runs the mapped actions while the editor is open. */
export function startMidi(map: () => Record<string, string>, on: (action: string, v: number, knob: boolean) => void) {
  const f: Msg = (k, v, down) => { if (learning) return; const a = map()[k]; if (a && (k[0] === 'c' || down)) on(a, v, k[0] === 'c') }
  subs.add(f); open().catch(() => {}); return () => { subs.delete(f) }
}
