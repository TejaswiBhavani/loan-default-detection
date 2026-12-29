import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Eye, EyeOff } from 'lucide-react'
import { type FormEvent, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, ApiError, type Card, type User } from '../api'
import { LoanDots } from '../charts'
import { Field, Message } from '../ui'

export function AccountForm({ fresh, path, submit, onDone }: { fresh: boolean; path: string; submit: string; onDone: (user: User) => void }) {
  const [values, setValues] = useState({ name: '', email: '', password: '' })
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const set = (key: keyof typeof values) => (e: { target: { value: string } }) => setValues({ ...values, [key]: e.target.value })

  async function send(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      onDone(await api<User>(path, 'POST', fresh ? values : { email: values.email, password: values.password }))
    } catch (problem) {
      setError(problem as ApiError)
      setBusy(false)
    }
  }

  const wrong = error?.fields ?? {}
  return (
    <form onSubmit={send} noValidate>
      {error && !Object.keys(wrong).length && <Message>{error.message}</Message>}
      {fresh && <Field label="Your name" error={wrong.name}>{(p) => <input {...p} name="name" value={values.name} onChange={set('name')} autoComplete="name" required />}</Field>}
      <Field label="Email" error={wrong.email}>{(p) => <input {...p} name="email" type="email" value={values.email} onChange={set('email')} autoComplete="email" required />}</Field>
      <Field label="Password" hint={fresh ? 'At least 8 characters' : undefined} error={wrong.password}>
        {(p) => (
          <div className="password">
            <input {...p} name="password" type={show ? 'text' : 'password'} value={values.password} onChange={set('password')} autoComplete={fresh ? 'new-password' : 'current-password'} required />
            <button type="button" className="icon" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'}>{show ? <EyeOff size={18} /> : <Eye size={18} />}</button>
          </div>
        )}
      </Field>
      <button className="primary wide" disabled={busy}>{busy ? 'One moment…' : submit}</button>
    </form>
  )
}

export default function Welcome({ fresh }: { fresh: boolean }) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/'
  const card = useQuery({ queryKey: ['model'], queryFn: () => api<Card>('/model'), staleTime: Infinity })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { document.title = fresh ? 'Create an account | LoanPredict' : 'Sign in | LoanPredict' }, [fresh])

  function enter(user: User) {
    client.setQueryData(['me'], user)
    navigate(from, { replace: true })
  }
  async function demo() {
    setBusy(true)
    setError('')
    try {
      enter(await api<User>('/auth/guest', 'POST'))
    } catch (problem) {
      setError((problem as Error).message)
      setBusy(false)
    }
  }

  return (
    <main className="welcome">
      <section className="poster">
        <p className="brand"><img src="/icon.svg" alt="" width="30" height="30" />LoanPredict</p>
        <h1>Will this loan be repaid?</h1>
        <p>Get the chance of default for one application or a whole file, with the reasons behind it.</p>
        {card.data && <LoanDots card={card.data} />}
      </section>
      <section className="enter">
        <div>
          <h2>{fresh ? 'Create an account' : 'Sign in'}</h2>
          <p className="muted">{fresh ? <>Already have one? <Link to="/sign-in" state={{ from }}>Sign in</Link></> : <>New here? <Link to="/sign-up" state={{ from }}>Create an account</Link></>}</p>
          <AccountForm key={String(fresh)} fresh={fresh} path={fresh ? '/auth/signup' : '/auth/login'} submit={fresh ? 'Create account' : 'Sign in'} onDone={enter} />
          <p className="or">or</p>
          {error && <Message>{error}</Message>}
          <button className="wide" onClick={demo} disabled={busy}>{busy ? 'Preparing 60 real loans…' : 'Try it without an account'}</button>
          <p className="muted small">Opens a private copy with 60 real loans. It is deleted after a day unless you keep it.</p>
        </div>
      </section>
    </main>
  )
}
