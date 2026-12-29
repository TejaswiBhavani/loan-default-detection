import { useQuery } from '@tanstack/react-query'
import { FileUp, Plus } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, type Overview as Data, type Risk, type User } from '../api'
import { Columns } from '../charts'
import { Loading, percent, plural, RiskTag, Scale, shortMoney, Title, usePurpose } from '../ui'

const LEVELS: Risk[] = ['low', 'medium', 'high']

export default function Overview({ user }: { user: User }) {
  const purpose = usePurpose()
  const { data, error, refetch } = useQuery({ queryKey: ['overview'], queryFn: () => api<Data>('/overview') })
  if (!data) return <Loading error={error} retry={refetch} />

  if (!data.total) return (
    <>
      <Title>Overview</Title>
      <div className="empty start">
        <h2>Nothing assessed yet</h2>
        <p className="muted">Assess one application, or upload a CSV file with many. There is a file of 300 real loans to try.</p>
        <p><Link className="button primary" to="/assess"><Plus size={18} />Assess a loan</Link> <Link className="button" to="/upload"><FileUp size={18} />Upload a file</Link></p>
      </div>
    </>
  )

  const tone = (i: number): Risk => ((i + 1) * 5 <= user.low_below ? 'low' : i * 5 >= user.high_from ? 'high' : 'medium')
  const expected = LEVELS.reduce((sum, l) => sum + data.levels[l].expected_defaults, 0)
  const known = LEVELS.filter((l) => data.known[l])
  const decided = data.decisions.approved + data.decisions.declined
  return (
    <>
      <Title action={<Link className="button primary" to="/assess"><Plus size={18} />Assess a loan</Link>}
        note={`About ${Math.round(expected)} of these ${plural(data.total, 'loan')} can be expected to default. ${decided ? `${decided} decided, ${data.decisions.open} waiting.` : 'None decided yet.'}`}>Overview</Title>
      <div className="levels">
        {LEVELS.map((l) => (
          <Link key={l} to={`/loans?risk=${l}`} className={l}>
            <RiskTag risk={l} />
            <strong>{data.levels[l].loans}</strong>
            <span>{shortMoney(data.levels[l].amount)} requested</span>
          </Link>
        ))}
      </div>
      <div className="split">
        <section className="panel">
          <h2>Where the loans fall</h2>
          <Columns name="Number of loans by chance of default" format={(n) => String(Math.round(n))} axis="Chance of default, percent"
            bars={data.histogram.map((n, i) => ({ label: i === 11 ? '55+' : `${i * 5}`, value: n, tone: tone(i), tip: <><strong>{plural(n, 'loan')}</strong><br />{i === 11 ? '55% or more' : `${i * 5} to ${i * 5 + 5}%`}</> }))} />
          <p className="legend">{LEVELS.map((l) => <RiskTag key={l} risk={l} />)}</p>
        </section>
        <section className="panel">
          <h2>Waiting for a decision</h2>
          {data.waiting.length ? (
            <ul className="waiting">
              {data.waiting.map((r) => (
                <li key={r.id}><Link to={`/loans/${r.id}`}><span><strong>{r.applicant}</strong>{shortMoney(r.amount)}, {purpose(r.purpose).toLowerCase()}</span><span className="reading">{percent(r.probability)}<Scale p={r.probability} user={user} /></span></Link></li>
              ))}
            </ul>
          ) : <p className="muted">Every loan has a decision.</p>}
          {data.decisions.open > data.waiting.length && <Link to="/loans?decision=open">See all {data.decisions.open}</Link>}
        </section>
      </div>
      {known.length > 0 && (
        <section className="panel">
          <h2>Was the estimate right?</h2>
          <p className="muted">These loans are finished, so we know how they ended. The model did not see that.</p>
          <div className="known">
            {known.map((l) => {
              const k = data.known[l]!
              return <div key={l}><RiskTag risk={l} /><strong>{percent(k.defaulted / k.loans, 0)}</strong><span>{k.defaulted} of {plural(k.loans, 'loan')} defaulted</span></div>
            })}
          </div>
        </section>
      )}
    </>
  )
}
