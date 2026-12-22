/** Understands "remove the background" (and "make the background white") in a chat message. The words are
 *  shared with assistant/picture_ask.py, which does the same on the PC. */
import RULES from '../../assistant/picture_ask.json'

const re = (s: string) => new RegExp(s, 'iu')
const BG = re(RULES.background), CUT = re(RULES.remove), ALONE = re(RULES.alone), PUT = re(RULES.change), NOT = re(RULES.not)
const COLORS = Object.entries(RULES.colors).map(([hex, words]) => [hex, re(words)] as const)

/** null: not about removing the background. color: '' for see-through, or the colour to put behind. */
export function backgroundAsk(text: string): { color: string } | null {
  const t = (text || '').normalize('NFC')
  if (NOT.test(t)) return null
  if (!ALONE.test(t) && !(BG.test(t) && (CUT.test(t) || PUT.test(t)))) return null
  const cut = CUT.test(t), bg = BG.exec(t)
  if (/replac.{0,40}\bwith\b/i.test(t) && !COLORS.some(([, w]) => w.test(t))) return null
  // "remove the white background" names the old colour; "remove the background, make it white" the new one
  const said = cut && bg ? t.slice(bg.index + bg[0].length) : t, color = COLORS.find(([, w]) => w.test(said))?.[0] || ''
  if (!color && !ALONE.test(t) && !cut) return null  // "change the background to a beach" needs a picture model
  return { color }
}
/** The short answer, in the language the user wrote in. */
export const backgroundDone = (text: string, color: string) =>
  RULES[color ? 'colored' : 'done'][/[\u0980-\u09ff]/.test(text) ? 'bn' : /[\u0900-\u097f]/.test(text) ? 'hi' : 'en']
