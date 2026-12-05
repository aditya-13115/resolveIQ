import InfoTip from '../InfoTip'
import { METRIC_GROUPS, change, fmt } from './format'

// Frozen notebook pipeline vs the served demo, metric by metric, on dev.
export default function CompareTable({ data, runWhen, runRules }) {
  const { served, frozen_dev: frozen } = data

  return (
    <div className="compare-wrap">
      <table className="compare">
        <caption className="sr-only">Frozen pipeline compared with the served demo on the dev split</caption>
        <thead>
          <tr>
            <th scope="col">Metric</th>
            <th scope="col" className="num">
              Frozen{' '}
              <InfoTip label="About the frozen pipeline">
                The notebook-06 full pipeline on the same dev messages: the
                original classifier prompt and the frozen routing policy only.
              </InfoTip>
            </th>
            <th scope="col" className="num">
              Served{' '}
              <InfoTip label="About the served pipeline">
                The demo's API code with its rebuilt classifier prompt, called
                live on {runWhen}. This run {runRules}.
              </InfoTip>
            </th>
            <th scope="col" className="num">Change</th>
          </tr>
        </thead>
        {METRIC_GROUPS.map((g) => (
          <tbody key={g.name}>
            <tr className="group">
              <th scope="rowgroup" colSpan={4}>{g.name}</th>
            </tr>
            {g.rows.map((row) => {
              const s = row.get(served)
              const f = frozen[row.key]
              const c = change(row.kind, row.better, f, s)
              return (
                <tr key={row.key}>
                  <th scope="row">
                    {row.label} <InfoTip label={`About ${row.label.toLowerCase()}`}>{row.tip}</InfoTip>
                  </th>
                  <td className="num">{fmt[row.kind](f)}</td>
                  <td className="num strong">{fmt[row.kind](s)}</td>
                  <td className={`num tone-${c?.tone ?? 'none'}`}>
                    {c ? (
                      <>
                        {c.text}
                        {(c.tone === 'better' || c.tone === 'worse') && (
                          <span className="tone-word"> {c.tone}</span>
                        )}
                      </>
                    ) : '—'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        ))}
      </table>
    </div>
  )
}
