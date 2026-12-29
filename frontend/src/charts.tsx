import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { Card, Reason } from './api'
import { count, percent } from './ui'

function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(600)
  useEffect(() => {
    if (!ref.current) return
    const watch = new ResizeObserver(([entry]) => entry && setWidth(Math.max(240, entry.contentRect.width)))
    watch.observe(ref.current)
    return () => watch.disconnect()
  }, [])
  return [ref, width] as const
}

type Bar = { label: string; value: number; tip: ReactNode; tone?: string; marker?: number }

/** Columns with a tooltip. `marker` adds a second reading as a short line across the column. */
export function Columns({ bars, format, height = 220, axis, name }: { bars: Bar[]; format: (n: number) => string; height?: number; axis: string; name: string }) {
  const [ref, width] = useWidth()
  const [active, setActive] = useState<number | null>(null)
  const top = Math.max(...bars.map((b) => Math.max(b.value, b.marker ?? 0)), 1e-9)
  const raw = top / 4
  const power = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s * 4 >= top && (s >= 1 || format(s) !== format(0))) ?? raw
  const ticks = Array.from({ length: Math.ceil(top / step - 1e-9) + 1 }, (_, i) => i * step)
  const max = ticks[ticks.length - 1] ?? 1
  const left = 44
  const bottom = 40
  const inner = height - bottom - 10
  const slot = (width - left) / bars.length
  const thick = Math.min(slot - 2, 48)
  const y = (v: number) => 10 + inner - (v / max) * inner
  const sparse = slot < 38 ? 2 : 1
  return (
    <div className="chart" ref={ref} onMouseLeave={() => setActive(null)}>
      <svg width={width} height={height} role="img" aria-label={name}>
        {ticks.map((t) => (
          <g key={t}><line x1={left} x2={width} y1={y(t)} y2={y(t)} className={t ? 'grid' : 'base'} /><text x={left - 8} y={y(t) + 4} textAnchor="end">{format(t)}</text></g>
        ))}
        {bars.map((b, i) => {
          const x = left + slot * i + (slot - thick) / 2
          const h = (b.value / max) * inner
          const r = Math.min(4, h)
          return (
            <g key={b.label} onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)} tabIndex={0} aria-label={`${b.label}: ${format(b.value)}`}>
              <rect x={left + slot * i} y={0} width={slot} height={height} fill="transparent" />
              {h > 0 && <path d={`M${x},${y(0)}v${-(h - r)}q0,${-r} ${r},${-r}h${thick - 2 * r}q${r},0 ${r},${r}v${h - r}z`} className={`bar ${b.tone ?? ''}`} opacity={active === null || active === i ? 1 : 0.55} />}
              {b.marker !== undefined && <line x1={x - 3} x2={x + thick + 3} y1={y(b.marker)} y2={y(b.marker)} className="mark" />}
              {i % sparse === 0 && <text x={x + thick / 2} y={height - bottom + 18} textAnchor="middle">{b.label}</text>}
            </g>
          )
        })}
        <text x={left + (width - left) / 2} y={height - 4} textAnchor="middle">{axis}</text>
      </svg>
      {active !== null && bars[active] && <div className="tip" style={{ left: Math.min(Math.max(left + slot * (active + 0.5), 90), width - 90), top: Math.max(y(Math.max(bars[active].value, bars[active].marker ?? 0)) - 10, 56) }}>{bars[active].tip}</div>}
    </div>
  )
}

/** What pushed the estimate up or down, compared with an average loan. */
export function Reasons({ reasons, p }: { reasons: Reason[]; p: number }) {
  const logit = Math.log(p / (1 - p))
  const rows = reasons.map((r) => ({ ...r, points: (p - 1 / (1 + Math.exp(-(logit - r.effect)))) * 100 }))
  const most = Math.max(...rows.map((r) => Math.abs(r.points)), 1)
  return (
    <ul className="reasons">
      {rows.map((r) => (
        <li key={r.factor}>
          <span>{r.factor}</span>
          <div aria-hidden><i className={r.points > 0 ? 'up' : 'down'} style={{ width: `${(Math.abs(r.points) / most) * 50}%` }} /></div>
          <strong>{Math.abs(r.points) < 0.05 ? 'No effect' : `${r.points > 0 ? '+' : '−'}${Math.abs(r.points).toFixed(1)} points`}</strong>
        </li>
      ))}
    </ul>
  )
}

/** The picture on the first page: real loans in ten groups, from safest to riskiest, and how many defaulted. */
export function LoanDots({ card }: { card: Card }) {
  const total = card.groups.reduce((sum, g) => sum + g.loans, 0)
  const first = card.groups[0]
  const last = card.groups[card.groups.length - 1]
  if (!first || !last) return null
  return (
    <figure className="dots">
      <svg viewBox="0 0 500 396" role="img" aria-label={`Of the loans called safest, ${percent(first.actual, 0)} defaulted. Of those called riskiest, ${percent(last.actual, 0)} did.`}>
        {card.groups.map((g, column) => Array.from({ length: 20 }, (_, i) => {
          const bad = i < Math.round(g.actual * 20)
          return <circle key={`${column}-${i}`} cx={column * 54 + 7} cy={386 - i * 19.6} r={bad ? 8 : 6.5} className={bad ? 'bad' : 'fine'} />
        }))}
      </svg>
      <div><span>Called safest<strong>{percent(first.actual, 0)} defaulted</strong></span><span>Called riskiest<strong>{percent(last.actual, 0)} defaulted</strong></span></div>
      <figcaption>{count(total)} real loans the model had never seen, in ten groups. Each dot is one in twenty; the coral ones were not repaid.</figcaption>
    </figure>
  )
}
