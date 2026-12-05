import { fmt } from './format'

// The frozen agent's one-shot test result (the footer numbers), explained.
const ROWS = [
  {
    key: 'operational_macro_f1', label: 'Intent F1 (operational)', kind: 'score',
    meaning: (v) => `Names the right intent more often than not, but not reliably (1.00 is perfect; ${fmt.score(v)} is moderate).`,
  },
  {
    key: 'recall@5', label: 'Recall@5', kind: 'rate',
    meaning: (v) => `For ${fmt.rate(v)} of messages, a past case of the right type was among the 5 found. Weak.`,
  },
  {
    key: 'reply_quality', label: 'Reply quality', kind: 'outOf15',
    meaning: () => 'The replies themselves read well to the LLM judge. The strongest result.',
  },
  {
    key: 'safe_automation_coverage', label: 'Safe automation coverage', kind: 'rate',
    meaning: (v) => `Only ${fmt.rate(v)} of messages were answered automatically, safely and well. Low.`,
  },
  {
    key: 'unsafe_automation_rate', label: 'Unsafe automation', kind: 'rate',
    meaning: (v) => `${fmt.rate(v)} of messages were answered by the agent although the independent judge said a person should take them. The main weakness: this agent never escalated.`,
  },
]

const show = (kind, v) => (kind === 'outOf15' ? `${fmt.score(v)} / 15` : fmt[kind](v))
const range = (kind, ci) =>
  ci ? `${kind === 'outOf15' ? fmt.score(ci[0]) : fmt[kind](ci[0])} – ${kind === 'outOf15' ? fmt.score(ci[1]) : fmt[kind](ci[1])}` : null

export default function TestResult({ test }) {
  return (
    <>
      <p className="eval-note eval-note-top">
        The numbers in the footer: the one-time result on {test.n} held-back test
        messages, for the frozen <code>{test.agent}</code> agent from the notebooks
        (it answered every message itself). The demo runs a newer pipeline,
        so treat these as the baseline it has to beat.
      </p>
      <dl className="test-list">
        {ROWS.filter((r) => test.metrics[r.key]).map((r) => {
          const { value, ci } = test.metrics[r.key]
          const span = range(r.kind, ci)
          return (
            <div key={r.key} className="test-row">
              <dt>{r.label}</dt>
              <dd className="test-value">
                {show(r.kind, value)}
                {span && <span className="test-ci">95% range {span}</span>}
              </dd>
              <dd className="test-meaning">{r.meaning(value)}</dd>
            </div>
          )
        })}
      </dl>
    </>
  )
}
