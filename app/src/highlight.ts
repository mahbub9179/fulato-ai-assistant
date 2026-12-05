/** A small, fast code highlighter (no extra packages). It returns escaped HTML with token classes:
 *  hl-c comment, hl-s string, hl-n number, hl-k keyword, hl-f function, hl-t tag, hl-a attribute, hl-p property.
 *  Very large files are shown plain so typing stays fast. */

type Lang = { kw: string[]; line?: string[]; block?: [string, string][]; str?: string[]; html?: boolean; css?: boolean }

const C_LIKE = ['if', 'else', 'for', 'while', 'do', 'switch', 'case', 'break', 'continue', 'return', 'new', 'class', 'struct',
  'public', 'private', 'protected', 'static', 'const', 'void', 'int', 'long', 'float', 'double', 'char', 'bool', 'true',
  'false', 'null', 'try', 'catch', 'finally', 'throw', 'import', 'package', 'using', 'namespace', 'enum', 'interface',
  'extends', 'implements', 'this', 'super', 'default', 'virtual', 'override', 'fn', 'let', 'mut', 'impl', 'pub', 'use',
  'mod', 'match', 'func', 'go', 'defer', 'type', 'var', 'string', 'nil', 'self', 'async', 'await', 'yield']
const JS = ['const', 'let', 'var', 'function', 'return', 'if', 'else', 'for', 'while', 'do', 'switch', 'case', 'break',
  'continue', 'new', 'class', 'extends', 'import', 'from', 'export', 'default', 'try', 'catch', 'finally', 'throw',
  'async', 'await', 'yield', 'typeof', 'instanceof', 'in', 'of', 'this', 'super', 'null', 'undefined', 'true', 'false',
  'type', 'interface', 'enum', 'as', 'implements', 'public', 'private', 'protected', 'readonly', 'static', 'void', 'delete']
const PY = ['def', 'class', 'return', 'if', 'elif', 'else', 'for', 'while', 'in', 'not', 'and', 'or', 'is', 'import', 'from',
  'as', 'with', 'try', 'except', 'finally', 'raise', 'pass', 'break', 'continue', 'lambda', 'yield', 'global', 'nonlocal',
  'None', 'True', 'False', 'async', 'await', 'self', 'assert', 'del', 'match', 'case']
const SH = ['if', 'then', 'else', 'elif', 'fi', 'for', 'in', 'do', 'done', 'while', 'case', 'esac', 'function', 'return',
  'echo', 'export', 'local', 'param', 'foreach', 'switch', 'begin', 'process', 'end', 'try', 'catch', 'finally', 'throw']
const SQL = ['select', 'from', 'where', 'and', 'or', 'not', 'insert', 'into', 'values', 'update', 'set', 'delete', 'create',
  'table', 'drop', 'alter', 'join', 'left', 'right', 'inner', 'outer', 'on', 'group', 'by', 'order', 'having', 'limit',
  'as', 'distinct', 'null', 'is', 'in', 'like', 'primary', 'key', 'index', 'union', 'case', 'when', 'then', 'else', 'end']

const LANGS: Record<string, Lang> = {
  js: { kw: JS, line: ['//'], block: [['/*', '*/']], str: ['"', "'", '`'] },
  py: { kw: PY, line: ['#'], str: ['"""', "'''", '"', "'"] },
  c: { kw: C_LIKE, line: ['//'], block: [['/*', '*/']], str: ['"', "'", '`'] },
  sh: { kw: SH, line: ['#'], block: [['<#', '#>']], str: ['"', "'"] },
  sql: { kw: SQL, line: ['--'], block: [['/*', '*/']], str: ["'", '"'] },
  css: { kw: [], block: [['/*', '*/']], str: ['"', "'"], css: true },
  html: { kw: [], html: true },
  json: { kw: ['true', 'false', 'null'], str: ['"'] },
  yaml: { kw: ['true', 'false', 'null', 'yes', 'no'], line: ['#'], str: ['"', "'"] },
  ini: { kw: ['true', 'false'], line: [';', '#'], str: ['"'] },
}
const EXT: Record<string, string> = {
  js: 'js', jsx: 'js', ts: 'js', tsx: 'js', mjs: 'js', cjs: 'js', javascript: 'js', typescript: 'js',
  py: 'py', pyw: 'py', python: 'py', c: 'c', h: 'c', cpp: 'c', cc: 'c', hpp: 'c', cs: 'c', java: 'c', kt: 'c', go: 'c',
  rs: 'c', rust: 'c', swift: 'c', dart: 'c', php: 'c', csharp: 'c', 'c#': 'c', 'c++': 'c',
  sh: 'sh', bash: 'sh', zsh: 'sh', ps1: 'sh', psm1: 'sh', powershell: 'sh', bat: 'sh', cmd: 'sh', shell: 'sh',
  sql: 'sql', css: 'css', scss: 'css', less: 'css', html: 'html', htm: 'html', xml: 'html', svg: 'html', vue: 'html',
  json: 'json', jsonc: 'js', yml: 'yaml', yaml: 'yaml', toml: 'ini', ini: 'ini', cfg: 'ini', env: 'ini',
}

