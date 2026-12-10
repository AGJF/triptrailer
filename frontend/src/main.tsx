import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { MotionGlobalConfig } from 'motion/react'
import '@fontsource/inter/latin-400.css'
import '@fontsource/inter/latin-400-italic.css'
import '@fontsource/inter/latin-600.css'
import '@fontsource/inter/latin-700.css'
import '@fontsource/bebas-neue/latin-400.css'
import './index.css'
import App from './App.tsx'

// Development only: &still makes every animation finish instantly, for review screenshots.
if (import.meta.env.DEV && new URLSearchParams(window.location.search).has('still')) {
  MotionGlobalConfig.skipAnimations = true
}

// Development only: /?kit shows every scene-kit piece for review. Not included in production builds.
const kitSection = import.meta.env.DEV ? new URLSearchParams(window.location.search).get('kit') : null
const KitGallery = import.meta.env.DEV
  ? lazy(() => import('./scenes/kit/KitGallery').then((m) => ({ default: m.KitGallery })))
  : null

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {KitGallery && kitSection !== null ? (
      <Suspense fallback={null}>
        <KitGallery section={kitSection} />
      </Suspense>
    ) : (
      <App />
    )}
  </StrictMode>,
)
