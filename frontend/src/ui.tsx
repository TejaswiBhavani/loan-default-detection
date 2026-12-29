import { type QueryClient, useQuery } from '@tanstack/react-query'
import { AlertTriangle, CircleCheck, CircleHelp, OctagonAlert } from 'lucide-react'
import { type ReactNode, useEffect, useId } from 'react'
import { api, type Options, type Risk, type User } from './api'

export const money = (n: number) => '$' + Math.round(n).toLocaleString('en-US')
export const shortMoney = (n: number) => '$' + new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 }).format(n)
export const count = (n: number) => n.toLocaleString('en-US')
export const percent = (p: number, digits = 1) => (p * 100).toFixed(digits) + '%'
export const day = (iso: string) => new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
export const plural = (n: number, word: string) => `${count(n)} ${word}${n === 1 ? '' : 's'}`

export const RISK: Record<Risk, { label: string; icon: typeof CircleCheck }> = {
  low: { label: 'Low risk', icon: CircleCheck },
  medium: { label: 'Medium risk', icon: CircleHelp },
  high: { label: 'High risk', icon: OctagonAlert },
}

export const useUser = () => useQuery<User | null>({
  queryKey: ['me'],
  queryFn: () => api<User>('/me').catch((e) => { if (e.status === 401) return null; throw e }),
  staleTime: Infinity,
})
/** Forgets everything about the person and goes back to signing in. */
export function forget(client: QueryClient) {
  client.setQueryData(['me'], null)
  client.removeQueries({ predicate: (q) => !['me', 'model', 'options'].includes(String(q.queryKey[0])) })
}
export const useOptions = () => useQuery({ queryKey: ['options'], queryFn: () => api<Options>('/options'), staleTime: Infinity })
export function usePurpose() {
  const { data } = useOptions()
  return (value: string) => data?.purpose.find((p) => p.value === value)?.label ?? value
}

export function Title({ children, action, note }: { children: string; action?: ReactNode; note?: ReactNode }) {
  useEffect(() => { document.title = `${children} | LoanPredict` }, [children])
  return (
    <header className="title">
      <div><h1>{children}</h1>{note && <p className="muted">{note}</p>}</div>
      {action}
    </header>
  )
}

export function RiskTag({ risk }: { risk: Risk }) {
  const Icon = RISK[risk].icon
  return <span className={`tag ${risk}`}><Icon size={15} aria-hidden />{RISK[risk].label}</span>
}

/** Where a loan sits between the two limits. The scale stops at 60%, because hardly any loan goes higher. */
export function Scale({ p, before, user, labels = false }: { p: number; before?: number; user: User; labels?: boolean }) {
  const at = (value: number) => `${Math.min(value / 0.6, 1) * 100}%`
  const low = user.low_below / 100
  const high = user.high_from / 100
  return (
    <div className={labels ? 'scale big' : 'scale'} role="img" aria-label={`${percent(p)} chance of default. Low risk is below ${user.low_below}%, high risk is ${user.high_from}% or more.`}>
      <i className="low" style={{ width: at(low) }} />
      <i className="medium" style={{ width: `calc(${at(high)} - ${at(low)})` }} />
      <i className="high" style={{ flex: 1 }} />
      {before !== undefined && Math.abs(before - p) > 0.0005 && <u style={{ left: at(before) }} />}
      <b style={{ left: at(p) }} />
      {labels && <><span style={{ left: at(low) }}>{user.low_below}%</span><span style={{ left: at(high) }}>{user.high_from}%</span></>}
    </div>
  )
}

export function Field({ label, hint, error, children }: { label: string; hint?: string; error?: string; children: (props: { id: string; 'aria-describedby': string; 'aria-invalid': boolean }) => ReactNode }) {
  const id = useId()
  return (
    <div className={error ? 'field wrong' : 'field'}>
      <label htmlFor={id}>{label}</label>
      {children({ id, 'aria-describedby': id + 'h', 'aria-invalid': !!error })}
      <small id={id + 'h'}>{error ? error.charAt(0).toUpperCase() + error.slice(1) : hint}</small>
    </div>
  )
}

export function Message({ children, kind = 'error' }: { children: ReactNode; kind?: 'error' | 'warning' | 'good' }) {
  const Icon = kind === 'good' ? CircleCheck : AlertTriangle
  return <div className={`message ${kind}`} role={kind === 'error' ? 'alert' : 'status'}><Icon size={18} aria-hidden /><div>{children}</div></div>
}

export function Loading({ error, retry }: { error?: Error | null; retry?: () => void }) {
  if (error) return <div className="empty"><Message>{error.message}</Message>{retry && <button onClick={retry}>Try again</button>}</div>
  return <p className="empty muted" role="status">Loading…</p>
}
