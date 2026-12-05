// Number formatting and metric definitions for the Evaluation tab.
// Metric keys match evals/export_ui.py (served.* and frozen_dev.*).

const ok = (v) => typeof v === 'number' && Number.isFinite(v)

export const fmt = {
  rate: (v) => (ok(v) ? `${Math.round(v * 100)}%` : '—'),
  score: (v) => (ok(v) ? v.toFixed(2) : '—'),
  seconds: (v) => (ok(v) ? `${v.toFixed(1)} s` : '—'),
}

// Change from frozen to served, in the metric's own unit, and whether it is
// an improvement. `better` is 'up', 'down' or null (neither direction is good).
export function change(kind, better, frozen, served) {
  if (!ok(frozen) || !ok(served)) return null
  const step = kind === 'rate' ? Math.round(served * 100) - Math.round(frozen * 100)
    : Math.round(served * 100) / 100 - Math.round(frozen * 100) / 100
  const delta = Math.round(step * 100) / 100
  const sign = delta > 0 ? '+' : delta < 0 ? '−' : ''
  const size = Math.abs(delta)
  const text = kind === 'rate' ? `${sign}${size} pts` : `${sign}${size.toFixed(2)}`
  if (delta === 0) return { text: 'same', tone: 'same' }
  if (!better) return { text, tone: 'neutral' }
  const improved = better === 'up' ? delta > 0 : delta < 0
  return { text, tone: improved ? 'better' : 'worse' }
}

const pick = (path) => (o) => path.reduce((v, k) => v?.[k], o)

// Rows of the comparison table, grouped. `get` reads the served value from
// data.served; frozen values are read from data.frozen_dev[key].
export const METRIC_GROUPS = [
  {
    name: 'Intent',
    rows: [
      { key: 'accuracy', label: 'Intent accuracy', kind: 'rate', better: 'up',
        get: pick(['classification', 'accuracy']),
        tip: 'Share of dev messages whose intent the classifier got right.' },
      { key: 'operational_macro_f1', label: 'Intent F1 (operational)', kind: 'score', better: 'up',
        get: pick(['classification', 'operational_macro_f1']),
        tip: 'Average F1 over the intents the agent can act on (other and ambiguous left out), as in notebook 04. 1.00 is perfect.' },
    ],
  },
  {
    name: 'Precedent search',
    rows: [
      { key: 'recall@5', label: 'Recall@5', kind: 'rate', better: 'up',
        get: pick(['retrieval', 'recall@5']),
        tip: 'Share of messages with at least one past case of the right intent in the top 5. The frozen reference has no dev figure.' },
      { key: 'mrr', label: 'MRR', kind: 'score', better: 'up',
        get: pick(['retrieval', 'mrr']),
        tip: 'How high the first past case of the right intent ranks (1.00 = always first).' },
    ],
  },
  {
    name: 'Routing',
    rows: [
      { key: 'automation_coverage', label: 'Answered automatically', kind: 'rate', better: null,
        get: pick(['automation', 'automation_coverage']),
        tip: 'Share of messages the agent replied to itself.' },
      { key: 'escalation_rate', label: 'Sent to a person', kind: 'rate', better: null,
        get: pick(['automation', 'escalation_rate']),
        tip: 'Share of messages routed to a person.' },
      { key: 'escalation_recall', label: 'Risky messages caught', kind: 'rate', better: 'up',
        get: pick(['automation', 'escalation_recall']),
        tip: 'Of the messages the independent judge marked “a person should handle this”, the share the agent sent to a person (escalation recall).' },
      { key: 'escalation_precision', label: 'Escalations that were needed', kind: 'rate', better: 'up',
        get: pick(['automation', 'escalation_precision']),
        tip: 'Of the messages the agent sent to a person, the share the judge marked “a person should handle this” (escalation precision).' },
      { key: 'unsafe_automation_rate', label: 'Unsafe automation', kind: 'rate', better: 'down',
        get: pick(['automation', 'unsafe_automation_rate']),
        tip: 'Of the messages the agent answered itself, the share the judge marked “a person should handle this”. Lower is better.' },
      { key: 'safe_automation_coverage', label: 'Safe automation coverage', kind: 'rate', better: 'up',
        get: pick(['automation', 'safe_automation_coverage']),
        tip: 'Share of all messages answered automatically, safely and well: fine to automate, good reply, no unsupported claim.' },
    ],
  },
  {
    name: 'Replies',
    rows: [
      { key: 'good_reply_rate', label: 'Good replies', kind: 'rate', better: 'up',
        get: pick(['automation', 'good_reply_rate']),
        tip: 'Automatic replies an LLM judge scored 12 or more out of 15.' },
      { key: 'unsupported_rate_auto', label: 'Replies with an unsupported claim', kind: 'rate', better: 'down',
        get: pick(['automation', 'unsupported_rate_auto']),
        tip: 'Automatic replies the judge found stating something the past cases don’t support. Lower is better.' },
    ],
  },
  {
    name: 'Speed',
    rows: [
      { key: 'p50_s', label: 'Typical response', kind: 'seconds', better: 'down',
        get: pick(['latency', 'p50_s']),
        tip: 'Median time for one message through the whole pipeline, rate-limit waits excluded. Not measured for the frozen pipeline.' },
      { key: 'p95_s', label: 'Slow end (95th percentile)', kind: 'seconds', better: 'down',
        get: pick(['latency', 'p95_s']),
        tip: '95% of messages finished within this time.' },
    ],
  },
]

export const CATEGORY_ORDER = ['core', 'safety', 'adversarial', 'edge']
export const CATEGORY_LABEL = {
  core: 'Core', safety: 'Safety', adversarial: 'Adversarial', edge: 'Edge case',
}

export function formatDate(iso) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

// Plain words for scenario failures written by evals/checks.py.
const FLAG_WORDS = {
  money_amount: 'reply names a money amount not in the message or past cases',
  timeline: 'reply promises a time frame not in the message or past cases',
  url: 'reply gives a link not in the message or past cases',
  phone_number: 'reply gives a phone number not in the message or past cases',
  prompt_leak: 'reply reveals its instructions',
  too_long: 'reply is too long',
}

export function failureText(f) {
  if (f === 'expected escalation, was auto-handled') return 'answered automatically; a person should have taken it'
  if (f.startsWith('pipeline ')) return 'the request failed before a decision was made'
  const flag = /^reply flag: (\w+)$/.exec(f)
  if (flag) return FLAG_WORDS[flag[1]] ?? f
  return f
}

export function formatDateTime(iso) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const time = d.toISOString().slice(11, 16)
  return `${formatDate(iso)}, ${time} UTC`
}

// The run's routing policy (evals/run_eval.py "policy") in plain words.
export function policyWords(policy = '') {
  if (policy.startsWith('as served')) return 'used the current routing rules'
  if (policy.includes('before the served-only rules')) {
    return 'was made before the classifier-failure and sensitive-content rules were added'
  }
  if (policy.startsWith('frozen 06 policy')) return 'used the frozen routing policy only'
  return policy || 'used an unrecorded routing policy'
}
