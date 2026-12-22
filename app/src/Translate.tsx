import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowLeftRight,
  Camera,
  Check,
  CheckCircle2,
  ChevronDown,
  ClipboardPaste,
  Copy,
  Download,
  History as HistoryIcon,
  Image as ImageIcon,
  Loader2,
  Mic,
  Package,
  Search,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  Type,
  Volume2,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react'
import { api, isStandaloneConn, post, toast, useStore } from './api'
import { Logo } from './brand'
import { DETECT_LANG, LANGUAGES, langByCode, searchLanguages, type Language } from './languages'
import { ModelPicker, chatModel } from './ModelPicker'
import { micProblem } from './deviceVoice'
import { useTranslate, openTranslate } from './overlays'
import { speakable } from './voice'

export { useTranslate, openTranslate }

function LangBadge({ code }: { code: string }) {
  const c = (code || 'auto').toLowerCase()
  if (c === 'bn') {
    return (
      <svg viewBox="0 0 24 16" className="w-5 h-3.5 rounded-[3px] shrink-0 ring-1 ring-black/10" aria-hidden="true">
        <rect width="24" height="16" fill="#006A4E" />
        <circle cx="10.5" cy="8" r="4.5" fill="#F42A41" />
      </svg>
    )
  }
  if (c === 'en') {
    return (
      <svg viewBox="0 0 24 16" className="w-5 h-3.5 rounded-[3px] shrink-0 ring-1 ring-black/10" aria-hidden="true">
        <rect width="24" height="16" fill="#FFFFFF" />
        <rect width="24" height="2.4" y="0" fill="#B22234" />
        <rect width="24" height="2.4" y="4.5" fill="#B22234" />
        <rect width="24" height="2.4" y="9" fill="#B22234" />
        <rect width="24" height="2.5" y="13.5" fill="#B22234" />
        <rect width="11" height="9" fill="#3C3B6E" />
      </svg>
    )
  }
  return (
    <span className="px-1.5 py-0.5 rounded bg-[var(--surface-2)] border border-[var(--border-1)] text-[10px] font-semibold uppercase tracking-wide text-[var(--text-3)] shrink-0">
      {c === 'auto' ? 'AUTO' : c.slice(0, 3)}
    </span>
  )
}

type ModeTab = 'text' | 'voice' | 'camera'

type Prefs = {
  source: string
  target: string
  recent: string[]
}

type HistoryEntry = {
  id: string
  source: string
  target: string
  detected?: string
  original: string
  translation: string
  mode: 'online' | 'offline'
  model: string
  kind: ModeTab
  at: number
}

type PackItem = {
  id: string
  name: string
  size_bytes: number
  sha256: string
  license: string
  installed: boolean
  downloading: boolean
  done_bytes: number
  total_bytes: number
  error: string
}

type PacksState = {
  ocr_engine: { installed: boolean; path: string; winget: boolean }
  argos_runtime: { ready: boolean }
  ocr: PackItem[]
  translate: PackItem[]
  standalone?: boolean
}

const fmtMb = (b: number) => `${(b / (1024 * 1024)).toFixed(b < 5 * 1024 * 1024 ? 1 : 0)} MB`

const DEFAULT_PREFS: Prefs = {
  source: 'auto',
  target: 'bn',
  recent: ['bn', 'en', 'ar', 'hi', 'es', 'fr'],
}

const prefsKey = (uid?: string) => `fulato.translate.prefs.v1.${uid || 'default'}`
const historyKey = (uid?: string) => `fulato.translate.history.v1.${uid || 'default'}`

function loadLocalPrefs(uid?: string): Prefs {
  try {
    const raw = JSON.parse(localStorage.getItem(prefsKey(uid)) || 'null')
    if (raw && typeof raw === 'object') {
      return {
        source: typeof raw.source === 'string' && raw.source ? raw.source : DEFAULT_PREFS.source,
        target: typeof raw.target === 'string' && raw.target && raw.target !== 'auto' ? raw.target : DEFAULT_PREFS.target,
        recent: Array.isArray(raw.recent) && raw.recent.length ? raw.recent.slice(0, 8) : DEFAULT_PREFS.recent,
      }
    }
  } catch {}
  return { ...DEFAULT_PREFS }
}

function saveLocalPrefs(uid: string | undefined, prefs: Prefs) {
  try {
    localStorage.setItem(prefsKey(uid), JSON.stringify(prefs))
  } catch {}
}

function loadHistory(uid?: string): HistoryEntry[] {
  try {
    const raw = JSON.parse(localStorage.getItem(historyKey(uid)) || '[]')
    return Array.isArray(raw) ? raw.slice(0, 50) : []
  } catch {
    return []
  }
}

function saveHistory(uid: string | undefined, items: HistoryEntry[]) {
  try {
    localStorage.setItem(historyKey(uid), JSON.stringify(items.slice(0, 50)))
  } catch {}
}

