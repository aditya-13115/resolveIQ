import InfoTip from './InfoTip'
import { routingSummary } from '../escalation'

function Line({ tone, role = 'status', title, detail, tip, onRetry }) {
  return (
    <div className={`status-line ${tone}`} role={role}>
      <span className="status-dot" aria-hidden="true" />
      <div className="status-copy">
        <b>
          {title}
          {tip && <> <InfoTip label="About this result">{tip}</InfoTip></>}
        </b>
        {detail && <span className="status-detail">{detail}</span>}
        {onRetry && (
          <button type="button" className="btn-retry" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    </div>
  )
}

// One line at the top of Analysis that always says what happened.
export default function StatusLine({ loading, error, result, onRetry }) {
  if (loading) {
    return (
      <Line
        tone="running"
        title="Running the agent…"
        detail="Classify → retrieve → route → generate. Usually a few seconds."
      />
    )
  }
  if (error) {
    return <Line tone="error" role="alert" title="The agent couldn't run" detail={error} onRetry={onRetry} />
  }
  if (!result) return null

  const summary = routingSummary(result)
  if (!result.escalated && result.api_status !== 'ok') {
    return (
      <Line
        tone="warn"
        title="Routed to auto-handle, but no reply was generated"
        detail="The reply model didn't answer after 3 tries. The classification and routing below are still valid."
        onRetry={onRetry}
      />
    )
  }
  return (
    <Line
      tone={result.escalated ? 'escalated' : 'auto'}
      title={summary.title}
      detail={summary.detail}
      tip={summary.rule ? `Rule that fired: ${summary.rule}` : null}
    />
  )
}
