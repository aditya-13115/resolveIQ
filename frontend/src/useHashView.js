import { useEffect, useState } from 'react'

// Which tab is open, from the URL hash (#/eval), so links, reload and the
// Back button work without a router or server-side routes.
const VIEWS = { '#/eval': 'eval' }
const read = () => VIEWS[window.location.hash] ?? 'demo'

export default function useHashView() {
  const [view, setView] = useState(read)
  useEffect(() => {
    const onChange = () => setView(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return view
}
