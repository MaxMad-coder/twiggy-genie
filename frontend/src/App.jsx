import { useCallback, useEffect, useState } from 'react'
import { api, getToken, setToken } from './api'
import Auth from './components/Auth'
import Chat from './components/Chat'
import CartPanel from './components/CartPanel'
import Discover from './components/Discover'
import Orders from './components/Orders'
import Profile from './components/Profile'
import { Mascot } from './components/Doodles'

const TABS = [['genie', '✨ Genie'], ['discover', 'Discover'], ['orders', 'Orders'], ['profile', 'Profile']]

export default function App() {
  const [user, setUser] = useState(null)
  const [booting, setBooting] = useState(!!getToken())
  const [tab, setTab] = useState('genie')
  const [cart, setCart] = useState(null)
  const [cartOpen, setCartOpen] = useState(false)
  const [ordersVersion, setOrdersVersion] = useState(0)

  const refreshCart = useCallback(async () => { try { setCart(await api('/api/cart')) } catch {} }, [])
  useEffect(() => {
    if (!getToken()) return
    api('/api/me').then(setUser).catch(() => {}).finally(() => setBooting(false))
  }, [])
  useEffect(() => { const f = () => { setUser(null); setCart(null) }; window.addEventListener('tg-logout', f); return () => window.removeEventListener('tg-logout', f) }, [])
  useEffect(() => { if (user) refreshCart() }, [user, refreshCart])

  if (booting) return <div className="flex h-screen flex-col items-center justify-center gap-2 font-display text-2xl"><Mascot size={96} float />Waking up the genie…</div>
  if (!user) return <Auth onAuth={u => setUser(u)} />

  const count = cart?.items?.reduce((s, i) => s + i.quantity, 0) || 0
  return (
    <div className="mx-auto flex h-screen max-w-7xl flex-col">
      <header className="m-2 flex items-center justify-between gap-3 rounded-2xl border-[2.5px] border-ink bg-white px-3 py-2" style={{ boxShadow: '4px 4px 0 #1d2340' }}>
        <div className="flex items-center gap-2"><Mascot size={40} float /><span className="font-display text-2xl tracking-wide text-ink">Twiggy</span><span className="hidden rounded-full border-2 border-ink bg-mint px-2 text-sm font-bold sm:inline">Genie · {user.city}</span></div>
        <nav className="flex gap-2 overflow-x-auto p-1">{TABS.map(([k, l]) => <button key={k} onClick={() => setTab(k)} className={`btn whitespace-nowrap ${tab === k ? '!bg-lemon -rotate-2' : ''}`}>{l}</button>)}</nav>
        <div className="flex items-center gap-2">
          <button className="btn-ghost lg:hidden" onClick={() => setCartOpen(o => !o)}>🛒 <span key={count} className={count ? 'anim-wiggle ml-1' : 'ml-1'}>{count}</span></button>
          <button className="btn-ghost" onClick={() => { setToken(null); setUser(null) }}>Log out</button>
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        <main className="min-w-0 flex-1 overflow-y-auto">
          {tab === 'genie' && <Chat user={user} onCart={setCart} onOrder={() => setOrdersVersion(v => v + 1)} />}
          {tab === 'discover' && <Discover onCartChange={refreshCart} />}
          {tab === 'orders' && <Orders version={ordersVersion} />}
          {tab === 'profile' && <Profile user={user} onSaved={setUser} />}
        </main>
        <aside className={`${cartOpen ? 'fixed inset-0 z-20 flex bg-ink/40 lg:static lg:bg-transparent' : 'hidden lg:block'} lg:w-80 lg:shrink-0`}>
          <div className="ml-auto h-full w-80 max-w-full overflow-y-auto p-3 pt-6 max-lg:bg-paper"><CartPanel cart={cart} onChange={setCart} onClose={() => setCartOpen(false)} /></div>
        </aside>
      </div>
    </div>
  )
}
