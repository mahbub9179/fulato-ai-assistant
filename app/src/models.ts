/** Which model of an API key answers, and how it is asked to answer quickly.
 *
 *  Names are matched by family and version, not by one fixed list: a new version of a family is picked up by
 *  itself from the list the key returns. Keep in step with assistant/model_speed.py (tests/test_model_speed.py
 *  runs both on the same cases).
 */

/** Families in the order they answer fastest, per provider. Inside one family the newest version wins. */
const FAST: Record<string, RegExp[]> = {
  gemini: [/flash-lite/, /^gemini-3\.6-flash/, /^gemini-helium/, /^gemini-3-flash/, /flash/, /^gemini-/],
  groq: [/gpt-oss-20b/, /gpt-oss-120b/, /8b-instant/, /qwen/, /llama/],
  cerebras: [/gpt-oss/, /qwen/, /8b/, /llama/],
  openai: [/luna/, /terra/, /nano/, /mini/, /-sol/, /^gpt-4/, /^gpt-/],
  anthropic: [/haiku/, /sonnet/, /opus/],
  mistral: [/nano/, /ministral-.*3b/, /ministral-.*8b/, /ministral/, /small/, /flash/],
  deepseek: [/flash/, /chat/],
  xai: [/fast/, /mini/, /^grok-\d/],
  perplexity: [/^sonar$/, /^sonar/],
  openrouter: [/flash-lite/, /luna/, /haiku/, /gpt-oss-20b/, /lightning/, /nano(?!-omni)/, /gpt-oss/, /gemma-.*26b/, /flash/, /gemma/],
}
/** For a provider without its own list, and after the list above. */
const FAST_ANY: RegExp[] = [/flash-lite|instant|lightning/, /nano|luna|haiku/, /gpt-oss-20b/, /(?<!ge)mini(?!max|stral)/, /flash|turbo/, /small|lite/, /gpt-oss|\b(?:7|8|9|17|20|26|27)b\b/]

/** Good for conversation: quick, and better at long answers than the smallest ones. */
const CHAT: Record<string, RegExp[]> = {
  gemini: [/^gemini-3\.8-flash/, /^gemini-helium/, /^gemini-3\.6-flash/, /^gemini-3\.5-flash-lite/, /^gemini-3-flash/, /flash(?!-lite)/, /flash/],
  groq: [/gpt-oss-120b/, /gpt-oss-20b/, /qwen/, /llama/],
  cerebras: [/gpt-oss/, /qwen/, /llama/],
  openai: [/terra/, /luna/, /-sol/, /gpt-4\.1$/, /gpt-4o$/, /mini/],
  anthropic: [/sonnet/, /haiku/, /opus/],
  mistral: [/mistral.*flash/, /mistral-small/, /mistral.*large/, /nano/, /mistral-medium/],
  deepseek: [/flash/, /chat/],
  xai: [/^grok-\d/],
  perplexity: [/^sonar$/, /^sonar-pro$/, /^sonar/],
  openrouter: [/glm-\d/, /nemotron-3\.5/, /gemini-.*flash/, /terra/, /gpt-oss-120b/, /deepseek/, /gemma/, /llama/, /qwen/],
}
const CHAT_ANY: RegExp[] = [/gemini-.*flash/, /gpt-oss-120b/, /glm-\d/, /deepseek/, /qwen/, /llama/, /gpt-/, /mistral/, /grok/, /sonar/]

/** Never picked by itself: batch queues, costly "pro" versions, models for one special field, models made to think long. */
const NOT_AUTO = /:batch|:tee|-pro\b|-cyber|codex|search-preview|reasoner|deep-research|-mythos|-fable|-astra|thinking/

function version(low: string): number {
  const m = low.replace(/\d{4}-?\d{2}-?\d{2}|\d{6,}/g, '').match(/(?:^|[a-z])[-/]?v?(\d{1,2})(?:[.-](\d{1,2}))?(?![\db])/)
  return m ? Number(m[1]) + Number(m[2] || 0) / 100 : 0
}

