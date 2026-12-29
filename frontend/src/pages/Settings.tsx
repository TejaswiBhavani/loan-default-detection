import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { api, type ApiError, type User } from '../api'
import { Field, forget, Message, Title } from '../ui'
import { AccountForm } from './Welcome'

export default function Settings({ user }: { user: User }) {
  const client = useQueryClient()
  const [kept, setKept] = useState(false)
  const update = (next: User) => { client.setQueryData(['me'], next); client.invalidateQueries({ predicate: (q) => !['me', 'model', 'options'].includes(String(q.queryKey[0])) }) }
  return (
    <>
      <Title note={user.guest ? 'You are using a temporary copy.' : `Signed in as ${user.email}`}>Settings</Title>
      {kept && <Message kind="good">Your account is ready, and your loans are in it.</Message>}
      <div className="split">
        {user.guest && (
          <section className="panel">
            <h2>Keep your work</h2>
            <p className="muted">This copy is deleted a day after you opened it. Create an account to keep the loans and your decisions.</p>
            <AccountForm fresh path="/me/keep" submit="Create account" onDone={(u) => { update(u); setKept(true) }} />
          </section>
        )}
        <Limits user={user} update={update} />
        {!user.guest && <><Name user={user} update={update} /><Password /></>}
        <Delete user={user} />
      </div>
    </>
  )
}

function Limits({ user, update }: { user: User; update: (u: User) => void }) {
  const [low, setLow] = useState(user.low_below)
  const [high, setHigh] = useState(user.high_from)
  const save = useMutation<User, ApiError>({ mutationFn: () => api('/me', 'PATCH', { low_below: low, high_from: high }), onSuccess: update })
  const change = (set: (n: number) => void) => (e: { target: { value: string } }) => { save.reset(); set(Number(e.target.value)) }
  return (
    <section className="panel">
      <h2>Risk limits</h2>
      <p className="muted">These sort every loan, also the ones already assessed. The estimates themselves stay the same.</p>
      <label className="slider"><span>Low risk is below<output>{low}%</output></span><input type="range" min={5} max={50} value={low} onChange={change(setLow)} /></label>
      <label className="slider"><span>High risk is from<output>{high}%</output></span><input type="range" min={6} max={60} value={high} onChange={change(setHigh)} /></label>
      {low >= high && <Message>The high limit must be above the low one.</Message>}
      {save.error && <Message>{save.error.message}</Message>}
      {save.isSuccess && <Message kind="good">Saved</Message>}
      <button className="primary" disabled={low >= high || save.isPending || (low === user.low_below && high === user.high_from)} onClick={() => save.mutate()}>Save limits</button>
    </section>
  )
}

function Name({ user, update }: { user: User; update: (u: User) => void }) {
  const [name, setName] = useState(user.name)
  const save = useMutation<User, ApiError>({ mutationFn: () => api('/me', 'PATCH', { name }), onSuccess: update })
  return (
    <form className="panel" noValidate onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <h2>Your name</h2>
      <Field label="Name" error={save.error?.message}>{(p) => <input {...p} value={name} autoComplete="name" onChange={(e) => { save.reset(); setName(e.target.value) }} />}</Field>
      {save.isSuccess && <Message kind="good">Saved</Message>}
      <button className="primary" disabled={save.isPending || !name.trim() || name.trim() === user.name}>Save name</button>
    </form>
  )
}

function Password() {
  const [current, setCurrent] = useState('')
  const [fresh, setFresh] = useState('')
  const save = useMutation<void, ApiError>({ mutationFn: () => api('/me/password', 'POST', { current, new: fresh }), onSuccess: () => { setCurrent(''); setFresh('') } })
  const send = (e: FormEvent) => { e.preventDefault(); save.mutate() }
  return (
    <form className="panel" onSubmit={send} noValidate>
      <h2>Change password</h2>
      <p className="muted">This signs you out everywhere else.</p>
      <Field label="Current password" error={save.error?.status === 400 ? save.error.message : undefined}>{(p) => <input {...p} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />}</Field>
      <Field label="New password" hint="At least 8 characters" error={save.error?.fields.new}>{(p) => <input {...p} type="password" autoComplete="new-password" value={fresh} onChange={(e) => setFresh(e.target.value)} />}</Field>
      {save.error && save.error.status !== 400 && !save.error.fields.new && <Message>{save.error.message}</Message>}
      {save.isSuccess && <Message kind="good">Your password is changed</Message>}
      <button className="primary" disabled={!current || !fresh || save.isPending}>Change password</button>
    </form>
  )
}

function Delete({ user }: { user: User }) {
  const client = useQueryClient()
  const [asking, setAsking] = useState(false)
  const [password, setPassword] = useState('')
  const remove = useMutation<void, ApiError>({ mutationFn: () => api('/me/delete', 'POST', { password }), onSuccess: () => forget(client) })
  return (
    <form className="panel" noValidate onSubmit={(e) => { e.preventDefault(); remove.mutate() }}>
      <h2>{user.guest ? 'Delete this copy' : 'Delete account'}</h2>
      <p className="muted">Removes {user.guest ? 'this copy' : 'your account'} and every loan in it. This cannot be undone.</p>
      {asking && !user.guest && <Field label="Your password" error={remove.error?.message}>{(p) => <input {...p} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>}
      <div className="row">{asking ? <><button className="danger" disabled={remove.isPending || (!user.guest && !password)}>Delete everything</button><button type="button" onClick={() => setAsking(false)}>Keep it</button></> : <button type="button" onClick={(e) => { e.preventDefault(); setAsking(true) }}>Delete…</button>}</div>
    </form>
  )
}
