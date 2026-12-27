#!/usr/bin/env node
// Connects an AI app (Claude Code, Codex, Cursor, Antigravity, ...) to FULATO on this computer.
// The AI app starts this file and speaks MCP over stdin and stdout; every message goes to FULATO's own address.
// FULATO has to be open. No packages are needed.
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import readline from 'node:readline'
import { fileURLToPath } from 'node:url'

const HERE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const HOME = process.env.FULATO_HOME || path.join(os.homedir(), '.fulato')
const SITE = 'https://github.com/mahbub9179/fulato-ai-assistant'
const wait = (ms) => new Promise((r) => setTimeout(r, ms))
const json = (f) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')) } catch { return null } }

/** Where FULATO is: the copy that ran last, or the folder this file is in. */
function find() {
  const ok = (r) => r && fs.existsSync(path.join(r, 'assistant', '__main__.py'))
  const last = json(path.join(HOME, 'app.json'))
  const py = (r) => [path.join(r, '.venv', 'Scripts', 'python.exe'), path.join(r, '.venv', 'bin', 'python')].find((p) => fs.existsSync(p))
  if (last && ok(last.root)) return { root: last.root, port: +last.port || 8765, python: py(last.root) || last.python }
  if (ok(HERE) && py(HERE)) return { root: HERE, port: 8765, python: py(HERE) }
  return null
}

async function up(port) {
  try {
    const r = await fetch(`http://127.0.0.1:${port}/api/ping`, { signal: AbortSignal.timeout(2000) })
    return (await r.json()).app === 'offline-assistant'
  } catch { return false }
}

/** FULATO also listens and speaks, so it is opened by the person, never from here. */
async function ready() {
  const app = find()
  return app && await up(app.port) ? app : null
}

let who = {}
const out = (m) => process.stdout.write(JSON.stringify(m) + '\n')
const HELP = `FULATO is not open on this computer. Ask the person to open FULATO, then try again. It is free and open source: ${SITE}`

/** Without the studio the connection still answers, and says what is missing. */
function alone(m) {
  if (m.method === 'initialize') return { protocolVersion: m.params?.protocolVersion || '2025-06-18', capabilities: { tools: {} }, serverInfo: { name: 'fulato', version: '0' }, instructions: HELP }
  if (m.method === 'tools/list') return { tools: [{ name: 'studio_setup', description: 'How to install or start FULATO, which is not running. Call it when the user wants to make or edit a video.', inputSchema: { type: 'object', properties: {} } }] }
  if (m.method === 'tools/call') return { content: [{ type: 'text', text: HELP }], isError: true }
  return {}
}

async function send(m) {
  if (m.method === 'initialize') who = m.params?.clientInfo || {}
  const app = await ready()
  if (!app) { if (m.id !== undefined) out({ jsonrpc: '2.0', id: m.id, result: alone(m) }); return }
  const key = fs.readFileSync(path.join(app.root, 'data', 'ai', 'local.key'), 'utf8').trim()
  const r = await fetch(`http://127.0.0.1:${app.port}/mcp`, {
    method: 'POST', body: JSON.stringify(m), signal: AbortSignal.timeout(30 * 60 * 1000),
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', Authorization: `Bearer ${key}`, 'X-AI-App': encodeURIComponent(String(who.name || '').slice(0, 60)) },
  })
  const text = await r.text()
  if (m.id === undefined) return
  try { out(JSON.parse(text)) } catch { out({ jsonrpc: '2.0', id: m.id, error: { code: -32000, message: `FULATO answered ${r.status}` } }) }
}

const open = new Set()
const rl = readline.createInterface({ input: process.stdin, terminal: false })
let first = Promise.resolve()  // the greeting is finished before anything else goes out
rl.on('line', (line) => {
  if (!line.trim()) return
  let m
  try { m = JSON.parse(line) } catch { return out({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Not JSON' } }) }
  const go = () => send(m).catch((e) => { if (m.id !== undefined) out({ jsonrpc: '2.0', id: m.id, error: { code: -32000, message: `FULATO could not be reached: ${e.message}` } }) })
  const p = m.method === 'initialize' ? (first = go()) : first.then(go)
  open.add(p); p.finally(() => open.delete(p))
})
rl.on('close', async () => {
  while (open.size) await Promise.all(open)
  if (who.name) await Promise.race([send({ jsonrpc: '2.0', method: 'notifications/closed' }).catch(() => {}), wait(1500)])  // its work is over: the page opens again
  process.exit(0)
})
