import '@fontsource-variable/schibsted-grotesk'
import './styles.css'
import { MutationCache, QueryCache, QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { ChartNoAxesColumn, FileUp, LayoutGrid, List, LogOut, Settings as Cog } from 'lucide-react'
import { StrictMode, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { api, ApiError, type User } from './api'
import Assess from './pages/Assess'
import Loan from './pages/Loan'
import Loans from './pages/Loans'
import Model from './pages/Model'
import Overview from './pages/Overview'
import Settings from './pages/Settings'
import Upload from './pages/Upload'
import Welcome from './pages/Welcome'
import { forget, Loading, Title, useUser } from './ui'

// When a session ends, every page goes back to signing in by itself.
const signedOut = (error: Error) => { if (error instanceof ApiError && error.status === 401 && client.getQueryData(['me'])) forget(client) }
const client = new QueryClient({
  queryCache: new QueryCache({ onError: signedOut }),
  mutationCache: new MutationCache({ onError: signedOut }),
  defaultOptions: { queries: { staleTime: 10_000, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) } },
})

const LINKS = [
  { to: '/', label: 'Overview', icon: LayoutGrid }, { to: '/loans', label: 'Loans', icon: List }, { to: '/upload', label: 'Upload', icon: FileUp },
  { to: '/model', label: 'How good is it?', icon: ChartNoAxesColumn }, { to: '/settings', label: 'Settings', icon: Cog },
]

function Shell({ user }: { user: User }) {
  const cache = useQueryClient()
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  async function leave() {
    try {
      await api('/auth/logout', 'POST')
      forget(cache)
    } catch (problem) {
      window.alert(`You are still signed in. ${(problem as Error).message}`)
    }
  }
  return (
    <>
      <header className="bar">
        <Link to="/" className="brand"><img src="/icon.svg" alt="" width="28" height="28" />LoanPredict</Link>
        <nav aria-label="Main">{LINKS.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'}><Icon size={18} aria-hidden /><span>{label}</span></NavLink>)}</nav>
        <div className="who"><span>{user.name}</span><button className="plain" onClick={leave}><LogOut size={17} aria-hidden /><span>Sign out</span></button></div>
      </header>
      {user.guest && <p className="guest">You are looking at 60 real loans in a temporary copy. <Link to="/settings">Keep it with an account</Link></p>}
      <main className="page"><Outlet /></main>
    </>
  )
}

function App() {
  const { data: user, error, refetch, isPending } = useUser()
  const location = useLocation()
  if (isPending || error) return <Loading error={error} retry={refetch} />
  const entering = location.pathname === '/sign-in' || location.pathname === '/sign-up'
  if (!user) return entering ? <Welcome fresh={location.pathname === '/sign-up'} /> : <Navigate to="/sign-in" replace state={{ from: location.pathname + location.search }} />
  return (
    <Routes>
      <Route element={<Shell user={user} />}>
        <Route index element={<Overview user={user} />} />
        <Route path="assess" element={<Assess />} />
        <Route path="loans" element={<Loans user={user} />} />
        <Route path="loans/:id" element={<Loan user={user} />} />
        <Route path="upload" element={<Upload />} />
        <Route path="model" element={<Model user={user} />} />
        <Route path="settings" element={<Settings user={user} />} />
        <Route path="sign-in" element={<Navigate to="/" replace />} />
        <Route path="sign-up" element={<Navigate to="/" replace />} />
        <Route path="*" element={<><Title>Page not found</Title><p><Link to="/">Go to the overview</Link></p></>} />
      </Route>
    </Routes>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><QueryClientProvider client={client}><BrowserRouter><App /></BrowserRouter></QueryClientProvider></StrictMode>)
