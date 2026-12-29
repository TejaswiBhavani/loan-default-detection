import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FileUp, Trash2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type ApiError, type Batch, type Problem } from '../api'
import { day, Loading, Message, percent, plural, RiskTag, shortMoney, Title } from '../ui'

export default function Upload() {
  const client = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [asking, setAsking] = useState<number | null>(null)
  const batches = useQuery({ queryKey: ['batches'], queryFn: () => api<Batch[]>('/batches') })
  const refresh = () => ['overview', 'loans', 'batches'].forEach((key) => client.invalidateQueries({ queryKey: [key] }))
  const send = useMutation<{ batch: Batch | null; problems: Problem[] }, ApiError, File>({
    mutationFn: (file) => { const form = new FormData(); form.append('file', file); return api('/batches', 'POST', form) },
    onSuccess: refresh,
  })
  const sample = useMutation<void, ApiError>({
    mutationFn: async () => {
      const response = await fetch('/api/sample.csv')
      await send.mutateAsync(new File([await response.blob()], 'Real Lending Club loans.csv', { type: 'text/csv' }))
    },
  })
  const remove = useMutation<void, ApiError, number>({ mutationFn: (id) => api(`/batches/${id}`, 'DELETE'), onSuccess: () => { setAsking(null); send.reset(); refresh() } })
  const take = (files: FileList | null) => { if (files?.[0]) send.mutate(files[0]); if (input.current) input.current.value = '' }
  const done = send.data
  const share = (b: Batch, n: number) => `${(n / b.loans) * 100}%`

  return (
    <>
      <Title note="Assess up to 5,000 loans at once.">Upload a file</Title>
      <div className={over ? 'drop over' : 'drop'} onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files) }}>
        <FileUp size={32} aria-hidden />
        <p><strong>{send.isPending ? 'Assessing…' : 'Drop a CSV file here'}</strong></p>
        <input ref={input} id="file" type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => take(e.target.files)} disabled={send.isPending} />
        <div className="row"><label htmlFor="file" className="button primary">Choose a file</label><button onClick={() => sample.mutate()} disabled={send.isPending}>Use 300 real loans</button></div>
        <a href="/api/template.csv" download><Download size={16} />Download a template with the right columns</a>
      </div>
      {send.error && <Message>{send.error.message}</Message>}
      {done?.batch && <Message kind="good">Assessed {plural(done.batch.loans, 'loan')}. <Link to={`/loans?batch=${done.batch.id}&sort=riskiest`}>See them, riskiest first</Link></Message>}
      {!!done?.problems.length && (
        <section className="panel">
          <h2>{plural(done.problems.length, 'line')} could not be used</h2>
          <p className="muted">Correct these in your file and upload only those lines again.</p>
          <ul className="problems">{done.problems.slice(0, 50).map((p) => <li key={p.line}><strong>Line {p.line}{p.applicant && `, ${p.applicant}`}</strong>{p.problem}</li>)}</ul>
          {done.problems.length > 50 && <p className="muted">And {plural(done.problems.length - 50, 'more line')}.</p>}
        </section>
      )}
      <section>
        <h2>Your uploads</h2>
        {!batches.data ? <Loading error={batches.error} retry={batches.refetch} /> : !batches.data.length ? <p className="muted">Files you upload are listed here.</p> : (
          <ul className="batches">
            {batches.data.map((b) => (
              <li key={b.id} className="panel">
                <div><h3><Link to={`/loans?batch=${b.id}`}>{b.name}</Link></h3><p className="muted">{day(b.created_at)}. {plural(b.loans, 'loan')}, {shortMoney(b.amount)}, average risk {percent(b.average)}</p></div>
                <div className="mix" aria-hidden><i className="low" style={{ width: share(b, b.low) }} /><i className="medium" style={{ width: share(b, b.medium) }} /><i className="high" style={{ width: share(b, b.high) }} /></div>
                <p className="legend"><RiskTag risk="low" />{b.low}<RiskTag risk="medium" />{b.medium}<RiskTag risk="high" />{b.high}</p>
                <div className="row">
                  <a className="button" href={`/api/assessments.csv?batch=${b.id}`} download><Download size={16} />Results</a>
                  {asking === b.id ? <><button className="danger" onClick={() => remove.mutate(b.id)} disabled={remove.isPending}>Delete all {b.loans}</button><button onClick={() => setAsking(null)}>Keep</button></> : <button className="plain" onClick={() => setAsking(b.id)}><Trash2 size={16} />Delete</button>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
