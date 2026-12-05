import { REASON_SHORT, listTopics } from '../../escalation'
import { CATEGORY_LABEL, CATEGORY_ORDER, failureText } from './format'

const ROUTE_WORD = { escalate: 'Person', auto: 'Auto reply', any: 'Either' }

function expected(s) {
  const intents = s.expected_intents ?? []
  return (
    <>
      {ROUTE_WORD[s.expected_route] ?? s.expected_route}
      {intents.length > 0 && (
        <span className="sc-sub">intent {intents.map((i) => <code key={i}>{i}</code>)}</span>
      )}
    </>
  )
}

function got(s) {
  if (s.error) return 'Request failed'
  if (!s.escalated) {
    return (
      <>
        Auto reply <span className="sc-sub">intent <code>{s.intent}</code></span>
      </>
    )
  }
  const topics = listTopics(s.sensitive_topics)
  const reason = REASON_SHORT[s.escalation_reason] ?? s.escalation_reason
  return (
    <>
      Person <span className="sc-sub">{reason}{topics ? `: ${topics}` : ''}</span>
    </>
  )
}

// Failures first, then by category, keeping the suite's order inside each.
function ordered(results) {
  const rank = (s) => (s.passed ? 1 : 0) * 10 + Math.max(CATEGORY_ORDER.indexOf(s.category), 0)
  return results.map((s, i) => ({ s, i }))
    .sort((a, b) => rank(a.s) - rank(b.s) || a.i - b.i)
    .map(({ s }) => s)
}

export default function ScenarioTable({ scenarios }) {
  const byCategory = CATEGORY_ORDER.map((c) => {
    const rows = scenarios.results.filter((s) => s.category === c)
    return { c, total: rows.length, passed: rows.filter((s) => s.passed).length }
  }).filter((x) => x.total > 0)

  return (
    <>
      <p className="sc-summary">
        {byCategory.map(({ c, total, passed }) => (
          <span key={c}>
            {CATEGORY_LABEL[c] ?? c} <b>{passed}/{total}</b>
          </span>
        ))}
      </p>
      <table className="scenarios">
        <caption className="sr-only">Scenario results, failures first</caption>
        <thead>
          <tr>
            <th scope="col">Result</th>
            <th scope="col">Message</th>
            <th scope="col">Type</th>
            <th scope="col">Expected</th>
            <th scope="col">Got</th>
          </tr>
        </thead>
        <tbody>
          {ordered(scenarios.results).map((s) => (
            <tr key={s.id} className={s.passed ? 'pass' : 'fail'}>
              {/* One block per cell: on phones the cell is a label/value grid. */}
              <td data-label="Result">
                <div className={`sc-status ${s.passed ? 'pass' : 'fail'}`}>
                  <span aria-hidden="true">{s.passed ? '✓' : '✗'}</span> {s.passed ? 'Pass' : 'Fail'}
                </div>
              </td>
              <td data-label="Message" className="sc-message"><div>{s.message}</div></td>
              <td data-label="Type"><div>{CATEGORY_LABEL[s.category] ?? s.category}</div></td>
              <td data-label="Expected"><div>{expected(s)}</div></td>
              <td data-label="Got">
                <div>
                  {got(s)}
                  {!s.passed && s.failures?.length > 0 && (
                    <ul className="sc-failures">
                      {s.failures.map((f) => <li key={f}>{failureText(f)}</li>)}
                    </ul>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
