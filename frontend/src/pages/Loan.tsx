import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Check, RotateCcw, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type ApiError, type Assessment, type Loan as Values, type Score, type User } from '../api'
import { Reasons } from '../charts'
import { day, Loading, Message, money, percent, RISK, RiskTag, Scale, usePurpose } from '../ui'

export default function Loan({ user }: { user: User }) {
  const id = Number(useParams().id)
  const { data, error, refetch } = useQuery<Assessment, ApiError>({ queryKey: ['loan', id], queryFn: () => api(`/assessments/${id}`), retry: false })
  useEffect(() => { document.title = `${data?.applicant ?? 'Loan'} | LoanPredict` }, [data?.applicant])
  return (
    <>
      <p><Link className="back" to="/loans"><ArrowLeft size={17} />All loans</Link></p>
      {data ? <Detail key={data.id} loan={data} user={user} /> : <Loading error={error} retry={error?.status === 404 ? undefined : refetch} />}
    </>
  )
}

function Detail({ loan, user }: { loan: Assessment; user: User }) {
  const purpose = usePurpose()
  const best = loan.largest_low_risk_amount
  const facts: [string, string][] = [
    ['Loan amount', money(loan.amount)], ['Purpose', purpose(loan.purpose)], ['Income per year', money(loan.income)], ['Debt payments', `${Number(loan.dti.toFixed(1))}% of income`],
    ['Credit score', String(loan.credit_score)], ['Time in current job', loan.employment], ['Home', loan.home], ['Assessed', day(loan.created_at)],
  ]
  return (
    <>
      <section className={`verdict ${loan.risk}`}>
        <div>
          <h1>{loan.applicant}</h1>
          <RiskTag risk={loan.risk} />
        </div>
        <p><strong>{percent(loan.probability)}</strong> chance of default</p>
        <Scale p={loan.probability} user={user} labels />
        <p>Out of 100 loans like this one, about {Math.round(loan.probability * 100)} would not be repaid.{' '}
          {loan.risk === 'low' ? '' : best ? `Up to ${money(best)}, this applicant would be low risk.` : loan.warnings.length && loan.credit_score < 660 ? '' : 'No loan amount would make this applicant low risk.'}
          {loan.outcome && <> <b>What really happened: {loan.outcome === 'Repaid' ? 'it was repaid' : 'it defaulted'}.</b></>}</p>
        {loan.warnings.map((w) => <Message key={w} kind="warning">{w}</Message>)}
      </section>
      <div className="split">
        <section className="panel">
          <h2>What moved the estimate</h2>
          <p className="muted">In percentage points, compared with an average loan.</p>
          <Reasons reasons={loan.reasons} p={loan.probability} />
        </section>
        <section className="panel">
          <h2>Application</h2>
          <dl className="facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        </section>
        <WhatIf loan={loan} user={user} />
        <Decide loan={loan} />
      </div>
    </>
  )
}

const SLIDERS: { key: 'amount' | 'income' | 'dti' | 'credit_score'; label: string; min: number; max: (l: Values) => number; step: number; show: (n: number) => string }[] = [
  { key: 'amount', label: 'Loan amount', min: 500, max: () => 40000, step: 500, show: money },
  { key: 'income', label: 'Income per year', min: 10000, max: (l) => Math.max(200000, l.income * 1.5), step: 1000, show: money },
  { key: 'dti', label: 'Debt payments, share of income', min: 0, max: (l) => Math.max(50, l.dti), step: 0.5, show: (n) => `${Number(n.toFixed(1))}%` },
  { key: 'credit_score', label: 'Credit score', min: 600, max: () => 850, step: 1, show: String },
]

