import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Download, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, type Batch, type Page, type User } from '../api'
import { day, Loading, money, percent, plural, RiskTag, Scale, Title, usePurpose } from '../ui'

export default function Loans({ user }: { user: User }) {
  const [params, setParams] = useSearchParams()
  const [text, setText] = useState(params.get('q') ?? '')
  const navigate = useNavigate()
  const purpose = usePurpose()
  const query = params.toString()
  const { data, error, refetch, isPlaceholderData } = useQuery({ queryKey: ['loans', query], queryFn: () => api<Page>('/assessments?' + query), placeholderData: keepPreviousData })
  const batches = useQuery({ queryKey: ['batches'], queryFn: () => api<Batch[]>('/batches') })

  function set(key: string, value: string) {
    setParams((old) => {
      const next = new URLSearchParams(old)
      if (value) next.set(key, value)
      else next.delete(key)
      if (key !== 'page') next.delete('page')
      return next
    }, { replace: key === 'q' })
  }
  useEffect(() => {
    if (text === (params.get('q') ?? '')) return
    const timer = setTimeout(() => set('q', text), 250)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text])

  const filtered = ['q', 'risk', 'decision', 'batch'].some((k) => params.get(k))
  const pick = (key: string, label: string, options: [string, string][]) => (
    <select aria-label={label} value={params.get(key) ?? ''} onChange={(e) => set(key, e.target.value)}>{options.map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select>
  )
  const unit = data?.items.some((r) => r.outcome)
  return (
    <>
      <Title note={data ? plural(data.total, 'loan') + (filtered ? ' match' + (data.total === 1 ? 'es' : '') : '') : ' '}
        action={data?.total ? <a className="button" href={'/api/assessments.csv?' + query.replace(/&?(page|sort)=[^&]*/g, '')} download><Download size={18} />Download CSV</a> : undefined}>Loans</Title>
      <div className="filters">
        <label className="search"><Search size={18} aria-hidden /><input type="search" placeholder="Find an applicant or purpose" aria-label="Find an applicant or purpose" value={text} onChange={(e) => setText(e.target.value)} /></label>
        {pick('risk', 'Risk', [['', 'Any risk'], ['low', 'Low risk'], ['medium', 'Medium risk'], ['high', 'High risk']])}
        {pick('decision', 'Decision', [['', 'Any decision'], ['open', 'Waiting'], ['approved', 'Approved'], ['declined', 'Declined']])}
        {!!batches.data?.length && pick('batch', 'Upload', [['', 'All uploads'], ...batches.data.map((b): [string, string] => [String(b.id), b.name])])}
        {pick('sort', 'Order', [['', 'Newest first'], ['riskiest', 'Riskiest first'], ['safest', 'Safest first'], ['largest', 'Largest first']])}
      </div>
      {!data ? <Loading error={error} retry={refetch} /> : !data.items.length ? (
        <div className="empty">
          {filtered ? <><p>No loans match.</p><button onClick={() => { setText(''); setParams({}) }}>Show all loans</button></> : <><p>No loans yet.</p><Link className="button primary" to="/assess">Assess a loan</Link></>}
        </div>
      ) : (
        <>
          <div className={isPlaceholderData ? 'panel table busy' : 'panel table'}>
            <table>
              <thead><tr><th>Applicant</th><th className="num">Amount</th><th>Chance of default</th><th>Risk</th><th>Decision</th>{unit && <th>What happened</th>}<th>Assessed</th></tr></thead>
              <tbody>
                {data.items.map((r) => (
                  <tr key={r.id} onClick={() => navigate(`/loans/${r.id}`)}>
                    <td><Link to={`/loans/${r.id}`} onClick={(e) => e.stopPropagation()}>{r.applicant}</Link><small>{purpose(r.purpose)}</small></td>
                    <td className="num" data-label="Amount">{money(r.amount)}</td>
                    <td data-label="Chance of default"><span className="reading">{percent(r.probability)}<Scale p={r.probability} user={user} /></span></td>
                    <td data-label="Risk"><RiskTag risk={r.risk} /></td>
                    <td data-label="Decision">{r.decision ? (r.decision === 'approved' ? 'Approved' : 'Declined') : <span className="muted">Waiting</span>}</td>
                    {unit && <td data-label="What happened">{r.outcome ?? ''}</td>}
                    <td data-label="Assessed" className="muted">{day(r.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.pages > 1 && (
            <nav className="pages" aria-label="Pages">
              <button disabled={data.page <= 1} onClick={() => set('page', String(data.page - 1))}>Previous</button>
              <span>Page {data.page} of {data.pages}</span>
              <button disabled={data.page >= data.pages} onClick={() => set('page', String(data.page + 1))}>Next</button>
            </nav>
          )}
        </>
      )}
    </>
  )
}
