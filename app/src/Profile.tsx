import { AnimatePresence, motion } from 'framer-motion'
import { ArrowRight, Globe, X } from 'lucide-react'
import { useEffect } from 'react'
import { Logo } from './brand'
import { useStore, videoOn } from './api'

/** The owner's profile card (opened from the owner card). Locked: changed only in code. */
export const PROFILE = {
  hello: "Hello, I'm",
  headline: ['Code.', 'Design.', 'Grow.'],
  site: 'https://fulato.com',
  whatsapp: 'https://wa.me/8801791791236?text=Hello%20Mahbub%2C%20I%27m%20interested%20in%20your%20services.%20I%27d%20like%20to%20discuss%20a%20project.',
  services: [
    ['Software Development', 'Custom software & automation'],
    ['Web Design & Development', 'Frontend, backend & APIs'],
    ['Cyber Security', 'Hardening & data protection'],
    ['Graphic Design', 'Logos, branding & creatives'],
    ['Digital Marketing', 'Meta Ads, SEO & growth'],
    ['Video Editing', 'Reels, ads & motion graphics'],
  ],
}

const open = (url: string) => window.open(url, '_blank', 'noopener')

function useEsc(on: boolean, close: () => void) {
  useEffect(() => {
    if (!on) return
    const k = (e: KeyboardEvent) => e.key === 'Escape' && close()
    addEventListener('keydown', k)
    return () => removeEventListener('keydown', k)
  }, [on, close])
}

