import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import '@fontsource/rajdhani/500.css'
import '@fontsource/rajdhani/600.css'
import '@fontsource/noto-sans-bengali/400.css'
import '@fontsource/noto-sans-bengali/600.css'
import './styles.css'
import App from './App'

createRoot(document.getElementById('root')!).render(<App />)
