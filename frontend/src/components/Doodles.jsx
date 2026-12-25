import { useEffect } from 'react'

/** Hand-drawn style genie mascot. Pure SVG, ink outline, blinking eyes. */
export function Mascot({ size = 64, float = false, cheer = false, className = '' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 120 120" role="img" aria-label="Genie mascot" className={`${float ? 'anim-floaty' : ''} ${className}`}>
      <g stroke="#1d2340" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
        <path d="M30 98 Q10 96 18 80 Q26 70 38 82 Q44 96 60 100 Q78 104 90 92" fill="none" />
        <path d="M24 96 Q14 112 34 110 Q54 108 56 96" fill="#7cc4ff" />
        <ellipse cx="60" cy="56" rx="38" ry="36" fill="#7cc4ff" />
        <path d="M36 26 Q60 2 84 26 Q60 34 36 26Z" fill="#ffd84d" />
        <path d="M60 4 l4 9 l9 1 l-7 6 l2 9 l-8 -5 l-8 5 l2 -9 l-7 -6 l9 -1Z" fill="#ff8fb8" strokeWidth="3" />
        <circle cx="38" cy="66" r="6" fill="#ff8fb8" stroke="none" opacity=".8" />
        <circle cx="82" cy="66" r="6" fill="#ff8fb8" stroke="none" opacity=".8" />
        {cheer ? <path d="M44 50 q5 -8 10 0 M66 50 q5 -8 10 0" fill="none" /> : <>
          <g className="anim-blink"><ellipse cx="49" cy="52" rx="5" ry="7" fill="#1d2340" stroke="none" /></g>
          <g className="anim-blink"><ellipse cx="71" cy="52" rx="5" ry="7" fill="#1d2340" stroke="none" /></g>
          <circle cx="51" cy="49" r="1.8" fill="#fff" stroke="none" /><circle cx="73" cy="49" r="1.8" fill="#fff" stroke="none" /></>}
        <path d="M50 68 Q60 80 70 68 Q60 70 50 68Z" fill={cheer ? '#ff7a2f' : '#fff'} />
      </g>
    </svg>
  )
}

const FOODS = [
  ['🍕', '6%', '12%', '0s'], ['🌶️', '88%', '10%', '.8s'], ['🍜', '10%', '72%', '1.4s'], ['🥑', '90%', '66%', '.4s'],
  ['🍩', '48%', '6%', '1.1s'], ['🧆', '70%', '86%', '1.8s'], ['⭐', '26%', '40%', '.6s'], ['🍛', '78%', '34%', '2.2s'],
]
/** Decorative, non-interactive floating food doodles. */
export function FloatingFoods({ opacity = 0.9 }) {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden" style={{ opacity }}>
      {FOODS.map(([e, x, y, d], i) => <span key={i} className="anim-floaty absolute text-3xl sm:text-4xl" style={{ left: x, top: y, animationDelay: d }}>{e}</span>)}
    </div>
  )
}

const COLORS = ['#ff7a2f', '#ffd84d', '#5fe3b0', '#ff8fb8', '#7cc4ff']
/** One-shot confetti burst (remount with a new key to replay). */
export function Confetti({ onDone }) {
  useEffect(() => { const t = setTimeout(() => onDone?.(), 1500); return () => clearTimeout(t) }, [onDone])
  return (
    <div aria-hidden="true">
      {Array.from({ length: 28 }, (_, i) => {
        const a = (i / 28) * Math.PI * 2, r = 140 + (i % 5) * 45
        return <span key={i} className="confetti-bit" style={{ background: COLORS[i % 5], '--dx': `${Math.cos(a) * r}px`, '--dy': `${Math.sin(a) * r - 60}px`, '--rot': `${(i % 2 ? 1 : -1) * (180 + i * 20)}deg` }} />
      })}
    </div>
  )
}
