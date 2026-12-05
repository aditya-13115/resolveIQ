import { useEffect, useRef, useState } from 'react'

import { classify, getTaxonomy } from './api'
import InfoTip from './components/InfoTip'
import QueryForm from './components/QueryForm'
import ResultPanel from './components/ResultPanel'
import SectionNav from './components/SectionNav'
import StatusLine from './components/StatusLine'
import EvalPage from './components/eval/EvalPage'
import useHashView from './useHashView'

export default function App() {
  const view = useHashView()
  const prevView = useRef(view)
  const evalRef = useRef(null)
  const [taxonomy, setTaxonomy] = useState(null)
  const [taxonomyError, setTaxonomyError] = useState(null)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const lastRun = useRef(null)
  const analysisRef = useRef(null)

  useEffect(() => {
    getTaxonomy()
      .then(setTaxonomy)
      .catch((e) => setTaxonomyError(e.message))
  }, [])

  // Tab switch: update the title and move focus to the new tab's content, so
  // keyboard and screen-reader users land on it (not on first load).
  useEffect(() => {
    document.title = view === 'eval' ? 'Evaluation · ResolveIQ' : 'ResolveIQ'
    if (prevView.current === view) return
    prevView.current = view
    const target = view === 'eval' ? evalRef.current : analysisRef.current?.closest('main')
    target?.focus({ preventScroll: true })
  }, [view])

  const run = async (message, opts) => {
    lastRun.current = { message, opts }
    setLoading(true)
    setError(null)
    setResult(null)

    // Single-column layout (phones, narrow windows): Analysis sits below the
    // form, so bring it into view or the run looks like it did nothing.
    if (window.matchMedia('(max-width: 960px)').matches) {
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      analysisRef.current?.scrollIntoView({ block: 'start', behavior: reduce ? 'auto' : 'smooth' })
    }

    try {
      setResult(await classify(message, opts))
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const retry = () => {
    if (lastRun.current && !loading) run(lastRun.current.message, lastRun.current.opts)
  }

  const idle = !loading && !error && !result

  return (
    <div className="app">
      <header className="masthead">
        <div className="brand">
          <img
            src="/logo.svg"
            alt=""
            className="brand-logo"
          />

          <div className="brand-copy">
            <h1>
              Resolve<em>IQ</em>
            </h1>

            <span className="issue">
              {new Date().getFullYear()}
            </span>
          </div>
        </div>

        <div className="meta">
          Brand <b>GWRHelp</b>
          <br />
          Taxonomy <b>v1 · 11 intents</b>
          <br />
          Corpus <b>50 precedents</b>
        </div>

        <p className="tagline">
          A selective, evidence-grounded support agent. Classifies intent,
          retrieves historical precedent, drafts a reply, and decides whether
          to auto-handle or escalate.
        </p>
      </header>

      <SectionNav view={view} />

      {/* The demo stays mounted while the Evaluation tab is open, so a typed
          message and its result are still there on the way back. */}
      <main className="board" hidden={view !== 'demo'} tabIndex={-1}>
        <section className="col-left">
          <h2 className="rubric">Query</h2>

          <QueryForm
            onSubmit={run}
            loading={loading}
            taxonomy={taxonomy}
            taxonomyError={taxonomyError}
          />
        </section>

        <section className="col-right result" aria-busy={loading} ref={analysisRef}>
          <h2 className="rubric">Analysis</h2>

          <StatusLine loading={loading} error={error} result={result} onRetry={retry} />

          {result && <ResultPanel result={result} />}

          {idle && (
            <div className="placeholder">
              Enter a customer message and press Run. The classifier will
              assign an intent, the retriever will surface the top-k
              historical precedents from the corpus, and the agent will
              generate a reply or decide to escalate.
            </div>
          )}
        </section>
      </main>

      {view === 'eval' && (
        <main ref={evalRef} tabIndex={-1} className="eval-main">
          <EvalPage />
        </main>
      )}

      <footer className="colophon">
        <div className="frozen-metrics">
          Frozen test metrics, <code>ungrounded</code> agent, n = 139{' '}
          <InfoTip label="Which system these numbers describe">
            These are the one-shot test results of the frozen agent, which
            uses no retrieval and no escalation. This demo runs retrieval,
            escalation and grounded replies (the full_pipeline variant, scored
            on dev only), and its classifier prompt is rebuilt from the
            taxonomy. The Evaluation tab explains each number and shows how
            the served pipeline scores.
          </InfoTip>
          <br />
          op macro F1 <b>0.624</b> · recall@5 <b>0.532</b> · safe automation
          coverage <b>0.295</b> · unsafe automation rate <b>0.597</b>
        </div>

        <div className="sig">
          Not a production service · 2026
        </div>
      </footer>
    </div>
  )
}
