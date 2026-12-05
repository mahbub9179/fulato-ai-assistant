import { AnimatePresence, motion } from 'framer-motion'
import {
  ArrowLeft, ArrowUp, Clapperboard, Columns2, Film, FolderOpen, Loader2, Plus, RotateCcw, Scissors, Trash2, UploadCloud, X, XCircle,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, getSession, mediaUrl, post, toast, useStore, videoUrl, type VideoJob } from './api'
import Editor from './Editor'
import { Scan, Wave, Working } from './Working'

type Proj = { id: string; name: string; duration: number; updated: number; thumb?: string; clips?: number; w?: number; h?: number }
const err = (e: any) => toast(String(e?.message || e), false)
const secs = (n?: number) => (n ? `${Math.floor(n / 60)}:${String(Math.round(n % 60)).padStart(2, '0')}` : '0:00')
const STEP = (s: string) => (s.startsWith('[1/3]') ? 1 : s.startsWith('[2/3]') ? 2 : s.startsWith('[3/3]') ? 3 : 0)
const PCT = (s: string) => { const m = /(\d{1,3})\s*%/.exec(s || ''); return m ? +m[1] : -1 }
const clean = (s: string) => (s || '').replace(/^\[\d\/3\]\s*/, '')
const ago = (t?: number) => {
  if (!t) return ''
  const d = Date.now() / 1000 - t
  return d < 60 ? 'just now' : d < 3600 ? `${Math.floor(d / 60)} min ago` : d < 86400 ? `${Math.floor(d / 3600)} h ago` : `${Math.floor(d / 86400)} d ago`
}
const EXAMPLES = [
  'Cut the silences and add captions',
  'Make a 9:16 reel with big captions and light music',
  'Warm cinematic colour, no music, title: Dhaka trip',
  'Remove the pauses, keep it calm, black and white',
  'Fast cuts for TikTok, captions in the middle',
]

