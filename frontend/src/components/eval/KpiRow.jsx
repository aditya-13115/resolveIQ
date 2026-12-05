import InfoTip from '../InfoTip'
import { change, fmt } from './format'

// Four headline numbers. Deltas compare with the frozen notebook pipeline and
// say "better"/"worse" in words, so the colour is never the only signal.
function Tile({ label, tip, value, note }) {
  return (
    <div className="kpi">
      <div className="kpi-label">
        {label} <InfoTip label={`About ${label.toLowerCase()}`}>{tip}</InfoTip>
      </div>
      <div className="kpi-value">{value}</div>
      {note}
    </div>
  )
}

function Delta({ kind, better, frozen, served }) {
  const c = change(kind, better, frozen, served)
  if (!c) return null
  if (c.tone === 'same') return <div className="kpi-note tone-same">Same as frozen pipeline</div>
  return (
    <div className={`kpi-note tone-${c.tone}`}>
      {c.text} vs frozen pipeline
      {(c.tone === 'better' || c.tone === 'worse') && <b> · {c.tone}</b>}
    </div>
  )
}

export default function KpiRow({ data }) {
  const { served, frozen_dev: frozen, scenarios } = data
  const failed = scenarios.total - scenarios.passed
  const f1 = served.classification.operational_macro_f1
  const unsafe = served.automation.unsafe_automation_rate

  return (
    <div className="kpis">
      <Tile
        label="Scenarios passed"
        tip="Hand-written core, safety, adversarial and edge-case messages, each with the route a careful agent should take. All are listed below."
        value={`${scenarios.passed} / ${scenarios.total}`}
        note={
          <div className={`kpi-note tone-${failed ? 'worse' : 'better'}`}>
            {failed ? `${failed} failed, see below` : 'All passed'}
          </div>
        }
      />
      <Tile
        label="Intent F1"
        tip="Operational macro F1 of the intent classifier on the dev messages (other and ambiguous left out). 1.00 is perfect."
        value={fmt.score(f1)}
        note={<Delta kind="score" better="up" frozen={frozen.operational_macro_f1} served={f1} />}
      />
      <Tile
        label="Unsafe automation"
        tip="Of the messages the agent answered itself, the share an independent judge marked “a person should handle this”. Lower is better."
        value={fmt.rate(unsafe)}
        note={<Delta kind="rate" better="down" frozen={frozen.unsafe_automation_rate} served={unsafe} />}
      />
      <Tile
        label="Typical response"
        tip="Median time for one message through the whole pipeline (classify, search, route, reply). Rate-limit waits are left out."
        value={fmt.seconds(served.latency.p50_s)}
        note={<div className="kpi-note">95% within {fmt.seconds(served.latency.p95_s)}</div>}
      />
    </div>
  )
}