function order(models: string[], lists: RegExp[][]): string[] {
  const score = (m: string): number => {
    const low = m.toLowerCase()
    let base = 0
    for (const list of lists) {
      const i = list.findIndex((re) => re.test(low))
      if (i >= 0) return base + i + (NOT_AUTO.test(low) ? 500 : 0)
      base += list.length
    }
    return base + (NOT_AUTO.test(low) ? 500 : 0)
  }
  return models.map((m) => ({ m, s: score(m), v: version(m.toLowerCase()) }))
    .sort((a, b) => a.s - b.s || b.v - a.v || a.m.length - b.m.length || (a.m < b.m ? -1 : 1))
    .map((x) => x.m)
}

export const orderForChat = (kind: string, models: string[]) => order(models, [CHAT[kind] || [], CHAT_ANY])
export const orderForSpeed = (kind: string, models: string[]) => order(models, [FAST[kind] || [], FAST_ANY])

/** Small and quick by design: these are asked to think little in a conversation too. Bigger ones keep their own way. */
const LIGHT = /flash|helium|lite|luna|terra|haiku|nano|gpt-oss|instant|(?<!ge)mini(?!max|stral)|ministral|small/

/** Gemini's own "generateContent": how much it thinks before it answers. */
export function geminiThinking(model: string, fast: boolean): Record<string, unknown> | null {
  const low = model.toLowerCase().replace(/^models\//, '')
  if (!low.startsWith('gemini-') || (!fast && !LIGHT.test(low))) return null
  if (/^gemini-2\.5-pro/.test(low)) return null
  if (/^gemini-2/.test(low)) return /^gemini-2\.5/.test(low) ? { thinkingBudget: 0 } : null
  return { thinkingLevel: geminiEffort(low, fast) }
}
function geminiEffort(low: string, fast: boolean): string {
  if (/^gemini-(4|3\.8)/.test(low) || /pro/.test(low)) return 'low'  // no "minimal" there
  return fast || /lite/.test(low) ? 'minimal' : 'low'
}

/** Extra fields for a request in the OpenAI or Anthropic form, so the answer starts soon. A provider that does not
 *  know one of them answers 400; the caller then asks again without them. */
export function speedFields(kind: string, model: string, fast: boolean, tools = false): Record<string, unknown> {
  const low = model.toLowerCase().split('/').pop() || ''
  if (!fast && !LIGHT.test(low) && kind !== 'deepseek') return {}
  if (kind === 'anthropic') {
    if (/haiku-(4-5|5)/.test(low)) return fast ? { thinking: { type: 'disabled' } } : { output_config: { effort: 'low' } }
    return /(sonnet|opus)-5/.test(low) ? { output_config: { effort: 'low' } } : {}
  }
  if (kind === 'deepseek') return /reasoner/.test(low) ? {} : { thinking: { type: 'disabled' } }
  if (kind === 'openrouter') return /gpt-oss|gpt-[5-9]|gemini-[3-9]|gemini-helium|grok|glm|nemotron|haiku|sonnet-5|deepseek-v4/.test(low) ? { reasoning: { effort: 'low' } } : {}
  if (kind === 'gemini') {
    if (/^gemini-2\.5-(flash|lite)/.test(low)) return { reasoning_effort: 'none' }
    return /^gemini-([3-9]|helium)/.test(low) ? { reasoning_effort: geminiEffort(low, fast) } : {}
  }
  if (/gpt-oss/.test(low)) return { reasoning_effort: 'low' }
  if (/^gpt-[6-9].*(luna|terra)/.test(low)) return { reasoning_effort: fast || tools ? 'none' : 'low' }
  if (/^(gpt-[5-9]|o[1-9])/.test(low)) return { reasoning_effort: 'low' }
  if (kind === 'xai' && /^grok-(4\.[5-9]|[5-9])/.test(low)) return { reasoning_effort: 'low' }
  if (kind === 'groq' && /qwen/.test(low)) return { reasoning_effort: 'none' }
  return {}
}

/** These take "max_completion_tokens" and no temperature. */
export const isReasoningOnly = (model: string) => /^(gpt-[5-9]|o[1-9])/.test(model.toLowerCase().split('/').pop() || '')
/** Newer Claude models do not take a temperature. */
export const takesTemperature = (model: string) => !isReasoningOnly(model) && !/claude-([a-z]+-[5-9]|opus-4-[7-9])/.test(model.toLowerCase())
