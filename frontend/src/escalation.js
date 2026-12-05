// Plain-words explanation of the routing decision returned by POST /classify.
// Rule codes come from src/support_agent/escalation/policy.py.

const fmt = (v) => (Number.isFinite(v) ? v.toFixed(2) : '—')

// Topic names from src/support_agent/escalation/sensitive.py.
const TOPIC_WORDS = {
  safety: 'personal safety',
  medical: 'a health problem',
  accessibility: 'accessibility',
  legal: 'legal action',
  payment_dispute: 'a payment dispute or penalty',
  consequential_loss: 'costs Delay Repay doesn’t cover (hotel, taxi, flights)',
  personal_data: 'personal data',
  written_commitment: 'a request for a written promise',
  formal_complaint: 'a formal complaint',
}

// Short names for escalation rule codes (Evaluation tab).
export const REASON_SHORT = {
  force: 'forced',
  classifier_failed: 'classifier gave no usable answer',
  sensitive_content: 'sensitive content',
  intent_other_or_ambiguous: 'other or ambiguous intent',
  corpus_coverage_zero: 'no past cases for this intent',
  low_calibrated_confidence: 'low confidence',
  low_margin: 'top two intents too close',
}

export function listTopics(topics = []) {
  const words = topics.map((t) => TOPIC_WORDS[t] ?? t)
  if (words.length <= 1) return words[0] ?? ''
  return `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`
}

export function routingSummary(result) {
  const cfg = result.escalation_config ?? {}
  const cal = result.confidence_calibrated ?? 0
  const margin = (result.confidence ?? 0) - (result.alternative_confidence ?? 0)
  const intent = result.intent

  if (!result.escalated) {
    return {
      title: 'Auto-handled',
      detail:
        `Passed every escalation check: calibrated confidence ${fmt(cal)} (needs ${fmt(cfg.tau_c)}), ` +
        `margin ${fmt(margin)} (needs ${fmt(cfg.tau_m)}).`,
      rule: null,
    }
  }

  const reason = result.escalation_reason
  const topics = listTopics(result.sensitive_topics)
  const detail = {
    force: 'Force escalate was switched on for this run.',
    classifier_failed:
      'The intent model didn’t return a usable answer for this message, so a person takes it.' +
      (topics ? ` It also mentions ${topics}.` : ''),
    sensitive_content: `The message mentions ${topics}, which a person should handle.`,
    intent_other_or_ambiguous: `The message doesn't fit one supported intent (classified as ${intent}).`,
    corpus_coverage_zero: `There are no past GWRHelp cases for ${intent} to draw on.`,
    low_calibrated_confidence:
      `The classifier isn't confident enough: calibrated ${fmt(cal)}, needs ${fmt(cfg.tau_c)}.`,
    low_margin:
      `The top two intents are too close: margin ${fmt(margin)}, needs ${fmt(cfg.tau_m)}.`,
  }[reason]

  return {
    title: 'Escalated to a human',
    detail: detail ?? 'An escalation rule fired.',
    rule: reason || null,
  }
}
