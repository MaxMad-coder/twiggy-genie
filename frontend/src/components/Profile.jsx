import { useState } from 'react'
import { api } from '../api'

const ALLERGENS = ['dairy', 'gluten', 'soy', 'peanut', 'tree_nut', 'egg', 'shellfish']
const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
export default function Profile({ user, onSaved }) {
  const [f, setF] = useState({ diet: user.diet, allergens: user.allergens, city: user.city, address: user.address, default_budget: user.default_budget ?? '' })
  const [msg, setMsg] = useState(null)
  const toggle = a => setF({ ...f, allergens: f.allergens.includes(a) ? f.allergens.filter(x => x !== a) : [...f.allergens, a] })
  async function save(e) {
    e.preventDefault(); setMsg(null)
    try {
      const u = await api('/api/me', { method: 'PATCH', body: { ...f, default_budget: f.default_budget === '' ? null : Number(f.default_budget) } })
      onSaved(u); setMsg({ ok: true, t: 'Saved. Safety filters apply immediately.' })
    } catch (e) { setMsg({ ok: false, t: e.message }) }
  }
  return (
    <form onSubmit={save} className="mx-auto max-w-lg space-y-4 p-4">
      <h2 className="font-display text-3xl tracking-wide"><span className="squiggle">Profile & dietary preferences</span></h2>
      <div className="text-sm font-semibold text-slate-600">{user.email}</div>
      <label className="block text-sm font-medium">Diet
        <select className="input mt-1" value={f.diet} onChange={e => setF({ ...f, diet: e.target.value })}><option value="veg">Vegetarian</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-veg</option><option value="jain">Jain</option></select></label>
      <fieldset><legend className="text-sm font-medium">Allergens (dishes containing these are blocked)</legend>
        <div className="mt-2 flex flex-wrap gap-2">{ALLERGENS.map(a => <button type="button" key={a} onClick={() => toggle(a)} className={`chip ${f.allergens.includes(a) ? '!bg-bubblegum -rotate-2 scale-105' : ''}`}>{a.replace('_', ' ')}</button>)}</div></fieldset>
      <label className="block text-sm font-medium">City<select className="input mt-1" value={f.city} onChange={e => setF({ ...f, city: e.target.value })}>{CITIES.map(c => <option key={c}>{c}</option>)}</select></label>
      <label className="block text-sm font-medium">Delivery address<input className="input mt-1" value={f.address} onChange={e => setF({ ...f, address: e.target.value })} /></label>
      <label className="block text-sm font-medium">Default budget (₹, optional)<input className="input mt-1" type="number" min="1" value={f.default_budget} onChange={e => setF({ ...f, default_budget: e.target.value })} /></label>
      {msg && <div role="status" className={`wobbly anim-pop p-2 text-sm font-bold ${msg.ok ? 'bg-mint/50' : 'bg-bubblegum/40'}`}>{msg.t}</div>}
      <button className="btn-primary">Save</button>
    </form>
  )
}