function shortModelName(model: string): string {
  if (!model) return 'Auto'
  return model.replace(/^api:[^/]+\//, '').replace(/^local:/, '').replace(/:(cloud|latest)$/, '')
}

function formatTime(ts: number): string {
  try {
    return new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
}

export function Translate() {
  const open = useTranslate((s) => s.open)
  const user = useStore((s) => s.user)
  const conn = useStore((s) => s.conn)
  const uid = user?.id || 'default'

  const [tab, setTab] = useState<ModeTab>('text')
  const [prefs, setPrefs] = useState<Prefs>(() => loadLocalPrefs(uid))
  const [sourceText, setSourceText] = useState('')
  const [resultText, setResultText] = useState('')
  const [detectedCode, setDetectedCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [lastMeta, setLastMeta] = useState<{ mode: 'online' | 'offline'; model: string; ms: number; ocr?: string } | null>(null)
  const [serverOnline, setServerOnline] = useState<boolean>(typeof navigator !== 'undefined' ? navigator.onLine : true)
  const [copied, setCopied] = useState<'src' | 'res' | ''>('')
  const [historyOpen, setHistoryOpen] = useState(false)
  const [history, setHistory] = useState<HistoryEntry[]>(() => loadHistory(uid))
  const [langModal, setLangModal] = useState<'source' | 'target' | null>(null)
  const [langQuery, setLangQuery] = useState('')
  const [swapping, setSwapping] = useState(false)
  const [packsOpen, setPacksOpen] = useState(false)
  const [packsTab, setPacksTab] = useState<'translate' | 'ocr'>('translate')
  const [packsState, setPacksState] = useState<PacksState | null>(null)
  const [installingEngine, setInstallingEngine] = useState(false)
  const isAdmin = user?.role === 'admin'

  // Voice recording state
  const [listeningMic, setListeningMic] = useState(false)
  const [transcribingMic, setTranscribingMic] = useState(false)
  const [speakingState, setSpeakingState] = useState<'' | 'loading' | 'playing'>('')
  const mediaRecRef = useRef<MediaRecorder | null>(null)
  const speechRecRef = useRef<any>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)

  // Camera / image state
  const [imgPreview, setImgPreview] = useState('')
  const [imgOriginal, setImgOriginal] = useState('')
  const cameraInputRef = useRef<HTMLInputElement>(null)
  const galleryInputRef = useRef<HTMLInputElement>(null)
  const searchInputRef = useRef<HTMLInputElement>(null)

  // Reload per-account prefs and history when user switches or page opens
  useEffect(() => {
    setPrefs(loadLocalPrefs(uid))
    setHistory(loadHistory(uid))
  }, [uid])

  useEffect(() => {
    if (!open) return
    let cancelled = false
    api<{ source?: string; target?: string; recent?: string[]; online?: boolean }>('/api/translate/prefs')
      .then((res) => {
        if (cancelled) return
        if (typeof res.online === 'boolean') setServerOnline(res.online)
        setPrefs((cur) => {
          const next: Prefs = {
            source: res.source || cur.source,
            target: res.target && res.target !== 'auto' ? res.target : cur.target,
            recent: Array.isArray(res.recent) && res.recent.length ? res.recent : cur.recent,
          }
          saveLocalPrefs(uid, next)
          return next
        })
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [open, uid])

  useEffect(() => {
    if (langModal) {
      setLangQuery('')
      setTimeout(() => searchInputRef.current?.focus(), 60)
    }
  }, [langModal])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (packsOpen) { setPacksOpen(false); return }
      if (langModal) { setLangModal(null); return }
      if (historyOpen) { setHistoryOpen(false); return }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, packsOpen, langModal, historyOpen])

  // Stop active audio or microphone cleanly if panel closes
  useEffect(() => {
    if (open) return
    try { mediaRecRef.current?.stop() } catch {}
    try { speechRecRef.current?.stop() } catch {}
    try { audioRef.current?.pause() } catch {}
    try { window.speechSynthesis?.cancel() } catch {}
    setListeningMic(false)
    setSpeakingState('')
  }, [open])

  const loadPacks = async () => {
    try {
      const res = await api<PacksState>('/api/translate/packs')
      setPacksState(res)
    } catch {}
  }

  useEffect(() => {
    if (!packsOpen) return
    void loadPacks()
  }, [packsOpen])

  const anyPackDownloading = Boolean(
    packsState && [...packsState.ocr, ...packsState.translate].some((p) => p.downloading),
  )

  useEffect(() => {
    if (!packsOpen || !anyPackDownloading) return
    const tm = window.setInterval(() => {
      void loadPacks()
    }, 1000)
    return () => clearInterval(tm)
  }, [packsOpen, anyPackDownloading])

  if (!open) return null

  const srcLang: Language = (prefs.source === 'auto' ? DETECT_LANG : langByCode(prefs.source)) || DETECT_LANG
  const tgtLang: Language = langByCode(prefs.target) || LANGUAGES[1] // Bengali fallback if unknown

  const persistPrefs = (next: Prefs) => {
    setPrefs(next)
    saveLocalPrefs(uid, next)
    post('/api/translate/prefs', next).catch(() => {})
  }

  const pickLanguage = (side: 'source' | 'target', code: string) => {
    const cleanRecent = (extra?: string) => {
      const list = [...(extra && extra !== 'auto' ? [extra] : []), ...prefs.recent]
      return list.filter((c, i) => c && c !== 'auto' && list.indexOf(c) === i).slice(0, 8)
    }
    if (side === 'source') {
      if (code === prefs.target) {
        // Smart swap when picking target as source
        const nextSrc = code
        const nextTgt = prefs.source !== 'auto' ? prefs.source : 'en'
        persistPrefs({ source: nextSrc, target: nextTgt, recent: cleanRecent(nextSrc) })
      } else {
        persistPrefs({ ...prefs, source: code, recent: cleanRecent(code) })
      }
    } else {
      if (code === 'auto') return
      if (code === prefs.source) {
        const nextTgt = code
        const nextSrc = prefs.target
        persistPrefs({ source: nextSrc, target: nextTgt, recent: cleanRecent(nextTgt) })
      } else {
        persistPrefs({ ...prefs, target: code, recent: cleanRecent(code) })
      }
    }
    setLangModal(null)
  }

  const canSwap = prefs.source !== 'auto' || Boolean(detectedCode)
  const swapLanguages = () => {
    const nextTgt = prefs.source !== 'auto' ? prefs.source : detectedCode
    if (!nextTgt || nextTgt === 'auto') {
      toast('Select a source language first to swap.', false)
      return
    }
    setSwapping(true)
    setTimeout(() => setSwapping(false), 180)
    const nextSrc = prefs.target
    const recent = [nextSrc, nextTgt, ...prefs.recent]
      .filter((c, i, a) => c && c !== 'auto' && a.indexOf(c) === i)
      .slice(0, 8)
    persistPrefs({ source: nextSrc, target: nextTgt, recent })
    if (resultText) {
      const prevSrc = sourceText
      setSourceText(resultText)
      setResultText(prevSrc)
      setDetectedCode('')
    }
  }

  const pushHistory = (entry: Omit<HistoryEntry, 'id' | 'at'>) => {
    const item: HistoryEntry = {
      ...entry,
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      at: Date.now(),
    }
    setHistory((prev) => {
      const next = [item, ...prev].slice(0, 50)
      saveHistory(uid, next)
      return next
    })
  }

  const removeHistoryItem = (id: string) => {
    setHistory((prev) => {
      const next = prev.filter((x) => x.id !== id)
      saveHistory(uid, next)
      return next
    })
  }

  const clearAllHistory = () => {
    setHistory([])
    saveHistory(uid, [])
  }

  const runTranslateText = async (overrideText?: string, kind: ModeTab = tab) => {
    const txt = (overrideText ?? sourceText).trim()
    if (!txt) {
      setErr('Enter text to translate.')
      return
    }
    setBusy(true)
    setErr('')
    try {
      const res = (await post('/api/translate', {
        text: txt,
        source: prefs.source,
        target: prefs.target,
        source_name: srcLang.name,
        target_name: tgtLang.name,
        model: chatModel(),
      })) as {
        translation: string
        detected?: string
        mode?: 'online' | 'offline'
        model?: string
        ms?: number
      }
      const translated = String(res.translation || '').trim()
      const mode: 'online' | 'offline' = res.mode === 'offline' ? 'offline' : 'online'
      const usedModel = String(res.model || chatModel())
      setResultText(translated)
      setDetectedCode(res.detected || '')
      setLastMeta({ mode, model: usedModel, ms: Number(res.ms || 0) })
      pushHistory({
        source: prefs.source === 'auto' ? (res.detected || 'auto') : prefs.source,
        target: prefs.target,
        detected: res.detected,
        original: txt,
        translation: translated,
        mode,
        model: usedModel,
        kind,
      })
    } catch (e: any) {
      setErr(String(e?.message || e))
    } finally {
      setBusy(false)
    }
  }

  const copyValue = async (val: string, which: 'src' | 'res') => {
    if (!val) return
    try {
      await navigator.clipboard.writeText(val)
      setCopied(which)
      setTimeout(() => setCopied(''), 1400)
    } catch {
      toast('Copy failed on this device.', false)
    }
  }

  const pasteIntoSource = async () => {
    try {
      const txt = await navigator.clipboard.readText()
      if (!txt) {
        toast('Clipboard is empty.', false)
        return
      }
      setSourceText(txt)
      setErr('')
    } catch {
      toast('Clipboard paste is blocked by the browser. Use long-press or Ctrl+V.', false)
    }
  }

  const clearAllText = () => {
    setSourceText('')
    setResultText('')
    setDetectedCode('')
    setErr('')
    setLastMeta(null)
  }

  // Phase 2: Speech-to-text (Whisper / backend on PC, Web Speech API standalone/fallback)
  const toggleMic = async (autoTranslateAfter = true) => {
    if (listeningMic) {
      try { mediaRecRef.current?.stop() } catch {}
      try { speechRecRef.current?.stop() } catch {}
      setListeningMic(false)
      return
    }
    setErr('')
    const standalone = isStandaloneConn(conn)
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition

    const startWebSpeech = () => {
      if (!SR) {
        toast('Speech recognition is not supported on this device.', false)
        return
      }
      const rec = new SR()
      rec.lang = prefs.source === 'auto' ? (navigator.language || 'en-US') : srcLang.bcp47
      rec.interimResults = false
      rec.maxAlternatives = 1
      let finalText = ''
      rec.onresult = (ev: any) => {
        const t = ev?.results?.[0]?.[0]?.transcript || ''
        if (t) finalText = t
      }
      rec.onerror = (ev: any) => {
        setListeningMic(false)
        if (ev?.error && ev.error !== 'aborted') {
          toast(ev.error === 'no-speech' ? 'Nothing was heard. Try again.' : micProblem(ev.error), false)
        }
      }
      rec.onend = () => {
        setListeningMic(false)
        speechRecRef.current = null
        if (finalText.trim()) {
          setSourceText(finalText.trim())
          if (autoTranslateAfter) void runTranslateText(finalText.trim(), 'voice')
        }
      }
      speechRecRef.current = rec
      setListeningMic(true)
      rec.start()
    }

    if (standalone || !navigator.mediaDevices?.getUserMedia) {
      startWebSpeech()
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      const rec = new MediaRecorder(stream)
      const chunks: Blob[] = []
      rec.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data) }
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop())
        mediaRecRef.current = null
        setListeningMic(false)
        if (!chunks.length) return
        setTranscribingMic(true)
        try {
          const mime = rec.mimeType || 'audio/webm'
          const ext = mime.includes('mp4') ? 'mp4' : mime.includes('ogg') ? 'ogg' : 'webm'
          const fd = new FormData()
          fd.append('file', new Blob(chunks, { type: mime }), `translate.${ext}`)
          const res = await api<{ text?: string; error?: string }>('/api/transcribe', { method: 'POST', body: fd })
          const heard = String(res.text || '').trim()
          if (!heard) {
            toast(res.error || 'Could not hear clearly. Try speaking closer to the mic.', false)
            return
          }
          setSourceText(heard)
          if (autoTranslateAfter) await runTranslateText(heard, 'voice')
        } catch (e: any) {
          toast(String(e?.message || e), false)
        } finally {
          setTranscribingMic(false)
        }
      }
      mediaRecRef.current = rec
      setListeningMic(true)
      rec.start()
    } catch {
      if (SR) startWebSpeech()
      else toast('Microphone permission was denied or unavailable.', false)
    }
  }

  // Phase 2: Listen aloud (backend /api/ws/speak or Web speechSynthesis with honest missing-voice message)
  const speakResult = async (textToRead: string, langSpec: Language) => {
    const clean = speakable(textToRead)
    if (!clean) return
    if (speakingState === 'playing') {
      try { audioRef.current?.pause() } catch {}
      try { window.speechSynthesis?.cancel() } catch {}
      setSpeakingState('')
      return
    }
    if (speakingState === 'loading') return

    const speakBrowser = () => {
      const synth = typeof window !== 'undefined' ? window.speechSynthesis : null
      if (!synth || typeof SpeechSynthesisUtterance === 'undefined') {
        toast(`No voice is available for ${langSpec.name} on this device.`, false)
        return
      }
      const voices = synth.getVoices ? synth.getVoices() : []
      const prefix = langSpec.code.split('-')[0].toLowerCase()
      const match = voices.find((v) => v.lang.toLowerCase().startsWith(prefix))
      if (voices.length > 0 && !match) {
        toast(`No voice is available for ${langSpec.name} on this device.`, false)
        return
      }
      try {
        synth.cancel()
        const u = new SpeechSynthesisUtterance(clean)
        u.lang = langSpec.bcp47
        if (match) u.voice = match
        u.onend = () => setSpeakingState('')
        u.onerror = () => {
          setSpeakingState('')
          toast(`No voice is available for ${langSpec.name} on this device.`, false)
        }
        setSpeakingState('playing')
        synth.speak(u)
      } catch {
        setSpeakingState('')
        toast(`No voice is available for ${langSpec.name} on this device.`, false)
      }
    }

    if (isStandaloneConn(conn)) {
      speakBrowser()
      return
    }
    setSpeakingState('loading')
    try {
      const r = (await post('/api/ws/speak', { text: clean })) as { audio?: string }
      if (!r?.audio) {
        setSpeakingState('')
        speakBrowser()
        return
      }
      const a = new Audio('data:audio/wav;base64,' + r.audio)
      audioRef.current = a
      a.onended = a.onpause = () => setSpeakingState('')
      await a.play()
      setSpeakingState('playing')
    } catch {
      setSpeakingState('')
      speakBrowser()
    }
  }

  // Phase 3: Camera / Photo image OCR + translation
  const handleImageFile = async (file: File | null | undefined) => {
    if (!file) return
    setErr('')
    setImgOriginal('')
    setResultText('')
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result || ''))
      reader.onerror = () => reject(new Error('Could not read the selected image.'))
      reader.readAsDataURL(file)
    }).catch((e) => {
      setErr(String(e?.message || e))
      return ''
    })
    if (!dataUrl) return
    setImgPreview(dataUrl)
    await translateCurrentImage(dataUrl)
  }

  const translateCurrentImage = async (dataUrl: string) => {
    if (!dataUrl) return
    setBusy(true)
    setErr('')
    try {
      const res = (await post('/api/translate/image', {
        image: dataUrl,
        source: prefs.source,
        target: prefs.target,
        source_name: srcLang.name,
        target_name: tgtLang.name,
        model: chatModel(),
      })) as {
        original: string
        translation: string
        detected?: string
        mode?: 'online' | 'offline'
        model?: string
        ocr_engine?: string
        ms?: number
      }
      const extracted = String(res.original || '').trim()
      const translated = String(res.translation || '').trim()
      const mode: 'online' | 'offline' = res.mode === 'offline' ? 'offline' : 'online'
      const usedModel = String(res.model || chatModel())
      setImgOriginal(extracted)
      setResultText(translated)
      setDetectedCode(res.detected || '')
      setLastMeta({ mode, model: usedModel, ms: Number(res.ms || 0), ocr: res.ocr_engine })
      pushHistory({
        source: prefs.source === 'auto' ? (res.detected || 'auto') : prefs.source,
        target: prefs.target,
        detected: res.detected,
        original: extracted || '[Image]',
        translation: translated,
        mode,
        model: usedModel,
        kind: 'camera',
      })
    } catch (e: any) {
      setErr(String(e?.message || e))
    } finally {
      setBusy(false)
    }
  }

  const detectedLangObj = detectedCode ? langByCode(detectedCode) : undefined
  const activeMode: 'online' | 'offline' = lastMeta?.mode || (serverOnline ? 'online' : 'offline')
  const modeLabel = activeMode === 'online' ? 'Online' : 'Offline'
  const filteredLangs = searchLanguages(langQuery, false)
  const recentLangs = prefs.recent
    .map((c) => langByCode(c))
    .filter((l): l is Language => Boolean(l && l.code !== 'auto'))
    .filter(
      (l) =>
        !langQuery.trim() ||
        l.name.toLowerCase().includes(langQuery.trim().toLowerCase()) ||
        l.native.toLowerCase().includes(langQuery.trim().toLowerCase()) ||
        l.code.toLowerCase().includes(langQuery.trim().toLowerCase()),
    )

  return (
    <div className="tr-shell fixed inset-0 z-50 flex flex-col overflow-hidden select-none">
      {/* ── Top Bar ── */}
      <header className="tr-topbar no-drag shrink-0 px-3 sm:px-6 py-2.5 pt-[max(10px,env(safe-area-inset-top))] flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={() => useTranslate.setState({ open: false })}
            className="tr-chip-btn h-9 w-9 md:w-auto md:px-3 rounded-xl flex items-center justify-center gap-1.5 shrink-0"
            aria-label="Back"
          >
            <ArrowLeft size={16} strokeWidth={1.75} />
            <span className="hidden md:inline text-[13px] font-medium">Home</span>
          </button>
          <div className="flex items-center gap-2 min-w-0">
            <span className="shrink-0 md:hidden lg:block"><Logo size={24} /></span>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-[15px] sm:text-[16px] font-semibold tracking-tight truncate">FULATO Translate</span>
                <span
                  className={`hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium ${
                    activeMode === 'online' ? 'tr-badge-online' : 'tr-badge-offline'
                  }`}
                >
                  {activeMode === 'online' ? <Wifi size={11} /> : <WifiOff size={11} />}
                  {modeLabel}
                  {lastMeta?.model ? ` · ${shortModelName(lastMeta.model)}` : ''}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Desktop segmented tabs */}
        <div className="hidden md:flex items-center gap-1 p-1 rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)]">
          {([
            ['text', 'Text', Type],
            ['voice', 'Voice', Mic],
            ['camera', 'Camera', Camera],
          ] as const).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`tr-tab h-8 px-3.5 rounded-lg text-[13px] font-medium flex items-center gap-1.5 ${
                tab === id ? 'is-active' : ''
              }`}
            >
              <Icon size={14} strokeWidth={1.75} />
              <span>{label}</span>
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <div className="hidden sm:block">
            <ModelPicker compact placement="down" />
          </div>
          <button
            type="button"
            onClick={() => setPacksOpen(true)}
            className="tr-chip-btn h-9 px-2.5 sm:px-3 rounded-xl flex items-center gap-1.5 text-[13px] font-medium"
            aria-label="Offline packs"
          >
            <Package size={16} strokeWidth={1.7} />
            <span className="hidden md:inline">Offline packs</span>
          </button>
          <button
            type="button"
            onClick={() => setHistoryOpen(true)}
            className="tr-chip-btn h-9 px-2.5 sm:px-3 rounded-xl flex items-center gap-1.5 text-[13px] font-medium relative"
            aria-label="Translation history"
          >
            <HistoryIcon size={16} strokeWidth={1.7} />
            <span className="hidden md:inline">History</span>
            {history.length > 0 && (
              <span className="text-[11px] px-1.5 py-0.2 rounded-full bg-[var(--accent-soft)] text-[var(--accent-hi)] font-semibold">
                {history.length}
              </span>
            )}
          </button>
        </div>
      </header>

      {/* ── Main Content ── */}
      <main className="flex-1 min-h-0 overflow-y-auto scroll-thin px-3.5 sm:px-6 pt-4 pb-[calc(88px+env(safe-area-inset-bottom))] md:pb-8">
        <div className="max-w-[1160px] mx-auto flex flex-col gap-4">
          {/* Compact status strip on mobile */}
          <div className="flex sm:hidden items-center justify-between gap-2 px-0.5">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px] font-medium ${
                activeMode === 'online' ? 'tr-badge-online' : 'tr-badge-offline'
              }`}
            >
              {activeMode === 'online' ? <Wifi size={11} /> : <WifiOff size={11} />}
              {modeLabel}
              {lastMeta?.model ? ` · ${shortModelName(lastMeta.model)}` : ''}
            </span>
            <ModelPicker placement="down" />
          </div>

          {/* Language Selector Bar (Source <-> Target) */}
          <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setLangModal('source')}
              className="tr-lang-btn h-12 sm:h-12 px-3.5 sm:px-4 rounded-2xl flex items-center justify-between gap-2 min-w-0"
              aria-label={`Source language: ${srcLang.name}`}
            >
              <div className="min-w-0 text-left">
                <div className="text-[14px] sm:text-[15px] font-medium truncate">
                  {prefs.source === 'auto' && detectedLangObj ? `${detectedLangObj.name} (Detected)` : srcLang.name}
                </div>
                <div className="text-[11px] text-[var(--text-3)] truncate hidden sm:block">{srcLang.native}</div>
              </div>
              <ChevronDown size={15} className="text-[var(--text-3)] shrink-0" />
            </button>

            <button
              type="button"
              onClick={swapLanguages}
              disabled={!canSwap}
              title={canSwap ? 'Swap languages' : 'Select a source language to swap'}
              aria-label="Swap languages"
              className={`tr-swap-btn h-10 w-10 rounded-full grid place-items-center shrink-0 ${
                !canSwap ? 'opacity-45 cursor-not-allowed' : ''
              }`}
            >
              <ArrowLeftRight
                size={16}
                strokeWidth={1.75}
                className={`transition-transform duration-200 ${swapping ? 'rotate-180' : ''}`}
              />
            </button>

            <button
              type="button"
              onClick={() => setLangModal('target')}
              className="tr-lang-btn h-12 sm:h-12 px-3.5 sm:px-4 rounded-2xl flex items-center justify-between gap-2 min-w-0"
              aria-label={`Target language: ${tgtLang.name}`}
            >
              <div className="min-w-0 text-left">
                <div className="text-[14px] sm:text-[15px] font-medium truncate">{tgtLang.name}</div>
                <div className="text-[11px] text-[var(--text-3)] truncate hidden sm:block">{tgtLang.native}</div>
              </div>
              <ChevronDown size={15} className="text-[var(--text-3)] shrink-0" />
            </button>
          </div>

          {/* ── TEXT MODE ── */}
          {tab === 'text' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-stretch">
              {/* Source panel */}
              <section className="tr-card flex flex-col min-h-[240px] sm:min-h-[340px] p-4 sm:p-5">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="text-[12.5px] font-medium text-[var(--text-3)]">
                    {prefs.source === 'auto'
                      ? detectedLangObj
                        ? `Detected: ${detectedLangObj.name}`
                        : 'Detect language'
                      : srcLang.name}
                  </span>
                  <div className="flex items-center gap-2">
                    {sourceText && (
                      <button
                        type="button"
                        onClick={clearAllText}
                        className="text-[12px] text-[var(--text-3)] hover:text-[var(--text-1)] px-2 py-0.5 rounded-lg"
                        aria-label="Clear source text"
                      >
                        Clear
                      </button>
                    )}
                    <LangBadge code={detectedLangObj?.code || prefs.source} />
                  </div>
                </div>

                <textarea
                  value={sourceText}
                  onChange={(e) => setSourceText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault()
                      void runTranslateText()
                    }
                  }}
                  dir={srcLang.rtl ? 'rtl' : 'ltr'}
                  placeholder="Translate anything"
                  aria-label="Text to translate"
                  className="bn w-full flex-1 bg-transparent resize-none outline-none text-[18px] sm:text-[19px] leading-relaxed placeholder:text-[var(--text-3)] min-h-[135px] sm:min-h-[195px]"
                />

                <div className="pt-3 mt-2 border-t border-[var(--border-1)] flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={pasteIntoSource}
                      className="tr-chip-btn h-9 px-3 rounded-xl flex items-center gap-1.5 text-[12.5px] font-medium"
                    >
                      <ClipboardPaste size={14} />
                      <span>Paste</span>
                    </button>
                    {sourceText && (
                      <button
                        type="button"
                        onClick={() => copyValue(sourceText, 'src')}
                        className="tr-chip-btn h-9 px-2.5 rounded-xl flex items-center gap-1 text-[12.5px]"
                        aria-label="Copy source text"
                      >
                        {copied === 'src' ? <Check size={14} className="text-emerald-400" /> : <Copy size={14} />}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => toggleMic(true)}
                      disabled={transcribingMic}
                      aria-label={listeningMic ? 'Stop voice input' : 'Speak to translate'}
                      className={`tr-chip-btn h-9 w-9 rounded-xl grid place-items-center ${
                        listeningMic ? '!bg-rose-500/20 !border-rose-400/50 !text-rose-400' : ''
                      }`}
                    >
                      {transcribingMic ? (
                        <Loader2 size={15} className="animate-spin" />
                      ) : listeningMic ? (
                        <Square size={13} />
                      ) : (
                        <Mic size={15} />
                      )}
                    </button>
                  </div>

                  <div className="flex items-center gap-2.5">
                    <span className="text-[11px] text-[var(--text-3)] tabular-nums">
                      {sourceText.length.toLocaleString()} / 12,000
                    </span>
                    <button
                      type="button"
                      disabled={busy || !sourceText.trim()}
                      onClick={() => void runTranslateText()}
                      className="tr-primary-btn h-9 px-4 rounded-xl text-[13.5px] font-semibold flex items-center gap-1.5"
                    >
                      {busy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
                      <span>{busy ? 'Translating…' : 'Translate'}</span>
                    </button>
                  </div>
                </div>
              </section>

              {/* Result panel */}
              <section className="tr-card-result flex flex-col min-h-[200px] sm:min-h-[340px] p-4 sm:p-5">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="text-[12.5px] font-medium text-[var(--text-3)]">
                    {tgtLang.name}
                    {detectedLangObj && prefs.source === 'auto' ? ` · from ${detectedLangObj.name}` : ''}
                  </span>
                  <div className="flex items-center gap-2">
                    {lastMeta && (
                      <span className="text-[11px] text-[var(--text-3)]">
                        {lastMeta.mode === 'online' ? 'Online' : 'Offline'} · {shortModelName(lastMeta.model)}
                        {lastMeta.ms ? ` · ${lastMeta.ms} ms` : ''}
                      </span>
                    )}
                    <LangBadge code={tgtLang.code} />
                  </div>
                </div>

                {err ? (
                  <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-[13px] text-rose-400 my-auto">
                    {err}
                  </div>
                ) : busy && !resultText ? (
                  <div className="flex-1 grid place-items-center text-[13.5px] text-[var(--text-3)] gap-2">
                    <div className="flex items-center gap-2">
                      <Loader2 size={16} className="animate-spin text-[var(--accent-hi)]" />
                      <span>Translating into {tgtLang.name}…</span>
                    </div>
                  </div>
                ) : resultText ? (
                  <div
                    dir={tgtLang.rtl ? 'rtl' : 'ltr'}
                    className="bn flex-1 text-[18px] sm:text-[19px] leading-relaxed whitespace-pre-wrap select-text break-words"
                  >
                    {resultText}
                  </div>
                ) : (
                  <div className="flex-1 flex flex-col justify-center items-start text-[14.5px] text-[var(--text-3)]">
                    <span>Translation appears here</span>
                    <span className="hidden md:inline text-[12px] mt-1 opacity-75">Tip: press Enter to translate · Shift+Enter for new line</span>
                  </div>
                )}

                <div className="pt-3 mt-2 border-t border-[var(--border-1)] flex items-center justify-between gap-2">
                  <span className="text-[11.5px] text-[var(--text-3)]">
                    {activeMode === 'online' ? '100+ languages via AI provider' : 'Local AI model on device'}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={!resultText}
                      onClick={() => void speakResult(resultText, tgtLang)}
                      className="tr-chip-btn h-9 px-3 rounded-xl flex items-center gap-1.5 text-[12.5px] font-medium disabled:opacity-40"
                    >
                      {speakingState === 'loading' ? (
                        <Loader2 size={14} className="animate-spin" />
                      ) : speakingState === 'playing' ? (
                        <Square size={12} />
                      ) : (
                        <Volume2 size={14} />
                      )}
                      <span>{speakingState === 'playing' ? 'Stop' : 'Listen'}</span>
                    </button>
                    <button
                      type="button"
                      disabled={!resultText}
                      onClick={() => copyValue(resultText, 'res')}
                      className="tr-chip-btn h-9 px-3 rounded-xl flex items-center gap-1.5 text-[12.5px] font-medium disabled:opacity-40"
                    >
                      {copied === 'res' ? <Check size={14} className="text-emerald-400" /> : <Copy size={14} />}
                      <span>{copied === 'res' ? 'Copied' : 'Copy'}</span>
                    </button>
                  </div>
                </div>
              </section>
            </div>
          )}

          {/* ── VOICE MODE (Phase 2) ── */}
          {tab === 'voice' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <section className="tr-card p-5 sm:p-6 flex flex-col items-center justify-center text-center min-h-[260px] gap-4">
                <div className="text-[13px] font-medium text-[var(--text-2)]">
                  Speak in <span className="text-[var(--text-1)] font-semibold">{srcLang.name}</span> to translate to{' '}
                  <span className="text-[var(--text-1)] font-semibold">{tgtLang.name}</span>
                </div>

                <button
                  type="button"
                  onClick={() => void toggleMic(true)}
                  disabled={transcribingMic || busy}
                  aria-label={listeningMic ? 'Stop speaking' : 'Start speaking'}
                  className={`w-20 h-20 rounded-full grid place-items-center transition-all ${
                    listeningMic
                      ? 'bg-rose-500 text-white ring-8 ring-rose-500/20 scale-105'
                      : 'tr-primary-btn shadow-lg'
                  }`}
                >
                  {transcribingMic || busy ? (
                    <Loader2 size={28} className="animate-spin" />
                  ) : listeningMic ? (
                    <Square size={24} />
                  ) : (
                    <Mic size={28} />
                  )}
                </button>

                <div className="text-[13px] text-[var(--text-3)]">
                  {listeningMic
                    ? 'Listening… tap to finish and translate'
                    : transcribingMic
                      ? 'Transcribing speech…'
                      : 'Tap the microphone and speak'}
                </div>

                {sourceText && (
                  <div className="w-full text-left rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 mt-1">
                    <div className="text-[11px] text-[var(--text-3)] mb-1">Transcript</div>
                    <div dir={srcLang.rtl ? 'rtl' : 'ltr'} className="bn text-[15px] select-text">
                      {sourceText}
                    </div>
                  </div>
                )}
              </section>

              <section className="tr-card-result p-5 flex flex-col min-h-[240px]">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[12px] font-medium text-[var(--text-3)]">{tgtLang.name} translation</span>
                  {lastMeta && (
                    <span className="text-[11px] text-[var(--text-3)]">
                      {lastMeta.mode === 'online' ? 'Online' : 'Offline'} · {shortModelName(lastMeta.model)}
                    </span>
                  )}
                </div>
                {err ? (
                  <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-[13px] text-rose-400 my-auto">
                    {err}
                  </div>
                ) : (
                  <div
                    dir={tgtLang.rtl ? 'rtl' : 'ltr'}
                    className="bn flex-1 text-[18px] leading-relaxed whitespace-pre-wrap select-text"
                  >
                    {resultText || <span className="text-[14px] text-[var(--text-3)]">Spoken translation will appear here</span>}
                  </div>
                )}
                <div className="pt-3 mt-3 border-t border-[var(--border-1)] flex justify-end gap-2">
                  <button
                    type="button"
                    disabled={!resultText}
                    onClick={() => void speakResult(resultText, tgtLang)}
                    className="tr-chip-btn h-9 px-3 rounded-xl flex items-center gap-1.5 text-[12.5px] font-medium disabled:opacity-40"
                  >
                    {speakingState === 'playing' ? <Square size={12} /> : <Volume2 size={14} />}
                    <span>{speakingState === 'playing' ? 'Stop' : 'Listen'}</span>
                  </button>
                  <button
                    type="button"
                    disabled={!resultText}
                    onClick={() => copyValue(resultText, 'res')}
                    className="tr-chip-btn h-9 px-3 rounded-xl flex items-center gap-1.5 text-[12.5px] font-medium disabled:opacity-40"
                  >
                    {copied === 'res' ? <Check size={14} className="text-emerald-400" /> : <Copy size={14} />}
                    <span>Copy</span>
                  </button>
                </div>
              </section>
            </div>
          )}

          {/* ── CAMERA / IMAGE MODE (Phase 3) ── */}
          {tab === 'camera' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <section className="tr-card p-4 sm:p-5 flex flex-col gap-3 min-h-[250px]">
                <input
                  ref={cameraInputRef}
                  type="file"
                  accept="image/*"
                  capture="environment"
                  className="hidden"
                  onChange={(e) => {
                    void handleImageFile(e.target.files?.[0])
                    e.currentTarget.value = ''
                  }}
                />
                <input
                  ref={galleryInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    void handleImageFile(e.target.files?.[0])
                    e.currentTarget.value = ''
                  }}
                />

                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    onClick={() => cameraInputRef.current?.click()}
                    disabled={busy}
                    className="tr-primary-btn h-11 rounded-xl px-3 text-[13.5px] font-semibold flex items-center justify-center gap-2"
                  >
                    <Camera size={16} />
                    <span>Take photo</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => galleryInputRef.current?.click()}
                    disabled={busy}
                    className="tr-chip-btn h-11 rounded-xl px-3 text-[13.5px] font-medium flex items-center justify-center gap-2"
                  >
                    <ImageIcon size={16} />
                    <span>Choose image</span>
                  </button>
                </div>

                {imgPreview ? (
                  <div className="relative rounded-xl overflow-hidden border border-[var(--border-1)] bg-black/20 flex-1 min-h-[180px] grid place-items-center">
                    <img src={imgPreview} alt="Selected image for translation" className="max-h-[260px] w-full object-contain" />
                    <button
                      type="button"
                      onClick={() => {
                        setImgPreview('')
                        setImgOriginal('')
                        setResultText('')
                        setErr('')
                      }}
                      className="tr-chip-btn absolute top-2 right-2 h-8 px-2.5 rounded-lg text-[12px]"
                    >
                      Clear
                    </button>
                  </div>
                ) : (
                  <div className="flex-1 rounded-xl border border-dashed border-[var(--border-2)] grid place-items-center p-6 text-center text-[13px] text-[var(--text-3)]">
                    Capture a sign, menu, page, or screenshot to extract text and translate it to {tgtLang.name}.
                  </div>
                )}

                {imgPreview && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void translateCurrentImage(imgPreview)}
                    className="tr-chip-btn h-9 rounded-xl text-[13px] font-medium flex items-center justify-center gap-1.5"
                  >
                    {busy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
                    <span>{busy ? 'Reading & translating…' : 'Translate image again'}</span>
                  </button>
                )}
              </section>

              <section className="tr-card-result p-4 sm:p-5 flex flex-col gap-3 min-h-[250px]">
                {err ? (
                  <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-[13px] text-rose-400 my-auto">
                    {err}
                  </div>
                ) : busy ? (
                  <div className="flex-1 grid place-items-center text-[13.5px] text-[var(--text-3)]">
                    <div className="flex items-center gap-2">
                      <Loader2 size={16} className="animate-spin text-[var(--accent-hi)]" />
                      <span>Reading text from image…</span>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3">
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-[11.5px] font-medium text-[var(--text-3)]">
                          Original text {detectedLangObj ? `(${detectedLangObj.name})` : ''}
                        </span>
                        {imgOriginal && (
                          <button
                            type="button"
                            onClick={() => copyValue(imgOriginal, 'src')}
                            className="text-[11.5px] text-[var(--text-2)] hover:text-[var(--text-1)] flex items-center gap-1"
                          >
                            {copied === 'src' ? <Check size={12} className="text-emerald-400" /> : <Copy size={12} />}
                            <span>Copy</span>
                          </button>
                        )}
                      </div>
                      <div className="bn text-[14.5px] leading-relaxed whitespace-pre-wrap select-text">
                        {imgOriginal || <span className="text-[var(--text-3)]">Extracted text appears here</span>}
                      </div>
                    </div>

                    <div className="flex-1 rounded-xl border border-[var(--border-1)] p-3 flex flex-col">
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-[11.5px] font-medium text-[var(--text-3)]">{tgtLang.name} translation</span>
                        {lastMeta?.ocr && <span className="text-[11px] text-[var(--text-3)]">{lastMeta.ocr}</span>}
                      </div>
                      <div dir={tgtLang.rtl ? 'rtl' : 'ltr'} className="bn flex-1 text-[16.5px] leading-relaxed whitespace-pre-wrap select-text">
                        {resultText || <span className="text-[14px] text-[var(--text-3)]">Translated text appears here</span>}
                      </div>
                      <div className="pt-2.5 mt-2 border-t border-[var(--border-1)] flex justify-end gap-2">
                        <button
                          type="button"
                          disabled={!resultText}
                          onClick={() => void speakResult(resultText, tgtLang)}
                          className="tr-chip-btn h-8 px-2.5 rounded-lg flex items-center gap-1.5 text-[12px] disabled:opacity-40"
                        >
                          {speakingState === 'playing' ? <Square size={11} /> : <Volume2 size={13} />}
                          <span>Listen</span>
                        </button>
                        <button
                          type="button"
                          disabled={!resultText}
                          onClick={() => copyValue(resultText, 'res')}
                          className="tr-chip-btn h-8 px-2.5 rounded-lg flex items-center gap-1.5 text-[12px] disabled:opacity-40"
                        >
                          {copied === 'res' ? <Check size={12} className="text-emerald-400" /> : <Copy size={12} />}
                          <span>Copy</span>
                        </button>
                      </div>
                    </div>
                  </>
                )}
              </section>
            </div>
          )}
        </div>
      </main>

      {/* ── Mobile Bottom Floating Dock ── */}
      <nav
        aria-label="Translate modes"
        className="md:hidden fixed inset-x-0 bottom-0 z-30 pb-[max(12px,env(safe-area-inset-bottom))] px-4 pointer-events-none flex justify-center"
      >
        <div className="tr-dock pointer-events-auto rounded-full p-1.5 flex items-center gap-1">
          {([
            ['text', 'Text', Type],
            ['voice', 'Voice', Mic],
            ['camera', 'Camera', Camera],
          ] as const).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`tr-tab h-10 px-5 rounded-full text-[13px] font-medium flex items-center gap-1.5 ${
                tab === id ? 'is-active' : ''
              }`}
            >
              <Icon size={15} strokeWidth={1.8} />
              <span>{label}</span>
            </button>
          ))}
        </div>
      </nav>

      {/* ── Language Picker Modal ── */}
      {langModal && (
        <div
          data-ws-modal="lang"
          className="fixed inset-0 z-[70] bg-black/60 backdrop-blur-[2px] flex items-end sm:items-center justify-center p-0 sm:p-4"
          onClick={() => setLangModal(null)}
        >
          <div
            role="dialog"
            aria-label={langModal === 'source' ? 'Translate from' : 'Translate to'}
            onClick={(e) => e.stopPropagation()}
            className="tr-sheet w-full sm:max-w-md h-[82dvh] sm:h-[540px] rounded-t-3xl sm:rounded-2xl flex flex-col overflow-hidden"
          >
            <div className="px-4 py-3 border-b border-[var(--border-1)] flex items-center justify-between">
              <span className="text-[15px] font-semibold">
                {langModal === 'source' ? 'Translate from' : 'Translate to'}
              </span>
              <button
                type="button"
                onClick={() => setLangModal(null)}
                aria-label="Close language picker"
                className="tr-chip-btn h-8 w-8 rounded-lg grid place-items-center"
              >
                <X size={16} />
              </button>
            </div>

            <div className="p-3 border-b border-[var(--border-1)]">
              <div className="relative">
                <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-3)]" />
                <input
                  ref={searchInputRef}
                  type="search"
                  value={langQuery}
                  onChange={(e) => setLangQuery(e.target.value)}
                  placeholder="Search 100+ languages…"
                  aria-label="Search languages"
                  className="field !pl-9 text-[14px]"
                />
              </div>
            </div>

            <div className="flex-1 overflow-y-auto scroll-thin p-2 space-y-3">
              {langModal === 'source' && !langQuery.trim() && (
                <button
                  type="button"
                  onClick={() => pickLanguage('source', 'auto')}
                  className={`w-full px-3 py-2.5 rounded-xl flex items-center justify-between text-left transition-colors ${
                    prefs.source === 'auto' ? 'bg-[var(--accent-soft)]' : 'hover:bg-[var(--surface-2)]'
                  }`}
                >
                  <div>
                    <div className="text-[14px] font-medium">Detect language</div>
                    <div className="text-[11.5px] text-[var(--text-3)]">Automatically identify language</div>
                  </div>
                  {prefs.source === 'auto' && <Check size={16} className="text-[var(--accent-hi)]" />}
                </button>
              )}

              {recentLangs.length > 0 && (
                <div>
                  <div className="px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-3)]">
                    Recent
                  </div>
                  {recentLangs.map((l) => {
                    const selected = (langModal === 'source' ? prefs.source : prefs.target) === l.code
                    return (
                      <button
                        key={`rec-${l.code}`}
                        type="button"
                        onClick={() => pickLanguage(langModal, l.code)}
                        className={`w-full px-3 py-2 rounded-xl flex items-center justify-between text-left ${
                          selected ? 'bg-[var(--accent-soft)]' : 'hover:bg-[var(--surface-2)]'
                        }`}
                      >
                        <div>
                          <span className="text-[14px] font-medium">{l.name}</span>
                          <span className="text-[12px] text-[var(--text-3)] ml-2">{l.native}</span>
                        </div>
                        {selected && <Check size={16} className="text-[var(--accent-hi)]" />}
                      </button>
                    )
                  })}
                </div>
              )}

              <div>
                <div className="px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-3)]">
                  All languages ({filteredLangs.length})
                </div>
                {filteredLangs.map((l) => {
                  const selected = (langModal === 'source' ? prefs.source : prefs.target) === l.code
                  return (
                    <button
                      key={l.code}
                      type="button"
                      onClick={() => pickLanguage(langModal, l.code)}
                      className={`w-full px-3 py-2 rounded-xl flex items-center justify-between text-left ${
                        selected ? 'bg-[var(--accent-soft)]' : 'hover:bg-[var(--surface-2)]'
                      }`}
                    >
                      <div className="min-w-0 truncate">
                        <span className="text-[14px] font-medium">{l.name}</span>
                        <span className="text-[12px] text-[var(--text-3)] ml-2">{l.native}</span>
                      </div>
                      {selected && <Check size={16} className="text-[var(--accent-hi)] shrink-0" />}
                    </button>
                  )
                })}
                {filteredLangs.length === 0 && (
                  <div className="px-3 py-6 text-center text-[13px] text-[var(--text-3)]">No matching languages found.</div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── History Drawer ── */}
      {historyOpen && (
        <div
          data-ws-modal="history"
          className="fixed inset-0 z-[70] bg-black/55 backdrop-blur-[1px] flex justify-end"
          onClick={() => setHistoryOpen(false)}
        >
          <aside
            aria-label="Translation history"
            onClick={(e) => e.stopPropagation()}
            className="tr-sheet w-full sm:w-[390px] h-full flex flex-col border-l border-[var(--border-1)]"
          >
            <div className="px-4 py-3.5 border-b border-[var(--border-1)] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <HistoryIcon size={17} />
                <span className="text-[15px] font-semibold">History</span>
              </div>
              <div className="flex items-center gap-2">
                {history.length > 0 && (
                  <button
                    type="button"
                    onClick={clearAllHistory}
                    className="text-[12px] text-rose-400 hover:underline px-2 py-1"
                  >
                    Clear all
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setHistoryOpen(false)}
                  aria-label="Close history"
                  className="tr-chip-btn h-8 w-8 rounded-lg grid place-items-center"
                >
                  <X size={16} />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto scroll-thin p-3 space-y-2.5">
              {history.length === 0 ? (
                <div className="h-full grid place-items-center text-center text-[13.5px] text-[var(--text-3)] px-6">
                  Saved translations on this device will appear here.
                </div>
              ) : (
                history.map((item) => {
                  const s = langByCode(item.source)?.name || item.source
                  const t = langByCode(item.target)?.name || item.target
                  return (
                    <div
                      key={item.id}
                      className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 flex items-start gap-2"
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setSourceText(item.original)
                          setResultText(item.translation)
                          setDetectedCode(item.detected || '')
                          setLastMeta({ mode: item.mode, model: item.model, ms: 0 })
                          setTab(item.kind === 'camera' ? 'text' : item.kind)
                          setHistoryOpen(false)
                        }}
                        className="flex-1 min-w-0 text-left"
                      >
                        <div className="flex items-center gap-2 text-[11px] text-[var(--text-3)] mb-1">
                          <span className="font-medium text-[var(--text-2)]">
                            {s} → {t}
                          </span>
                          <span>· {item.mode === 'online' ? 'Online' : 'Offline'}</span>
                          <span>· {formatTime(item.at)}</span>
                        </div>
                        <div className="text-[13px] text-[var(--text-2)] truncate">{item.original}</div>
                        <div className="text-[13.5px] font-medium text-[var(--text-1)] truncate mt-0.5">{item.translation}</div>
                      </button>
                      <button
                        type="button"
                        onClick={() => removeHistoryItem(item.id)}
                        aria-label="Delete history item"
                        className="p-1.5 rounded-lg text-[var(--text-3)] hover:text-rose-400"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  )
                })
              )}
            </div>
          </aside>
        </div>
      )}

      {/* ── Offline OCR & Translation Packs Modal ── */}
      {packsOpen && (
        <div
          data-ws-modal="packs"
          className="fixed inset-0 z-[70] bg-black/60 backdrop-blur-[2px] flex items-end sm:items-center justify-center p-0 sm:p-4"
          onClick={() => setPacksOpen(false)}
        >
          <div
            role="dialog"
            aria-label="Offline OCR and translation packs"
            onClick={(e) => e.stopPropagation()}
            className="tr-sheet w-full sm:max-w-xl h-[84dvh] sm:h-[610px] rounded-t-3xl sm:rounded-2xl flex flex-col overflow-hidden"
          >
            <div className="px-4 py-3 border-b border-[var(--border-1)] flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <Package size={17} className="text-[var(--accent-hi)] shrink-0" />
                <span className="text-[15px] font-semibold truncate">Offline Packs (OCR &amp; Translation)</span>
              </div>
              <button
                type="button"
                onClick={() => setPacksOpen(false)}
                aria-label="Close offline packs"
                className="tr-chip-btn h-8 w-8 rounded-lg grid place-items-center"
              >
                <X size={16} />
              </button>
            </div>

            <div className="px-4 pt-3 pb-2 border-b border-[var(--border-1)] flex items-center gap-2">
              <div className="flex items-center gap-1 p-1 rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)]">
                <button
                  type="button"
                  onClick={() => setPacksTab('translate')}
                  className={`tr-tab h-8 px-3 rounded-lg text-[12.5px] font-medium ${packsTab === 'translate' ? 'is-active' : ''}`}
                >
                  Translation Packs ({packsState?.translate.length ?? 0})
                </button>
                <button
                  type="button"
                  onClick={() => setPacksTab('ocr')}
                  className={`tr-tab h-8 px-3 rounded-lg text-[12.5px] font-medium ${packsTab === 'ocr' ? 'is-active' : ''}`}
                >
                  OCR Packs ({packsState?.ocr.length ?? 0})
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto scroll-thin p-4 space-y-3">
              {!packsState ? (
                <div className="h-full grid place-items-center text-[13px] text-[var(--text-3)]">
                  <span className="flex items-center gap-2"><Loader2 size={15} className="animate-spin" />Loading packs…</span>
                </div>
              ) : packsState.standalone ? (
                <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-4 text-[13px] text-[var(--text-2)] leading-relaxed">
                  Downloadable PC OCR and translation packs are managed when connected to your Windows FULATO engine. For Android on-device offline AI, open <strong className="text-[var(--text-1)]">Settings → Local AI</strong>.
                </div>
              ) : (
                <>
                  {packsTab === 'ocr' && (
                    <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 flex items-center justify-between gap-3 flex-wrap">
                      <div className="min-w-0">
                        <div className="text-[13px] font-medium text-[var(--text-1)]">
                          Tesseract OCR Engine:{' '}
                          <span className={packsState.ocr_engine.installed ? 'text-emerald-500' : 'text-amber-500'}>
                            {packsState.ocr_engine.installed ? 'Installed' : 'Not installed'}
                          </span>
                        </div>
                        <div className="text-[11.5px] text-[var(--text-3)] mt-0.5">
                          {packsState.ocr_engine.installed
                            ? 'Downloaded OCR packs below are used automatically when offline.'
                            : 'Install Tesseract OCR to read text from images offline (or use a local vision model).'}
                        </div>
                      </div>
                      {!packsState.ocr_engine.installed && packsState.ocr_engine.winget && isAdmin && (
                        <button
                          type="button"
                          disabled={installingEngine}
                          onClick={async () => {
                            setInstallingEngine(true)
                            try {
                              const r = (await post('/api/translate/ocr/install-engine', {})) as { message?: string }
                              toast(r.message || 'Tesseract OCR installed')
                              await loadPacks()
                            } catch (e: any) {
                              toast(String(e?.message || e), false)
                            } finally {
                              setInstallingEngine(false)
                            }
                          }}
                          className="tr-primary-btn h-8 px-3 rounded-lg text-[12px] font-medium flex items-center gap-1.5"
                        >
                          {installingEngine ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />}
                          <span>{installingEngine ? 'Installing…' : 'Install OCR Engine'}</span>
                        </button>
                      )}
                    </div>
                  )}

                  {packsTab === 'translate' && (
                    <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 text-[12px] text-[var(--text-2)] flex items-center justify-between gap-2 flex-wrap">
                      <span>
                        Argos / Opus-MT packs run locally on CPU with SHA-256 verification (MIT / CC-BY-4.0).
                      </span>
                      <span className={`font-medium ${packsState.argos_runtime.ready ? 'text-emerald-500' : 'text-amber-500'}`}>
                        {packsState.argos_runtime.ready ? 'Runtime Ready' : 'Runtime Missing'}
                      </span>
                    </div>
                  )}

                  {!isAdmin && (
                    <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] px-3 py-2 text-[12px] text-[var(--text-3)]">
                      Only the PC owner (Admin) can download or delete packs on this PC.
                    </div>
                  )}

                  <div className="space-y-2">
                    {(packsTab === 'translate' ? packsState.translate : packsState.ocr).map((p) => {
                      const pct = p.total_bytes > 0 ? Math.min(100, Math.round((p.done_bytes / p.total_bytes) * 100)) : 0
                      return (
                        <div key={p.id} className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 flex items-center justify-between gap-3">
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="text-[13.5px] font-semibold text-[var(--text-1)]">{p.name}</span>
                              {p.installed && (
                                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[10.5px] font-medium bg-emerald-500/12 text-emerald-500">
                                  <CheckCircle2 size={10} />Installed
                                </span>
                              )}
                            </div>
                            <div className="flex items-center gap-2 text-[11.5px] text-[var(--text-3)] mt-0.5 flex-wrap">
                              <span>{fmtMb(p.size_bytes)}</span>
                              <span>· {p.license}</span>
                              <span className="inline-flex items-center gap-1" title={`SHA-256: ${p.sha256}`}>
                                <ShieldCheck size={11} />SHA-256 verified
                              </span>
                            </div>
                            {p.downloading && (
                              <div className="mt-2">
                                <div className="h-1.5 w-full rounded-full bg-black/20 overflow-hidden">
                                  <div className="h-full bg-[var(--accent)] transition-all" style={{ width: `${pct}%` }} />
                                </div>
                                <div className="text-[11px] text-[var(--text-3)] mt-1">
                                  Downloading {fmtMb(p.done_bytes)} / {fmtMb(p.total_bytes)} ({pct}%)
                                </div>
                              </div>
                            )}
                            {p.error && (
                              <div className="text-[11.5px] text-rose-400 mt-1">{p.error}</div>
                            )}
                          </div>

                          <div className="shrink-0">
                            {p.downloading ? (
                              <span className="tr-chip-btn h-8 px-3 rounded-lg text-[12px] inline-flex items-center gap-1.5">
                                <Loader2 size={13} className="animate-spin" />{pct}%
                              </span>
                            ) : p.installed ? (
                              <button
                                type="button"
                                disabled={!isAdmin}
                                onClick={async () => {
                                  try {
                                    const next = await api<PacksState>(`/api/translate/packs/${packsTab}/${p.id}`, { method: 'DELETE' })
                                    setPacksState(next)
                                    toast(`Removed ${p.name}`)
                                  } catch (e: any) {
                                    toast(String(e?.message || e), false)
                                  }
                                }}
                                className="tr-chip-btn h-8 px-3 rounded-lg text-[12px] font-medium flex items-center gap-1.5 text-rose-400 disabled:opacity-40"
                              >
                                <Trash2 size={13} /><span>Delete</span>
                              </button>
                            ) : (
                              <button
                                type="button"
                                disabled={!isAdmin}
                                onClick={async () => {
                                  try {
                                    const next = (await post('/api/translate/packs/download', { kind: packsTab, id: p.id })) as PacksState
                                    setPacksState(next)
                                  } catch (e: any) {
                                    toast(String(e?.message || e), false)
                                  }
                                }}
                                className="tr-primary-btn h-8 px-3 rounded-lg text-[12px] font-medium flex items-center gap-1.5 disabled:opacity-40"
                              >
                                <Download size={13} /><span>Download</span>
                              </button>
                            )}
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