/** The language for a file name ("app.tsx") or a code-fence label ("python"); "" when unknown. */
export const langOf = (nameOrLabel: string) => {
  const s = (nameOrLabel || '').toLowerCase().trim()
  return EXT[s] || EXT[s.split('.').pop() || ''] || ''
}

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
const span = (cls: string, s: string) => `<span class="${cls}">${esc(s)}</span>`
export const MAX_HIGHLIGHT = 200_000

export function highlight(code: string, lang: string): string {
  const L = LANGS[lang]
  if (!L || code.length > MAX_HIGHLIGHT) return esc(code)
  if (L.html) return highlightHtml(code)
  const kw = new Set(lang === 'sql' ? L.kw : L.kw)
  const ci = lang === 'sql' || lang === 'sh'
  let out = '', i = 0
  const n = code.length
  while (i < n) {
    const rest = (k: string) => code.startsWith(k, i)
    const lc = L.line?.find(rest)
    if (lc && !(lang === 'sh' && lc === '#' && code[i - 1] === '<')) {
      const e = code.indexOf('\n', i); const j = e < 0 ? n : e
      out += span('hl-c', code.slice(i, j)); i = j; continue
    }
    const bc = L.block?.find(([a]) => rest(a))
    if (bc) {
      const e = code.indexOf(bc[1], i + bc[0].length); const j = e < 0 ? n : e + bc[1].length
      out += span('hl-c', code.slice(i, j)); i = j; continue
    }
    const q = L.str?.find(rest)
    if (q) {
      let j = i + q.length
      while (j < n && !code.startsWith(q, j)) { if (code[j] === '\\') j++; if (q.length === 1 && q !== '`' && code[j] === '\n') break; j++ }
      j = Math.min(n, j + (code.startsWith(q, j) ? q.length : 0))
      const s = code.slice(i, j)
      out += span(lang === 'json' && /^\s*:/.test(code.slice(j, j + 3)) ? 'hl-p' : 'hl-s', s); i = j; continue
    }
    const ch = code[i]
    if (/[0-9]/.test(ch) && !/[\w$]/.test(code[i - 1] || '')) {
      const m = /^(0x[\da-f]+|\d[\d_]*(\.\d+)?(e[+-]?\d+)?)[a-z]*/i.exec(code.slice(i, i + 40))
      if (m) { out += span('hl-n', m[0]); i += m[0].length; continue }
    }
    if (/[A-Za-z_$@\-]/.test(ch) && !/[\w$]/.test(code[i - 1] || '')) {
      const m = (L.css ? /^[-\w@]+/ : /^[A-Za-z_$@][\w$]*/).exec(code.slice(i, i + 80))
      if (m) {
        const w = m[0], after = code.slice(i + w.length).match(/^\s*(.)/)?.[1]
        if (L.css) out += after === ':' && !code.slice(i).match(/^[-\w]+:[\w-]*\s*\{/) ? span('hl-p', w) : w.startsWith('@') ? span('hl-k', w) : esc(w)
        else if (kw.has(ci ? w.toLowerCase() : w)) out += span('hl-k', w)
        else if (after === '(') out += span('hl-f', w)
        else if (w.startsWith('@')) out += span('hl-a', w)
        else out += esc(w)
        i += w.length; continue
      }
    }
    out += esc(ch); i++
  }
  return out
}

function highlightHtml(code: string): string {
  return code.replace(/<!--[\s\S]*?-->|<\/?[\w:-]+(?:\s+[^<>]*?)?\/?>|[^<]+|</g, (m) => {
    if (m.startsWith('<!--')) return span('hl-c', m)
    if (!m.startsWith('<') || m === '<') return esc(m)
    return m.replace(/^(<\/?)([\w:-]+)|([\w:-]+)(=)("[^"]*"|'[^']*')|(\/?>)$/g, (_t, open, name, an, eq, av, close) =>
      open ? esc(open) + span('hl-t', name) : an ? span('hl-a', an) + eq + span('hl-s', av) : close ? esc(close) : esc(_t))
  })
}
