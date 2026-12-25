import { useState } from 'react'
import { api, setToken } from '../api'
import { FloatingFoods, Mascot } from './Doodles'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
export default function Auth({ onAuth }) {
  const [mode, setMode] = useState('login')
  const [f, setF] = useState({ email: '', password: '', city: 'Bengaluru', diet: 'veg' })
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  const set = k => e => setF({ ...f, [k]: e.target.value })
  async function submit(e) {
    e.preventDefault(); setErr(''); setBusy(true)
    try {
      const r = mode === 'login' ? await api('/api/auth/login', { method: 'POST', body: { email: f.email, password: f.password } })
        : await api('/api/auth/register', { method: 'POST', body: f })
      setToken(r.token); onAuth(r.user)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <FloatingFoods />
      <form onSubmit={submit} className="card relative w-full max-w-sm space-y-3 p-6 anim-pop">
        <div className="-mt-16 flex justify-center"><Mascot size={104} float cheer={mode === 'signup'} /></div>
        <h1 className="text-center font-display text-4xl tracking-wide"><span className="squiggle">Twiggy Genie</span></h1>
        <p className="text-center text-sm font-semibold text-slate-600">{mode === 'login' ? 'Welcome back' : 'Create your account'}</p>
        <input className="input" type="email" placeholder="Email" value={f.email} onChange={set('email')} required />
        <input className="input" type="password" placeholder="Password (min 8 chars)" value={f.password} onChange={set('password')} minLength={8} required />
        {mode === 'signup' && <>
          <select className="input" value={f.city} onChange={set('city')}>{CITIES.map(c => <option key={c}>{c}</option>)}</select>
          <select className="input" value={f.diet} onChange={set('diet')}><option value="veg">Vegetarian</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-veg</option><option value="jain">Jain</option></select>
          <p className="text-xs font-semibold text-slate-600">Allergens and budget can be set later in Profile.</p></>}
        {err && <div role="alert" className="wobbly bg-bubblegum/40 p-2 text-sm font-bold">{err}</div>}
        <button className="btn-primary w-full" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Log in' : 'Sign up'}</button>
        <button type="button" className="w-full text-sm font-bold underline decoration-wavy decoration-tangerine underline-offset-4 hover:text-tangerine" onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setErr('') }}>{mode === 'login' ? 'New here? Sign up' : 'Have an account? Log in'}</button>
      </form>
    </div>
  )
}