/** Video Studio: say what you want, give a video, get an edit. Then change it with words or by hand. */
export default function Studio({ onClose }: { onClose: () => void }) {
  const live = useStore((s) => s.video)
  const [jobs, setJobs] = useState<VideoJob[]>([])
  const [open, setOpen] = useState('')
  const [editing, setEditing] = useState('')
  const [projects, setProjects] = useState<Proj[]>([])
  const loadProjects = () => api('/api/video/studio/projects').then((r) => setProjects(r.projects)).catch(() => {})
  const newProject = (body: Record<string, any>) => post('/api/video/studio/projects', body).then((r) => { setEditing(r.project.id); loadProjects() }).catch(err)

  useEffect(() => {
    api('/api/video/jobs').then((r) => setJobs(r.jobs)).catch(err); loadProjects()
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape' && !document.querySelector('[data-editor]')) setOpen((o) => { if (!o) onClose(); return '' }) }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [])
  useEffect(() => {  // live updates from the engine
    if (live) setJobs((js) => [live, ...js.filter((j) => j.id !== live.id)].sort((a, b) => b.created - a.created))
  }, [live])
  const removeJob = (j: VideoJob) => {
    if (!confirm(`Delete the edit "${j.name}"${(j.version || 1) > 1 ? ` v${j.version}` : ''}?

The edited video goes to the Recycle Bin. Your original video is not touched.`)) return
    api(`/api/video/${j.id}`, { method: 'DELETE' }).then(() => { setJobs((js) => js.filter((x) => x.id !== j.id)); setOpen((o) => (o === j.id ? '' : o)); toast('Edit deleted') }).catch(err)
  }
  const started = (j: VideoJob) => { setJobs((js) => [j, ...js.filter((x) => x.id !== j.id)]); setOpen(j.id) }
  const job = jobs.find((j) => j.id === open)

  return (
    <motion.div className="fixed inset-0 z-50 bg-[#04070e] flex flex-col pt-safe pb-safe"
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[420px] opacity-60"
        style={{ background: 'radial-gradient(600px 260px at 30% 0%, rgba(34,211,238,.14), transparent 70%), radial-gradient(520px 240px at 75% 10%, rgba(167,139,250,.12), transparent 70%)' }} />
      <header className="relative flex items-center gap-3 px-4 sm:px-8 h-16 shrink-0">
        {job
          ? <button className="p-2 -ml-2 rounded-lg hover:bg-white/5 text-slate-300" onClick={() => setOpen('')} title="Back"><ArrowLeft size={19} /></button>
          : <div className="w-9 h-9 rounded-xl grid place-items-center bg-gradient-to-br from-cyan-400 to-violet-500 shadow-lg shadow-cyan-500/20"><Clapperboard size={18} className="text-white" /></div>}
        <div className="leading-tight">
          <div className="font-semibold text-white tracking-tight">Video Studio</div>
          <div className="text-[11px] text-slate-500">{job ? job.name : 'Edit with words. Finish by hand.'}</div>
        </div>
        <div className="flex-1" />
        <button className="p-2 rounded-lg hover:bg-white/5 text-slate-400" onClick={onClose} title="Close (Esc)"><X size={19} /></button>
      </header>

      <main className="relative flex-1 min-h-0 overflow-y-auto scroll-thin">
        <AnimatePresence mode="wait">
          {job
            ? <motion.div key="job" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="px-4 sm:px-8 pb-10">
              <JobView job={job} onStarted={started} onHand={() => newProject({ job: job.id })} onDelete={() => removeJob(job)} />
            </motion.div>
            : <motion.div key="home" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="px-4 sm:px-8 pb-12">
              <Composer onStarted={started} />
              <Section title="Your projects" note="Timeline edits">
                <button onClick={() => newProject({})}
                  className="group aspect-video rounded-xl border border-dashed border-white/15 hover:border-cyan-400/60 hover:bg-cyan-400/[.04] grid place-items-center transition">
                  <div className="text-center">
                    <div className="mx-auto w-10 h-10 rounded-full grid place-items-center bg-white/5 group-hover:bg-cyan-400/15 transition"><Plus size={18} className="text-slate-300 group-hover:text-cyan-200" /></div>
                    <div className="text-sm text-slate-300 mt-2">Blank project</div>
                  </div>
                </button>
                {projects.map((pr) => <ProjectCard key={pr.id} pr={pr} onOpen={() => setEditing(pr.id)}
                  onDelete={() => confirm(`Delete the project "${pr.name}"? Your video files are not deleted.`) && api(`/api/video/studio/projects/${pr.id}`, { method: 'DELETE' }).then(loadProjects).catch(err)} />)}
              </Section>
              {jobs.length > 0 && <Section title="Recent edits" note="Made from your words">
                {jobs.slice(0, 24).map((j) => <JobCard key={j.id} j={j} onOpen={() => setOpen(j.id)} onDelete={() => removeJob(j)} />)}
              </Section>}
            </motion.div>}
        </AnimatePresence>
      </main>
      {editing && <div data-editor><Editor pid={editing} onClose={() => { setEditing(''); loadProjects() }} /></div>}
    </motion.div>
  )
}

function Section({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="max-w-6xl mx-auto mt-10">
      <div className="flex items-baseline gap-2 mb-3"><h2 className="text-sm font-semibold text-white">{title}</h2>{note && <span className="text-xs text-slate-500">{note}</span>}</div>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">{children}</div>
    </section>
  )
}

// ── the prompt box ───────────────────────────────────────────────────────────
function Composer({ onStarted }: { onStarted: (j: VideoJob) => void }) {
  const conn = useStore((s) => s.conn)
  const [file, setFile] = useState<File | null>(null)
  const [path, setPath] = useState('')
  const [typing, setTyping] = useState(false)
  const [wish, setWish] = useState('')
  const [drag, setDrag] = useState(false)
  const [up, setUp] = useState(-1)
  const [ex, setEx] = useState(0)
  const pick = useRef<HTMLInputElement>(null)
  useEffect(() => { const h = setInterval(() => setEx((x) => (x + 1) % EXAMPLES.length), 3500); return () => clearInterval(h) }, [])
  const ready = !!file || !!path.trim()

  const start = async (p: string) => {
    try { onStarted((await post('/api/video/edit', { path: p, request: wish.trim() })).job); setFile(null); setPath(''); setWish('') }
    catch (e) { err(e) }
  }
  const go = async () => {
    if (!ready || up >= 0) return
    if (!file) return start(path.trim())
    if (!conn) return
    setUp(0)
    try {  // XHR so the upload can show its progress
      const res: any = await new Promise((ok, no) => {
        const x = new XMLHttpRequest()
        x.open('POST', conn.base + '/api/video/upload')
        x.setRequestHeader('X-Token', conn.token); x.setRequestHeader('X-Session', getSession())
        x.setRequestHeader('X-Filename', encodeURIComponent(file.name)); x.setRequestHeader('Content-Type', 'application/octet-stream')
        x.upload.onprogress = (e) => e.lengthComputable && setUp((e.loaded / e.total) * 100)
        x.onload = () => { try { const j = JSON.parse(x.responseText); x.status < 300 ? ok(j) : no(new Error(j.error || 'Upload failed')) } catch { no(new Error('Upload failed')) } }
        x.onerror = () => no(new Error('Upload failed'))
        x.send(file)
      })
      await start(res.path)
    } catch (e) { err(e) } finally { setUp(-1) }
  }

  return (
    <div className="max-w-3xl mx-auto pt-6 sm:pt-12 text-center">
      <motion.h1 initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="text-3xl sm:text-4xl font-semibold tracking-tight text-white">
        What should we make <span className="bg-gradient-to-r from-cyan-300 to-violet-300 bg-clip-text text-transparent">today?</span>
      </motion.h1>
      <p className="text-sm text-slate-400 mt-2">Drop a video, say what you want in your own words. Then fine-tune it on the timeline.</p>

      <div className={`mt-7 text-left rounded-2xl p-[1px] transition ${drag ? 'bg-gradient-to-r from-cyan-400 to-violet-400' : 'bg-white/10'}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f && f.type.startsWith('video')) { setFile(f); setPath('') } else if (f) toast('Please drop a video file.', false) }}>
        <div className="rounded-2xl bg-[#0a101c] shadow-2xl shadow-black/40">
          {up >= 0 ? <div className="p-3"><Working compact title={`Uploading ${file?.name}`} step="Sending the video to the editor on this PC" pct={up} /></div> : <>
            <div className="p-3 pb-0">
              {file || path.trim() && !typing ? (
                <div className="flex items-center gap-3 p-2.5 rounded-xl bg-white/[.04] ring-1 ring-white/10">
                  <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-cyan-500/30 to-violet-500/30 grid place-items-center"><Film size={18} className="text-cyan-100" /></div>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm text-white truncate">{file?.name || path}</div>
                    <div className="text-[11px] text-slate-500">{file ? `${(file.size / 1048576).toFixed(1)} MB` : 'On this PC'}</div>
                  </div>
                  <button className="p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-white/5" onClick={() => { setFile(null); setPath('') }} title="Remove"><X size={15} /></button>
                </div>
              ) : typing ? (
                <input autoFocus className="w-full h-11 px-3 rounded-xl bg-white/[.04] ring-1 ring-white/10 text-sm text-white outline-none focus:ring-cyan-400/50"
                  placeholder="File name or full path on this PC, e.g. TOMA.mp4" value={path} onChange={(e) => setPath(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && setTyping(false)} onBlur={() => setTyping(false)} />
              ) : (
                <button onClick={() => pick.current?.click()}
                  className="w-full group rounded-xl border border-dashed border-white/15 hover:border-cyan-400/50 hover:bg-cyan-400/[.03] py-6 grid place-items-center transition">
                  <div className="w-11 h-11 rounded-full grid place-items-center bg-white/5 group-hover:bg-cyan-400/15 transition" style={{ animation: 'vs-float 3s ease-in-out infinite' }}>
                    <UploadCloud size={20} className="text-slate-300 group-hover:text-cyan-200" /></div>
                  <div className="text-sm text-slate-200 mt-2">Drop a video here or <span className="text-cyan-300">browse</span></div>
                  <div className="text-[11px] text-slate-500 mt-0.5">MP4, MOV, MKV, WebM · up to 4 GB</div>
                </button>
              )}
              <input ref={pick} type="file" accept="video/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) { setFile(f); setPath('') } e.target.value = '' }} />
            </div>
            <div className="relative">
              <textarea rows={2} value={wish} onChange={(e) => setWish(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go() } }}
                className="w-full resize-none bg-transparent px-4 pt-3.5 pb-1 text-[15px] text-white outline-none placeholder:text-transparent" />
              {!wish && <div className="absolute left-4 top-3.5 text-[15px] text-slate-500 pointer-events-none">
                <AnimatePresence mode="wait"><motion.span key={ex} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} className="inline-block">
                  Describe the edit… “{EXAMPLES[ex]}”</motion.span></AnimatePresence>
              </div>}
            </div>
            <div className="flex items-center gap-2 px-3 pb-3">
              {!file && !path.trim() && <button className="text-xs text-slate-400 hover:text-white px-2 h-8 rounded-lg hover:bg-white/5" onClick={() => setTyping(true)}>Use a file on this PC</button>}
              <div className="flex-1" />
              <span className="hidden sm:inline text-[11px] text-slate-600">Enter to start</span>
              <button onClick={go} disabled={!ready}
                className="h-9 pl-4 pr-3 rounded-xl text-sm font-medium flex items-center gap-1.5 transition disabled:opacity-40 disabled:cursor-not-allowed bg-gradient-to-r from-cyan-400 to-violet-400 text-black hover:brightness-110 shadow-lg shadow-cyan-500/20">
                Create edit<ArrowUp size={16} /></button>
            </div>
          </>}
        </div>
      </div>
    </div>
  )
}

// ── cards ────────────────────────────────────────────────────────────────────
function ProjectCard({ pr, onOpen, onDelete }: { pr: Proj; onOpen: () => void; onDelete: () => void }) {
  return (
    <div className="group relative">
      <button onClick={onOpen} className="w-full text-left">
        <div className="aspect-video rounded-xl overflow-hidden bg-[#0b1220] ring-1 ring-white/10 group-hover:ring-cyan-400/50 transition relative">
          {pr.thumb ? <img src={mediaUrl(`/api/video/studio/media/${pr.thumb}/thumb`)} alt="" className="w-full h-full object-cover group-hover:scale-[1.03] transition duration-500" />
            : <div className="w-full h-full grid place-items-center vs-grid"><Scissors size={20} className="text-slate-600" /></div>}
          <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent" />
          <span className="absolute bottom-2 right-2 text-[10px] text-white bg-black/60 rounded px-1.5 py-0.5 tabular-nums">{secs(pr.duration)}</span>
        </div>
        <div className="mt-2 text-sm text-white truncate">{pr.name}</div>
        <div className="text-[11px] text-slate-500">{pr.clips || 0} {pr.clips === 1 ? 'clip' : 'clips'} · edited {ago(pr.updated)}</div>
      </button>
      <button className="absolute top-2 right-2 p-1.5 rounded-lg bg-black/60 text-slate-300 hover:text-rose-300 opacity-0 group-hover:opacity-100 transition" title="Delete project (your video files stay)" onClick={onDelete}><Trash2 size={13} /></button>
    </div>
  )
}

function JobCard({ j, onOpen, onDelete }: { j: VideoJob; onOpen: () => void; onDelete: () => void }) {
  const busy = j.status === 'running' || j.status === 'queued'
  const [broken, setBroken] = useState(false)
  return (
    <div className="group relative">
    <button onClick={onOpen} className="w-full text-left">
      <div className="aspect-video rounded-xl overflow-hidden bg-[#0b1220] ring-1 ring-white/10 group-hover:ring-cyan-400/50 transition relative">
        {broken && <div className="absolute inset-0 grid place-items-center vs-grid"><Film size={20} className="text-slate-600" /></div>}
        <video onError={() => setBroken(true)} src={videoUrl(j.id, j.status === 'done' ? 'file' : 'source', Math.round(j.finished || 0)) + '#t=1'} preload="metadata" muted playsInline
          className={`w-full h-full object-cover transition duration-500 group-hover:scale-[1.03] ${busy ? 'blur-[2px] brightness-50' : ''}`} />
        {busy && <><Scan /><div className="absolute inset-0 grid place-items-center"><Wave size={34} /></div></>}
        {j.status === 'error' && <div className="absolute inset-0 bg-rose-950/50 grid place-items-center text-xs text-rose-200">Failed</div>}
        {!busy && j.status === 'done' && <span className="absolute bottom-2 right-2 text-[10px] text-white bg-black/60 rounded px-1.5 py-0.5 tabular-nums">{secs(j.duration_out)}</span>}
        {busy && <div className="absolute bottom-0 inset-x-0 h-1 bg-white/10"><div className="h-full bg-gradient-to-r from-cyan-400 to-violet-400 vs-bar transition-all" style={{ width: `${PCT(j.step) >= 0 ? PCT(j.step) : STEP(j.step) * 30}%` }} /></div>}
      </div>
      <div className="mt-2 text-sm text-white truncate">{j.name}{(j.version || 1) > 1 && <span className="text-slate-500"> · v{j.version}</span>}</div>
      <div className="text-[11px] text-slate-500 truncate">{busy ? (j.status === 'queued' ? 'Waiting…' : clean(j.step) || 'Editing…') : j.request || ago(j.finished || j.created)}</div>
    </button>
    {!busy && <button className="absolute top-2 right-2 p-1.5 rounded-lg bg-black/60 text-slate-300 hover:text-rose-300 opacity-0 group-hover:opacity-100 focus:opacity-100 transition" title="Delete this edit" onClick={onDelete}><Trash2 size={13} /></button>}
    </div>
  )
}

// ── one edit ─────────────────────────────────────────────────────────────────
function JobView({ job, onStarted, onHand, onDelete }: { job: VideoJob; onStarted: (j: VideoJob) => void; onHand: () => void; onDelete: () => void }) {
  const [view, setView] = useState<'after' | 'before' | 'both'>('after')
  const busy = job.status === 'running' || job.status === 'queued'
  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1">
          <div className="text-xl font-semibold text-white truncate">{job.name}</div>
          <div className="text-xs text-slate-500 mt-0.5">
            {job.request ? `“${job.request}”` : 'Automatic edit'} · v{job.version || 1}{job.status === 'done' && ` · ${secs(job.duration_in)} → ${secs(job.duration_out)}`}
          </div>
        </div>
        {job.status === 'done' && <>
          <Seg v={view} set={setView} />
          <button className="h-9 px-3.5 rounded-xl text-sm flex items-center gap-1.5 bg-white text-black hover:bg-slate-200" onClick={onHand}><Scissors size={15} />Open in timeline</button>
          <button className="hud-btn" title="Show the file in its folder" onClick={() => post(`/api/video/${job.id}/open`, {}).catch(err)}><FolderOpen size={15} /></button>
        </>}
        {!busy && <button className="hud-btn text-rose-300" title="Delete this edit" onClick={onDelete}><Trash2 size={15} /></button>}
        {busy && <button className="hud-btn" onClick={() => post(`/api/video/${job.id}/cancel`, {}).catch(err)}><XCircle size={15} />Stop</button>}
      </div>
      {job.status === 'done' ? <Player job={job} view={view} />
        : busy ? <Making job={job} />
          : <div className="rounded-2xl border border-rose-400/25 bg-rose-500/[.06] p-6">
            <div className="text-rose-200 font-medium">{job.status === 'cancelled' ? 'Stopped' : 'This edit did not finish'}</div>
            <div className="text-sm text-slate-400 mt-1 break-words">{job.error || 'It was stopped before the end.'}</div>
          </div>}
      {(job.status === 'done' || job.status === 'error' || job.status === 'cancelled') && <Changes job={job} onStarted={onStarted} />}
    </div>
  )
}

function Making({ job }: { job: VideoJob }) {
  const n = STEP(job.step || ''), pct = PCT(job.step || '')
  return (
    <div className="space-y-4">
      <div className="relative aspect-video max-h-[52vh] mx-auto rounded-2xl overflow-hidden ring-1 ring-white/10 bg-black">
        <video src={videoUrl(job.id, 'source')} autoPlay muted loop playsInline className="w-full h-full object-contain blur-[3px] brightness-[.45] scale-105" />
        <Scan label={job.status === 'queued' ? 'Waiting for the edit before this one' : clean(job.step) || 'Getting ready'} />
      </div>
      <Working title={job.status === 'queued' ? 'In the queue' : 'Editing your video'} step={clean(job.step)} pct={n === 3 ? pct : -1}
        steps={['Listening to the speech', 'Planning the cuts', 'Rendering']} at={job.status === 'queued' ? 0 : Math.max(1, n)}>
        <div className="text-[11px] text-slate-500 mt-4">You can close this window. The finished video opens here by itself.</div>
      </Working>
    </div>
  )
}

function Seg({ v, set }: { v: string; set: (x: any) => void }) {
  const o = [['after', 'Edited'], ['before', 'Original'], ['both', 'Compare']]
  return (
    <div className="flex rounded-xl bg-white/5 p-0.5">
      {o.map(([id, l]) => (
        <button key={id} onClick={() => set(id)} className={`px-3 h-8 text-xs rounded-lg flex items-center gap-1 transition ${v === id ? 'bg-white/15 text-white' : 'text-slate-400 hover:text-white'}`}>
          {id === 'both' && <Columns2 size={13} />}{l}
        </button>
      ))}
    </div>
  )
}

function Player({ job, view }: { job: VideoJob; view: string }) {
  const v = Math.round(job.finished || 0)
  const cls = `w-full rounded-2xl bg-black ring-1 ring-white/10 object-contain shadow-2xl shadow-black/50 ${view === 'both' ? 'max-h-[56vh]' : 'max-h-[60vh]'}`
  if (view === 'both') return (
    <div className="grid grid-cols-2 gap-3">
      <div><div className="text-xs text-slate-500 mb-1.5">Original</div><video className={cls} src={videoUrl(job.id, 'source', v)} controls /></div>
      <div><div className="text-xs text-cyan-300 mb-1.5">Edited</div><video className={cls} src={videoUrl(job.id, 'file', v)} controls autoPlay /></div>
    </div>
  )
  return <motion.video key={view + job.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className={cls} controls autoPlay src={videoUrl(job.id, view === 'before' ? 'source' : 'file', v)} />
}

function Changes({ job, onStarted }: { job: VideoJob; onStarted: (j: VideoJob) => void }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const send = async () => {
    if (!text.trim()) return
    setBusy(true)
    try { onStarted((await post('/api/video/edit', { job: job.id, request: text.trim() })).job); setText('') }
    catch (e) { err(e) } finally { setBusy(false) }
  }
  return (
    <div className="rounded-2xl bg-white/10 p-[1px]">
      <form className="rounded-2xl bg-[#0a101c] flex items-center gap-2 p-2 pl-4" onSubmit={(e) => { e.preventDefault(); send() }}>
        {job.status !== 'done' && <RotateCcw size={15} className="text-slate-500 shrink-0" />}
        <input className="flex-1 bg-transparent text-[15px] text-white outline-none placeholder:text-slate-500 h-10" value={text} onChange={(e) => setText(e.target.value)}
          placeholder={job.status === 'done' ? 'Ask for a change… “no music, bigger captions, title: Dhaka trip”' : 'Try again with different words…'} />
        <button disabled={busy || !text.trim()} className="h-9 w-9 rounded-xl grid place-items-center bg-gradient-to-r from-cyan-400 to-violet-400 text-black disabled:opacity-40">
          {busy ? <Loader2 size={16} className="animate-spin" /> : <ArrowUp size={17} />}</button>
      </form>
    </div>
  )
}
