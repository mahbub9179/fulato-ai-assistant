import { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { MotionConfig } from 'framer-motion'
import '@fontsource-variable/inter'
import '@fontsource/noto-sans-bengali/400.css'
import '@fontsource/noto-sans-bengali/600.css'
import './styles.css'
import './deviceVoice'  // before the app: it looks for voice input when it loads
import { initTheme } from './theme'
import App from './App'
import { moveWindow, WindowButtons } from './WindowBar'
import FreshPage from './FreshPage'

const Quick = lazy(() => import('./Quick'))
const Dictate = lazy(() => import('./Dictate'))
const quick = new URLSearchParams(location.search).has('quick')  // the desktop app's small window
const dictate = new URLSearchParams(location.search).has('dictate')  // its label while it writes what is said

initTheme()
moveWindow()
createRoot(document.getElementById('root')!).render(
  <MotionConfig reducedMotion="user">
    {dictate ? <Suspense><Dictate /></Suspense> : quick ? <Suspense><Quick /></Suspense> : <><App /><FreshPage /><WindowButtons /></>}
  </MotionConfig>,
)
