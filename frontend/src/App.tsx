import { useEffect, useState } from 'react'
import { motion } from 'motion/react'

export default function App() {
  const [status, setStatus] = useState('checking…')

  useEffect(() => {
    fetch('/api/health')
      .then((res) => res.json())
      .then((data: { status: string }) => setStatus(data.status))
      .catch(() => setStatus('backend not reachable'))
  }, [])

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#FAFAF7] text-[#1F2328]">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="rounded-2xl bg-white p-8 shadow"
      >
        <h1 className="text-[28px] font-semibold">TripTrailer</h1>
        <p className="mt-2 text-[#6B7280]">Backend: {status}</p>
      </motion.div>
    </main>
  )
}