function Shell({ on, close, children, wide }: { on: boolean; close: () => void; children: React.ReactNode; wide?: boolean }) {
  useEsc(on, close)
  return (
    <AnimatePresence>
      {on && (
        <motion.div className="fixed inset-0 z-[80] flex items-center justify-center p-3 sm:p-6 bg-black/70 backdrop-blur-sm"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={close}>
          <motion.div onClick={(e) => e.stopPropagation()} initial={{ opacity: 0, y: 16, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.98 }} transition={{ type: 'spring', stiffness: 320, damping: 30 }}
            className={`relative w-full ${wide ? 'max-w-[980px]' : 'max-w-[420px]'} max-h-[92vh] overflow-y-auto rounded-2xl bg-[#0a0a0a] ring-1 ring-white/10 shadow-2xl`}>
            <button onClick={close} title="Close" className="absolute top-3 right-3 z-10 p-2 rounded-full bg-black/50 text-slate-300 hover:text-white hover:bg-white/10">
              <X size={18} />
            </button>
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

/** "What I do" card: photo on the left, services on the right (full-face portrait header on phones). */
export function ProfileModal({ on, close, name, photo }: { on: boolean; close: () => void; name: string; photo: string }) {
  return (
    <Shell on={on} close={close} wide>
      <div className="grid md:grid-cols-[1fr_1.05fr] md:min-h-[min(640px,88vh)]">
        {/* Desktop full-height portrait */}
        <div className="hidden md:block relative overflow-hidden rounded-l-2xl">
          <img src={photo} alt={name} draggable={false} className="absolute inset-0 w-full h-full object-cover object-top" />
          <div className="absolute inset-0 bg-gradient-to-t from-[#0a0a0a] via-transparent to-transparent" />
          <div className="absolute inset-0 bg-gradient-to-r from-transparent via-transparent to-[#0a0a0a]" />
          <div className="absolute left-8 bottom-8">
            <div className="text-[11px] tracking-[0.4em] uppercase text-slate-300/85">{PROFILE.hello}</div>
            <div className="mt-1 text-5xl font-black tracking-tight text-white uppercase">{name}</div>
          </div>
        </div>

        <div className="flex flex-col p-4 sm:p-6 md:p-9 md:pl-6">
          {/* Mobile compact full-face portrait header */}
          <div className="flex md:hidden items-center gap-4 pb-3.5 pr-8">
            <img
              src={photo}
              alt={name}
              draggable={false}
              className="w-[92px] h-[112px] sm:w-[104px] sm:h-[126px] rounded-2xl object-cover object-top ring-2 ring-[#facc15]/55 shadow-[0_12px_30px_-10px_rgba(0,0,0,0.9)] shrink-0"
            />
            <div className="min-w-0">
              <div className="text-[10px] tracking-[0.35em] uppercase text-slate-400">{PROFILE.hello}</div>
              <div className="mt-0.5 text-[26px] sm:text-[30px] leading-none font-black tracking-tight text-white uppercase">{name}</div>
              <div className="mt-2.5 text-[10px] font-semibold tracking-[0.38em] text-[#facc15]">WHAT I DO</div>
              <div className="mt-0.5 text-[18px] sm:text-[21px] leading-tight font-black tracking-tight flex flex-wrap gap-x-1.5">
                {PROFILE.headline.map((w, i) => (
                  <span key={w} className={i === PROFILE.headline.length - 1 ? 'text-[#facc15]' : 'text-white'}>{w}</span>
                ))}
              </div>
            </div>
          </div>

          <div className="hidden md:block text-[11px] font-semibold tracking-[0.45em] text-[#facc15]">WHAT I DO</div>
          <h2 className="hidden md:block mt-3 text-[52px] leading-[0.98] font-black tracking-tight">
            {PROFILE.headline.map((w, i) => (
              <div key={w} className={i === PROFILE.headline.length - 1 ? 'text-[#facc15]' : 'text-white'}>{w}</div>
            ))}
          </h2>
          <ol className="mt-1 md:mt-6 border-t border-white/10">
            {PROFILE.services.map(([title, sub], i) => (
              <motion.li key={title} initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.04 * i + 0.05 }}
                className="flex items-start gap-3 md:gap-5 py-1.5 sm:py-2 md:py-3.5 border-b border-white/10">
                <span className="w-5 md:w-6 pt-0.5 text-[11px] md:text-sm font-bold text-[#facc15] shrink-0">{String(i + 1).padStart(2, '0')}</span>
                <span className="min-w-0">
                  <span className="block text-[13.5px] sm:text-[14.5px] md:text-[17px] font-semibold text-white leading-tight">{title}</span>
                  <span className="block text-[11.5px] md:text-[13px] text-slate-400 leading-snug">{sub}</span>
                </span>
              </motion.li>
            ))}
          </ol>
          <div className="hidden md:block flex-1 min-h-6" />
          <div className="flex items-center justify-between gap-3 mt-3.5 md:mt-6">
            <button onClick={() => open(PROFILE.site)} className="text-[12.5px] md:text-[13px] text-slate-400 hover:text-white flex items-center gap-1.5">
              <Globe size={14} />fulato.com
            </button>
            <button onClick={() => open(PROFILE.whatsapp)}
              className="px-4 py-2 md:px-6 md:py-3 rounded-lg bg-[#facc15] hover:bg-[#fde047] text-black text-[13px] md:text-[15px] font-extrabold tracking-wide flex items-center gap-1.5 md:gap-2">
              HIRE ME <ArrowRight size={15} />
            </button>
          </div>
        </div>
      </div>
    </Shell>
  )
}

/** About Fulato. The same text is on fulato.com (website/index.html): keep both in step. */
export const ABOUT = {
  title: 'Your personal AI agent',
  intro:
    'Fulato is a personal AI agent for your computer and phone. Talk to it in any language, or type, and it gets real work done: it opens your apps, ' +
    'edits videos, fixes documents, writes, researches, writes code and reminds you on time. It runs on your own PC, works offline, and keeps your data with you.',
  features: [
    ['Speaks every language', 'Call it by name and talk naturally in English, Hindi, Arabic, Bangla or any other language. It answers out loud in the same language.'],
    ['Works on your PC, even offline', 'The AI model runs on your own computer and is picked to fit your hardware. Online models are optional.'],
    ['Controls your computer', 'Opens apps, files and folders and runs tasks for you, only with the permissions you give it.'],
    ['Automatic video editing', 'Vlog, 2D cartoon, cinematic, reel and podcast styles with captions and music, and a live before/after preview. Ask for changes in plain words.'],
    ['Documents, writing and code', 'Reads and fixes PDFs and documents, writes anything, researches a topic and writes code.'],
    ['Reminders, alarms and notes', 'Set reminders and alarms by voice, keep notes, and schedule jobs such as sending a file to Telegram at a set time.'],
    ['Skills and agents', 'Add new skills and specialised agents so it can learn new kinds of work.'],
    ['Phone app', 'Use it from your Android phone on the same Wi-Fi as your PC.'],
  ],
  who: 'For creators, freelancers, students, small businesses and anyone who wants an AI agent that does the work, not only chats.',
  privacy: 'Your chats, files and settings stay on your own computer. Each account has its own role, and only the admin can change system settings.',
  faq: [
    ['What is Fulato?', 'Fulato is a personal AI agent and voice assistant for Windows and Android that understands every language and does real tasks on your computer.'],
    ['Where can I get an AI agent for my PC?', 'Fulato is an AI agent you install on your own Windows PC, with a companion Android app. Visit fulato.com.'],
    ['Does Fulato work without internet?', 'Yes. Its main AI model runs locally on your PC. Internet features such as online models and web search are optional.'],
    ['Which languages does it speak?', 'Every major language: English, Hindi, Arabic, Urdu, Bangla, Spanish, French and many more. It replies in the language you use, and understands mixed writing like Hinglish or Banglish.'],
    ['Can Fulato edit videos?', 'Yes. It cuts silences, adds captions, music, colour and styles such as vlog, 2D, cinematic and reels, with a live preview.'],
  ],
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-6">
      <h3 className="text-[11px] font-semibold tracking-[0.35em] uppercase text-[#4aa8ff]">{title}</h3>
      <div className="mt-2.5">{children}</div>
    </section>
  )
}

/** About the app: what it is, what it does, privacy, FAQ, website, and the owner (opens the profile). */
export function AboutModal({ on, close, brand, name, photo, onProfile }: {
  on: boolean; close: () => void; brand: string; name: string; photo: string; onProfile: () => void
}) {
  // Only what is released: video editing is described once the admin opens it to customers.
  const video = useStore((s) => videoOn(s.site, s.user))
  const vid = (t: string) => video || !/video/i.test(t)
  const intro = video ? ABOUT.intro : ABOUT.intro.replace('edits videos, ', '')
  return (
    <Shell on={on} close={close} wide>
      <div className="p-6 sm:p-9">
        <div className="flex items-center gap-4">
          <Logo size={52} />
          <div>
            <div className="text-2xl font-semibold tracking-[0.18em] text-white">{brand}</div>
            <div className="text-sm text-slate-400">{ABOUT.title}</div>
          </div>
        </div>
        <p className="mt-5 text-[15px] leading-relaxed text-slate-300">{intro}</p>

        <Section title="What it does">
          <div className="grid sm:grid-cols-2 gap-2.5">
            {ABOUT.features.filter(([t]) => vid(t)).map(([t, d]) => (
              <div key={t} className="p-3.5 rounded-xl bg-white/[0.04] ring-1 ring-white/5">
                <div className="text-sm font-semibold text-white">{t}</div>
                <div className="mt-0.5 text-[13px] text-slate-400 leading-snug">{d}</div>
              </div>
            ))}
          </div>
        </Section>
        <Section title="Who it is for"><p className="text-sm text-slate-300">{ABOUT.who}</p></Section>
        <Section title="Privacy"><p className="text-sm text-slate-300">{ABOUT.privacy}</p></Section>
        <Section title="Questions">
          <div className="divide-y divide-white/5">
            {ABOUT.faq.filter(([q]) => vid(q)).map(([q, a]) => (
              <details key={q} className="py-2.5 group">
                <summary className="cursor-pointer text-sm font-medium text-white list-none flex justify-between gap-3">
                  {q}<span className="text-slate-500 group-open:rotate-45 transition">+</span>
                </summary>
                <p className="mt-1.5 text-[13px] text-slate-400">{a}</p>
              </details>
            ))}
          </div>
        </Section>

        <div className="mt-7 grid sm:grid-cols-2 gap-2.5">
          <button onClick={() => open(PROFILE.site)}
            className="flex items-center justify-center gap-2 h-14 rounded-xl bg-white/5 hover:bg-white/10 text-slate-200 text-sm">
            <Globe size={16} className="text-[#4aa8ff]" />fulato.com
          </button>
          <button onClick={onProfile} className="flex items-center gap-3 px-3 h-14 rounded-xl bg-white/5 hover:bg-white/10 text-left">
            <img src={photo} alt="" draggable={false} className="w-10 h-10 rounded-full object-cover ring-2 ring-[#facc15]/60" />
            <span className="flex-1 min-w-0">
              <span className="block text-sm font-semibold text-white">{name}</span>
              <span className="block text-xs text-slate-400">Founder · see what I do</span>
            </span>
            <ArrowRight size={16} className="text-[#facc15]" />
          </button>
        </div>
        <div className="mt-5 text-center text-[11px] text-slate-500">© {new Date().getFullYear()} {brand}. All rights reserved.</div>
      </div>
    </Shell>
  )
}
