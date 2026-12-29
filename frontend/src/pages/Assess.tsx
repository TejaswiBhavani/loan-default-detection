import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, ApiError, type Assessment } from '../api'
import { Field, Loading, Message, Title, useOptions } from '../ui'

const EMPTY = { applicant: '', amount: '', purpose: 'debt_consolidation', income: '', debt: '', credit_score: '', employment: '', home: '' }
const number = (text: string) => (text.trim() ? Number(text.replace(/[$,\s]/g, '')) : NaN)

export default function Assess() {
  const options = useOptions()
  const navigate = useNavigate()
  const client = useQueryClient()
  const [v, setV] = useState(EMPTY)
  const [missing, setMissing] = useState<Record<string, string>>({})
  const save = useMutation<Assessment, ApiError, unknown>({
    mutationFn: (body) => api('/assessments', 'POST', body),
    onSuccess: (row) => {
      client.setQueryData(['loan', row.id], row)
      client.invalidateQueries({ queryKey: ['overview'] })
      client.invalidateQueries({ queryKey: ['loans'] })
      navigate(`/loans/${row.id}`)
    },
  })
  if (!options.data) return <Loading error={options.error} retry={options.refetch} />

  const set = (key: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [key]: e.target.value })
  const income = number(v.income)
  const debt = number(v.debt)
  const dti = income > 0 && debt >= 0 ? (debt * 12 * 100) / income : NaN

  function send(e: FormEvent) {
    e.preventDefault()
    const found: Record<string, string> = {}
    if (!v.applicant.trim()) found.applicant = 'Enter a name or reference'
    for (const key of ['amount', 'income', 'debt', 'credit_score'] as const) if (Number.isNaN(number(v[key]))) found[key] = v[key].trim() ? 'Enter a number' : 'Enter an amount'
    if (found.credit_score && !v.credit_score.trim()) found.credit_score = 'Enter the score'
    if (!v.employment) found.employment = 'Choose one'
    if (!v.home) found.home = 'Choose one'
    if (!found.income && !found.debt && dti > 100) found.debt = 'This is more than the whole income'
    setMissing(found)
    save.reset()
    if (Object.keys(found).length) return
    save.mutate({ applicant: v.applicant, amount: number(v.amount), purpose: v.purpose, income, dti: Math.round(dti * 100) / 100, credit_score: number(v.credit_score), employment: v.employment, home: v.home })
  }

  const wrong: Record<string, string | undefined> = { ...save.error?.fields, ...missing }
  const other = save.error && !Object.keys(save.error.fields).length
  return (
    <>
      <Title note="Amounts are in US dollars.">Assess a loan</Title>
      <form className="panel form" onSubmit={send} noValidate>
        {other && <Message>{save.error.message}</Message>}
        <fieldset>
          <legend>The loan</legend>
          <Field label="Applicant" hint="A name or reference, so you can find it again" error={wrong.applicant}>{(p) => <input {...p} name="applicant" value={v.applicant} onChange={set('applicant')} autoComplete="off" />}</Field>
          <Field label="Loan amount" hint="500 to 40,000" error={wrong.amount}>{(p) => <input {...p} name="amount" inputMode="decimal" value={v.amount} onChange={set('amount')} />}</Field>
          <Field label="Purpose" error={wrong.purpose}>{(p) => <select {...p} name="purpose" value={v.purpose} onChange={set('purpose')}>{options.data.purpose.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>}</Field>
        </fieldset>
        <fieldset>
          <legend>The applicant</legend>
          <Field label="Income per year" hint="Before tax" error={wrong.income}>{(p) => <input {...p} name="income" inputMode="decimal" value={v.income} onChange={set('income')} />}</Field>
          <Field label="Debt payments per month" hint={dti >= 0 && dti <= 100 ? `${dti.toFixed(1)}% of income` : 'Other loans and cards, without rent or mortgage'} error={wrong.debt ?? wrong.dti}>{(p) => <input {...p} name="debt" inputMode="decimal" value={v.debt} onChange={set('debt')} />}</Field>
          <Field label="Credit score" hint="FICO, 300 to 850" error={wrong.credit_score}>{(p) => <input {...p} name="credit_score" inputMode="numeric" value={v.credit_score} onChange={set('credit_score')} />}</Field>
          <Field label="Time in current job" error={wrong.employment}>{(p) => <select {...p} name="employment" value={v.employment} onChange={set('employment')}><option value="" disabled>Choose</option>{options.data.employment.map((o) => <option key={o}>{o}</option>)}</select>}</Field>
          <Field label="Home" error={wrong.home}>{(p) => <select {...p} name="home" value={v.home} onChange={set('home')}><option value="" disabled>Choose</option>{options.data.home.map((o) => <option key={o}>{o}</option>)}</select>}</Field>
        </fieldset>
        <button className="primary" disabled={save.isPending}>{save.isPending ? 'Assessing…' : 'Assess this loan'}</button>
      </form>
    </>
  )
}
