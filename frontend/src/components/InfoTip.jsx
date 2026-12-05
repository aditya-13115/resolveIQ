import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'

// ⓘ tip: opens on hover, keyboard focus and tap; Escape or scrolling closes it.
// Fixed-positioned and clamped so it never runs off a narrow screen.
export default function InfoTip({ label, children }) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState(null)
  const btnRef = useRef(null)
  const tipRef = useRef(null)
  // Focus fires between pointerdown and click, so remember the state the
  // tip had before this tap; otherwise focus opens it and click shuts it.
  const gesture = useRef({ pointerType: '', wasOpen: false })
  const id = useId()

  const onPointerDown = (e) => {
    gesture.current = { pointerType: e.pointerType, wasOpen: open }
  }
  const onClick = () => {
    const { pointerType, wasOpen } = gesture.current
    gesture.current = { pointerType: '', wasOpen: false }
    if (pointerType === 'mouse') setOpen(true)
    else if (pointerType) setOpen(!wasOpen)
    else setOpen((v) => !v) // keyboard Enter / Space
  }

  useLayoutEffect(() => {
    if (!open || !btnRef.current || !tipRef.current) return
    const b = btnRef.current.getBoundingClientRect()
    const t = tipRef.current.getBoundingClientRect()
    const margin = 8
    const left = Math.min(
      Math.max(b.left + b.width / 2 - t.width / 2, margin),
      window.innerWidth - t.width - margin,
    )
    const below = b.bottom + margin
    const top = below + t.height > window.innerHeight - margin ? b.top - t.height - margin : below
    setPos({ left, top })
  }, [open])

  useEffect(() => {
    if (!open) return undefined
    const close = () => setOpen(false)
    const onKey = (e) => {
      if (e.key === 'Escape') setOpen(false)
    }
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    document.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <span className="infotip" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button
        ref={btnRef}
        type="button"
        className="infotip-btn"
        aria-label={label}
        aria-describedby={open ? id : undefined}
        aria-expanded={open}
        onPointerDown={onPointerDown}
        onClick={onClick}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
      >
        i
      </button>
      {open && (
        <span
          ref={tipRef}
          id={id}
          role="tooltip"
          className="infotip-text"
          style={pos ? { left: pos.left, top: pos.top } : { visibility: 'hidden', left: 0, top: 0 }}
        >
          {children}
        </span>
      )}
    </span>
  )
}
