import { fmt } from './format'

// F1 per intent as a meter list: one hue, best first, every value printed.
export default function IntentMeters({ classification }) {
  const rows = [...classification.per_intent].sort((a, b) => b.f1 - a.f1 || b.support - a.support)
  const support = Object.fromEntries(rows.map((r) => [r.intent, r.support]))
  const mixup = classification.top_confusions?.[0]

  return (
    <>
      <ul className="meters">
        {rows.map((r) => (
          <li key={r.intent} className="meter-row">
            <span className="meter-name">
              <code>{r.intent}</code> <span className="meter-n">{r.support} msg</span>
            </span>
            <span className="meter-track" aria-hidden="true">
              <span className="meter-fill" style={{ width: `${Math.max(r.f1 * 100, 0.5)}%` }} />
            </span>
            <span className="meter-value">{fmt.score(r.f1)}</span>
          </li>
        ))}
      </ul>
      {mixup && (
        <p className="eval-note">
          Most common mix-up: <code>{mixup.true}</code> read as <code>{mixup.pred}</code>{' '}
          ({mixup.n} of {support[mixup.true] ?? '?'} messages).
        </p>
      )}
    </>
  )
}