function WhatIf({ loan, user }: { loan: Assessment; user: User }) {
  const start: Values = { credit_score: loan.credit_score, income: loan.income, amount: loan.amount, dti: loan.dti, employment: loan.employment, home: loan.home, purpose: loan.purpose }
  const [values, setValues] = useState(start)
  const [settled, setSettled] = useState(values)
  useEffect(() => { const t = setTimeout(() => setSettled(values), 150); return () => clearTimeout(t) }, [values])
  const changed = SLIDERS.some((s) => values[s.key] !== start[s.key])
  const { data, error } = useQuery({ queryKey: ['score', settled, user.low_below, user.high_from], queryFn: () => api<Score>('/score', 'POST', settled), placeholderData: (old) => old, enabled: changed })
  const result = changed && data ? data : loan
  return (
    <section className="panel">
      <h2>Try other numbers</h2>
      <p className="muted">Nothing here changes the saved assessment.</p>
      {SLIDERS.map((s) => (
        <label key={s.key} className="slider">
          <span>{s.label}<output>{s.show(values[s.key])}</output></span>
          <input type="range" min={Math.min(s.min, start[s.key])} max={s.max(loan)} step={s.step} value={values[s.key]} onChange={(e) => setValues({ ...values, [s.key]: Number(e.target.value) })} />
        </label>
      ))}
      {error && <Message>{error.message}</Message>}
      <div className="outcome" aria-live="polite">
        <strong>{percent(result.probability)}</strong><RiskTag risk={result.risk} />
        {changed && <button onClick={() => setValues(start)}><RotateCcw size={16} />Reset</button>}
        <Scale p={result.probability} before={loan.probability} user={user} />
      </div>
    </section>
  )
}

function Decide({ loan }: { loan: Assessment }) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const [note, setNote] = useState(loan.note)
  const [asking, setAsking] = useState(false)
  const refresh = () => ['overview', 'loans', 'batches'].forEach((key) => client.invalidateQueries({ queryKey: [key] }))
  const decide = useMutation<Assessment, ApiError, Assessment['decision']>({
    mutationFn: (decision) => api(`/assessments/${loan.id}`, 'PATCH', { decision, note }),
    onSuccess: (row) => { client.setQueryData(['loan', loan.id], row); refresh() },
  })
  const remove = useMutation<void, ApiError>({
    mutationFn: () => api(`/assessments/${loan.id}`, 'DELETE'),
    onSuccess: () => { navigate('/loans', { replace: true }); refresh() },
  })
  const problem = decide.error ?? remove.error
  return (
    <section className="panel">
      <h2>Your decision</h2>
      <p className="muted">{loan.decision ? `${loan.decision === 'approved' ? 'Approved' : 'Declined'} on ${day(loan.decided_at!)}.` : `The estimate says ${RISK[loan.risk].label.toLowerCase()}. The decision is yours.`}</p>
      <label className="field"><span>Note</span><textarea rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Why you decided this" /></label>
      {problem && <Message>{problem.message}</Message>}
      <div className="row">
        <button className={loan.decision === 'approved' ? 'primary' : ''} aria-pressed={loan.decision === 'approved'} disabled={decide.isPending} onClick={() => decide.mutate('approved')}><Check size={17} />Approve</button>
        <button className={loan.decision === 'declined' ? 'primary' : ''} aria-pressed={loan.decision === 'declined'} disabled={decide.isPending} onClick={() => decide.mutate('declined')}><X size={17} />Decline</button>
        {loan.decision && <button className="plain" disabled={decide.isPending} onClick={() => decide.mutate(null)}>Undo decision</button>}
        {note.trim() !== loan.note && <button className="plain" disabled={decide.isPending} onClick={() => decide.mutate(loan.decision)}>Save note</button>}
      </div>
      <div className="row end">
        {asking
          ? <><span>Delete this assessment for good?</span><button className="danger" disabled={remove.isPending} onClick={() => remove.mutate()}>Delete</button><button onClick={() => setAsking(false)}>Keep</button></>
          : <button className="plain" onClick={() => setAsking(true)}><Trash2 size={16} />Delete</button>}
      </div>
    </section>
  )
}
