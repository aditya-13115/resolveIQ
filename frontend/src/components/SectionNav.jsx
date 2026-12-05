// Tabs under the masthead. Plain links to hash URLs, so each tab has its own
// address and the Back button moves between them.
const TABS = [
  { view: 'demo', href: '#/', label: 'Demo' },
  { view: 'eval', href: '#/eval', label: 'Evaluation' },
]

export default function SectionNav({ view }) {
  return (
    <nav className="tabs" aria-label="Sections">
      {TABS.map((t) => (
        <a key={t.view} href={t.href} aria-current={view === t.view ? 'page' : undefined}>
          {t.label}
        </a>
      ))}
    </nav>
  )
}
