import { useState } from 'react'
import { api, rupee } from '../api'

export default function CartPanel({ cart, onChange, onClose }) {
  const [err, setErr] = useState('')
  async function setQty(it, q) {
    setErr('')
    try { const r = await api('/api/cart/items', { method: 'POST', body: { dish_id: it.dish_id, quantity: q, set_quantity: true } }); onChange(r.cart) } catch (e) { setErr(e.message) }
  }
  async function clear() { try { onChange(await api('/api/cart', { method: 'DELETE' })) } catch (e) { setErr(e.message) } }
  const items = cart?.items || []
  return (
    <div className="note p-4 pt-5" aria-label="Cart">
      <div className="mb-2 flex items-center justify-between"><h2 className="font-display text-2xl tracking-wide">🛒 Your cart</h2><button className="btn-ghost lg:hidden" onClick={onClose}>Close</button></div>
      {cart?.restaurant_name && <div className="mb-2 text-sm font-bold">{cart.restaurant_name}{cart.eta_minutes ? ` · ~${cart.eta_minutes} min` : ''}</div>}
      {items.length === 0 ? <div className="text-sm font-semibold">Nothing here yet. Ask Genie or browse Discover. 🍽️</div> :
        <ul className="space-y-2">{items.map(i => (
          <li key={i.dish_id} className="anim-pop flex items-center justify-between gap-2 text-sm font-semibold">
            <span className="min-w-0 flex-1 truncate">{i.name}</span>
            <span className="flex items-center gap-1"><button className="btn-ghost px-2 py-0.5" onClick={() => setQty(i, i.quantity - 1)} aria-label="decrease">−</button><span className="w-5 text-center">{i.quantity}</span><button className="btn-ghost px-2 py-0.5" onClick={() => setQty(i, i.quantity + 1)} aria-label="increase">+</button></span>
            <span className="w-16 text-right">{rupee(i.line_total)}</span></li>))}</ul>}
      {items.length > 0 && <div className="mt-3 border-t-2 border-dashed border-ink pt-3">
        <div className="flex justify-between font-display text-xl"><span>Total</span><span>{rupee(cart.total)}</span></div>
        {cart.effective_budget && <div className={`text-xs font-bold ${cart.over_budget ? 'text-rose-700' : ''}`}>Budget {rupee(cart.effective_budget)}</div>}
        {cart.requires_extra_confirmation && <div className="wobbly mt-2 bg-white p-2 text-xs font-bold">Above {rupee(cart.high_value_threshold)} — extra confirmation required to order.</div>}
        {cart.violations?.map((v, i) => <div key={i} role="alert" className="wobbly mt-2 bg-bubblegum/50 p-2 text-xs font-bold">{v.message}</div>)}
        <p className="mt-2 text-xs font-semibold">To order, ask Genie to “place the order” — you'll see a preview and confirm there.</p>
        <button className="btn-ghost mt-2 w-full" onClick={clear}>Clear cart</button></div>}
      {err && <div role="alert" className="wobbly mt-2 bg-bubblegum/50 p-2 text-xs font-bold">{err}</div>}
    </div>
  )
}
