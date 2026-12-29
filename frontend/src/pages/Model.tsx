import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Card, type User } from '../api'
import { Columns } from '../charts'
import { count, Loading, percent, Title } from '../ui'

export default function Model({ user }: { user: User }) {
  const { data, error, refetch } = useQuery({ queryKey: ['model'], queryFn: () => api<Card>('/model'), staleTime: Infinity })
  const [cut, setCut] = useState(user.low_below)
  if (!data) return <Loading error={error} retry={refetch} />
  const m = data.metrics
  const at = data.cuts.find((c) => c.cut === cut) ?? data.cuts[0]!
  const { usual, low_score: weak } = data.second_lender
  return (
    <>
      <Title note={`Judged on ${count(data.loans.test)} real loans it had never seen, all issued after the ones it learned from.`}>How good is it?</Title>
      <section className="panel">
        <h2>Loans it calls riskier really do default more often</h2>
        <p className="muted">The unseen loans in ten equal groups, safest to riskiest. Columns show what happened; the line shows what the model expected.</p>
        <Columns name="Share of loans that defaulted, by group" height={280} axis="Group, from safest to riskiest" format={(n) => percent(n, 0)}
          bars={data.groups.map((g, i) => ({ label: String(i + 1), value: g.actual, marker: g.predicted, tip: <><strong>{percent(g.actual)} defaulted</strong><br />{percent(g.predicted)} expected<br />{count(g.loans)} loans</> }))} />
        <p className="legend"><span className="key bar" />Defaulted<span className="key line" />Expected</p>
        <p>It runs a little low: {percent(m.predicted_rate)} expected against {percent(m.default_rate)} in reality, because later loans went worse than earlier ones.</p>
      </section>
      <section className="panel">
        <h2>What a limit would do</h2>
        <p className="muted">If you only approved loans below a chosen risk, this is what would have happened with the unseen loans.</p>
        <label className="slider"><span>Approve below<output>{cut}%</output></span><input type="range" min={5} max={50} value={cut} onChange={(e) => setCut(Number(e.target.value))} /></label>
        <div className="known">
          <div><strong>{percent(at.share, 0)}</strong><span>of loans approved</span></div>
          <div><strong>{at.default_rate === null ? '–' : percent(at.default_rate)}</strong><span>of those defaulted, against {percent(m.default_rate)} of all loans</span></div>
          <div><strong>{percent(at.caught, 0)}</strong><span>of all defaults avoided</span></div>
        </div>
      </section>
      <div className="split">
        <section className="panel">
          <h2>Compared with simpler ways</h2>
          <p className="muted">Take one loan that defaulted and one that was repaid. How often is the bad one rated riskier? A coin gets 50%.</p>
          <ul className="bars">
            {([['This model', m.auc], ['Simple formula, same data', m.auc_logistic], ['Credit score alone', m.auc_score_only]] as const).map(([name, v], i) => (
              <li key={name}><span>{name}</span><div><i className={i ? 'quiet' : ''} style={{ width: `${(v - 0.5) * 400}%` }} /></div><strong>{percent(v)}</strong></li>
            ))}
          </ul>
          <p className="muted small">Bars start at 50% and end at 75%.</p>
        </section>
        <section className="panel">
          <h2>Year by year</h2>
          <table className="plain-table">
            <thead><tr><th>Issued</th><th className="num">Loans</th><th className="num">Defaulted</th><th className="num">Expected</th><th className="num">Right order</th></tr></thead>
            <tbody>{data.years.map((y) => <tr key={y.year}><td>{y.year}</td><td className="num">{count(y.loans)}</td><td className="num">{percent(y.default_rate)}</td><td className="num">{percent(y.predicted)}</td><td className="num">{percent(y.auc)}</td></tr>)}</tbody>
          </table>
          <p className="muted small">Many loans from 2017 and 2018 were still running when the data ended and are not included, so those years are less certain.</p>
        </section>
      </div>
      <section className="panel prose">
        <h2>Where it falls short</h2>
        <ul>
          <li><strong>It cannot be right about one person.</strong> It knows seven facts about an application. A lost job or an illness is not among them.</li>
          <li><strong>Other lenders differ.</strong> On {count(usual.loans)} loans from another company, Prosper, it put loans in the right order {percent(usual.auc, 0)} of the time, but expected {percent(usual.predicted, 0)} to default where {percent(usual.actual, 0)} did.</li>
          <li><strong>Credit scores below 660 are outside what it learned.</strong> At Prosper it expected {percent(weak.predicted, 0)} of those to default and {percent(weak.actual, 0)} did. So it never calls such a loan low risk.</li>
          <li><strong>It learned from the United States, 2007 to 2014.</strong> It needs new training for another country or for today’s economy.</li>
          <li><strong>It only saw loans that were approved.</strong> Nobody knows how the rejected ones would have gone.</li>
        </ul>
        <h2>What it does not use</h2>
        <p>Age, gender, name, address and state are left out, because they can lead to unfair decisions. The model may still pick up differences between groups in other ways, so this is a project to learn from, not a system for real lending.</p>
        <h2>The data</h2>
        <p>{count(data.loans.train + data.loans.tune + data.loans.test)} loans from Lending Club, issued 2007 to 2018: <a href="https://doi.org/10.5281/zenodo.11295916">Lending Club loan dataset for granting models</a>, licence CC BY 4.0. The model is {data.trees} decision trees (LightGBM), version {data.version}.</p>
      </section>
    </>
  )
}
