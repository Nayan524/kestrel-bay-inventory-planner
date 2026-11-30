import { useState } from 'react'
import { Empty } from './components'
import { dateLabel, hasQuantity, quantity } from './format'

export default function WeeklyDemandChart({ weeks, unit, series, empty }) {
  const [selected, setSelected] = useState(null)
  const values = weeks.filter((week) => hasQuantity(week.quantity))
  if (!values.length) return <Empty>{empty}</Empty>

  const left = 71, right = 438, top = 14, bottom = 153
  const maximum = Math.max(...values.map((week) => Number(week.quantity)))
  const magnitude = maximum ? 10 ** Math.floor(Math.log10(maximum / 4)) : 1
  const step = Math.max(1, Math.ceil(maximum / magnitude / 4)) * magnitude
  const x = (index) => weeks.length === 1 ? (left + right) / 2
    : left + (right - left) * index / (weeks.length - 1)
  const y = (value) => bottom - (bottom - top) * Number(value) / (4 * step)

  let path = ''
  let previousAvailable = false
  weeks.forEach((week, index) => {
    const available = hasQuantity(week.quantity)
    if (available) path += (previousAvailable ? ' L ' : ' M ') + x(index) + ' ' + y(week.quantity)
    previousAvailable = available
  })
  const ticks = [...new Set([0, Math.round((weeks.length - 1) / 2), weeks.length - 1])]
  const active = weeks.find((week) => week.week_start === selected)

  function pointLabel(week) {
    const factor = hasQuantity(week.seasonal_factor) ? ' · Seasonal adjustment × ' + week.seasonal_factor : ''
    return dateLabel(week.week_start, true) + ' · ' + week.quantity + ' ' + unit + factor
  }

  return (
    <figure className="weekly-demand-chart">
      <div className="weekly-demand-readout">{active ? pointLabel(active) : series + ' (' + unit + ')'}</div>
      <svg viewBox="0 0 450 180" role="group" aria-label={series + ' by week in ' + unit}
        onPointerLeave={() => setSelected(null)}>
        {[0, 1, 2, 3, 4].map((tick) => {
          const value = tick * step
          return <g key={tick} aria-hidden="true">
            <line x1={left} x2={right} y1={y(value)} y2={y(value)} className="chart-grid" />
            <text x={left - 8} y={y(value) + 4} textAnchor="end">{quantity(value, unit)}</text>
          </g>
        })}
        <path className="chart-series" d={path} aria-hidden="true" />
        {ticks.map((index) => <text key={index} x={x(index)} y={173} aria-hidden="true"
          textAnchor={ticks.length === 1 ? 'middle' : index === 0 ? 'start' : index === weeks.length - 1 ? 'end' : 'middle'}>
          {dateLabel(weeks[index].week_start)}
        </text>)}
        {weeks.map((week, index) => hasQuantity(week.quantity) && (
          <circle key={week.week_start} cx={x(index)} cy={y(week.quantity)}
            r={selected === week.week_start ? 5 : 3} tabIndex={0} role="img" aria-label={pointLabel(week)}
            onPointerEnter={() => setSelected(week.week_start)} onClick={() => setSelected(week.week_start)}
            onFocus={() => setSelected(week.week_start)} onBlur={() => setSelected(null)} />
        ))}
      </svg>
      <figcaption>Week starting Monday</figcaption>
    </figure>
  )
}
