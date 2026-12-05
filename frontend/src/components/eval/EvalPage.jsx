import data from '../../data/eval_results.json'
import InfoTip from '../InfoTip'
import CompareTable from './CompareTable'
import IntentMeters from './IntentMeters'
import KpiRow from './KpiRow'
import ScenarioTable from './ScenarioTable'
import TestResult from './TestResult'
import { formatDateTime, policyWords } from './format'
import './eval.css'

// Evaluation tab: live eval results exported by evals/export_ui.py. The dev
// numbers and the scenarios may come from two runs; each is labelled.
export default function EvalPage() {
  const { run, served, scenarios } = data
  const devWhen = formatDateTime(run.started_at)
  const scWhen = formatDateTime(scenarios.started_at)
  const sameRun = scenarios.run_id === run.id
  const devRules = policyWords(run.policy)
  const scRules = policyWords(scenarios.policy)
  const scored = served.classification.n

  return (
    <div className="eval">
      <h2 className="rubric">Evaluation</h2>
      <p className="eval-lead">
        How the agent behind this demo scores, from live runs: {scored} dev
        messages from the golden set ({devWhen}) and {scenarios.total} hand-written
        scenarios ({sameRun ? 'same run' : scWhen}).{' '}
        {devRules !== scRules && <>The dev run {devRules}; the scenario run {scRules}.{' '}</>}
        <InfoTip label="How this was measured">
          Dev split only. The test split is kept for the one-shot result of the
          frozen agent in the footer, so it is not reused here. “A person should
          handle this” labels come from an independent LLM judge that reads only
          the customer message (checked against a human audit); reply quality
          is scored by a separate LLM judge.
          {run.rows_with_errors > 0 &&
            ` ${run.rows_with_errors} of ${run.rows_total} dev messages failed to run and are left out.`}
          {' '}Sources: runs/eval_harness/{run.id}
          {!sameRun && ` and ${scenarios.run_id}`}.
        </InfoTip>
      </p>

      <KpiRow data={data} />

      <section className="eval-section">
        <h3 className="rubric">Frozen pipeline vs served demo · dev</h3>
        <CompareTable data={data} runWhen={devWhen} runRules={devRules} />
      </section>

      <section className="eval-section">
        <h3 className="rubric">Official test result · frozen agent · n = {data.frozen_test.n}</h3>
        <TestResult test={data.frozen_test} />
      </section>

      <section className="eval-section">
        <h3 className="rubric">Intent F1 by intent · dev</h3>
        <IntentMeters classification={served.classification} />
      </section>

      <section className="eval-section">
        <h3 className="rubric">
          Scenarios · {scenarios.passed} of {scenarios.total} passed
        </h3>
        <ScenarioTable scenarios={scenarios} />
      </section>
    </div>
  )
}
