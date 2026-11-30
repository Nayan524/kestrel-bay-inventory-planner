import { useEffect, useRef, useState } from 'react'
import { purchasingUrl, updatePurchaseOrderEta, useApi } from './api'
import { DataTable, Empty, Icon, RequestState, StatusBadge } from './components'
import { dateLabel, hasQuantity, label, locations, quantity, stockoutLabel, unavailable } from './format'

function Facts({ entries }) {
  return <dl className="facts">{entries.map(([title, value]) => (
    <div key={title}><dt>{title}</dt><dd>{value}</dd></div>
  ))}</dl>
}

function Section({ title, children, className = '' }) {
  return <section className={'detail-panel ' + className}><h2>{title}</h2>{children}</section>
}

function ProjectionChart({ days, stockoutDate, unit }) {
  if (!days.some((day) => hasQuantity(day.ending_quantity))) return <Empty>Inventory projection unavailable.</Empty>

  const left = 74, right = 744, top = 18, bottom = 192
  const maximum = Math.max(1, ...days.filter((day) => hasQuantity(day.ending_quantity)).map((day) => Number(day.ending_quantity)))
  const ceiling = Math.ceil(maximum)
  const x = (index) => left + (right - left) * index / Math.max(1, days.length - 1)
  const y = (value) => bottom - (bottom - top) * Number(value) / ceiling
  const paths = []
  let segment = []
  days.forEach((day, index) => {
    if (hasQuantity(day.ending_quantity)) segment.push([x(index), y(day.ending_quantity)])
    else if (segment.length) {
      paths.push(segment)
      segment = []
    }
  })
  if (segment.length) paths.push(segment)
  const marker = days.findIndex((day) => day.day === stockoutDate)
  const dates = Array.from(new Set([0, Math.round((days.length - 1) / 2), days.length - 1]))

  return (
    <figure className="projection-chart">
      <svg viewBox="0 0 764 225" role="img" aria-label={'Projected closing inventory. ' + (stockoutDate ? 'First projected stockout ' + dateLabel(stockoutDate, true) : 'No dated stockout in the projection.')}>
        {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
          const value = ceiling * fraction
          return <g key={fraction}><line x1={left} x2={right} y1={y(value)} y2={y(value)} className="chart-grid" />
            <text x={left - 10} y={y(value) + 4} textAnchor="end">{quantity(value)}</text></g>
        })}
        {dates.map((index, position) => <text key={index} x={x(index)} y={217}
          textAnchor={position === 0 ? 'start' : position === dates.length - 1 ? 'end' : 'middle'}>{dateLabel(days[index].day)}</text>)}
        {paths.map((points, index) => points.length === 1
          ? <circle key={index} cx={points[0][0]} cy={points[0][1]} r="4" fill="var(--teal)" />
          : <polyline key={index} className="chart-series" points={points.map((point) => point.join(',')).join(' ')} />)}
        {marker >= 0 && <line className="chart-marker" x1={x(marker)} x2={x(marker)} y1={top} y2={bottom} />}
      </svg>
      <figcaption>
        <span><i className="legend-line" />Closing inventory ({unit === 'CS' ? 'cases' : unit.toLowerCase()})</span>
        {stockoutDate && <span className="critical-text"><i className="legend-line dashed" />Projected stockout · {dateLabel(stockoutDate, true)}</span>}
      </figcaption>
    </figure>
  )
}

function DemandSections({ demand, show }) {
  return (
    <>
      <Section title="Demand forecast">
        <Facts entries={[['Weighted weekly baseline', show(demand.weighted_weekly_baseline)], ['Weeks used in baseline', demand.baseline_weeks]]} />
        {!!demand.seasonal_adjustments.length && <div className="season-factors">{demand.seasonal_adjustments.map((entry) => (
          <span key={entry.season}>{label(entry.season)} × {quantity(entry.factor)}{!entry.estimated && ' (neutral)'}</span>
        ))}</div>}
        <DataTable
          name="Weekly demand forecast" rows={demand.weekly_forecast} rowKey={(row) => row.week_start} empty="No weekly forecasts available."
          columns={[
            ['Week of', (row) => dateLabel(row.week_start, true)],
            ['Season', (row) => label(row.season)],
            ['Forecast', (row) => show(row.quantity)],
          ]}
        />
      </Section>
      <Section title="Historical weekly sales">
        <DataTable name="Historical weekly sales" rows={[...demand.historical_weekly_sales].reverse()}
          rowKey={(row) => row.week_start} empty="No historical shipments available."
          columns={[
            ['Week of', (row) => dateLabel(row.week_start, true)],
            ['Season', (row) => label(row.season)],
            ['Shipped', (row) => show(row.quantity)],
          ]}
        />
      </Section>
    </>
  )
}

function PurchaseOrderEtaEditor({ order, planningDate, onSaved }) {
  const [date, setDate] = useState(order.confirmed_arrival_date ?? '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function save(value) {
    setSaving(true)
    setError('')
    try {
      await updatePurchaseOrderEta(order.po_no, order.line_no, value)
      onSaved()
    } catch (failure) {
      setError(failure.message)
      setSaving(false)
    }
  }

  return (
    <details className="eta-editor">
      <summary>{order.confirmed_arrival_date ? 'Edit confirmed ETA' : 'Confirm ETA'}</summary>
      <form onSubmit={(event) => { event.preventDefault(); save(date) }}>
        <label>
          Confirmed arrival
          <input type="date" required min={planningDate} value={date}
            onChange={(event) => setDate(event.target.value)} disabled={saving} />
        </label>
        <div className="eta-actions">
          <button type="submit" className="button" disabled={saving}>{saving ? 'Saving…' : 'Save ETA'}</button>
          {order.confirmed_arrival_date && (
            <button type="button" className="button" disabled={saving} onClick={() => save(null)}>Clear ETA</button>
          )}
        </div>
        {error && <p role="alert" className="critical-text">{error}</p>}
      </form>
    </details>
  )
}

export function ProductAnalysis({ data, onEtaSaved }) {
  const row = data.summary
  const order = data.order_calculation
  const shortage = order.pre_arrival_shortage
  const show = (amount) => quantity(amount, row.selling_unit)

  return (
    <>
      <div className="detail-heading">
        <div><p className="detail-sku">{row.item_code}</p><h1>{row.description}</h1>
          <p className="muted">{row.vendor_name} · {row.effective_lead_time_days == null ? 'Lead time unavailable' : row.effective_lead_time_days + '-day lead time'} · {row.selling_unit === 'CS' ? 'Sold by the case' : 'Sold by the pound'}</p>
        </div>
        <StatusBadge status={row.urgency} />
      </div>
      <div className="detail-grid hero-detail">
        <Section title="Purchase recommendation" className="recommendation-panel">
          <p className="order-quantity">{show(order.recommended_purchase_quantity)}</p>
          <p className="explanation">{order.explanation}</p>
          <Facts entries={[
            ['Sellable now', show(row.sellable_inventory)],
            ['Stockout', stockoutLabel(row)],
            ['New order arrival', dateLabel(order.earliest_new_order_arrival_date, true)],
            ['Available at arrival', show(order.available_inventory_at_arrival)],
            ['Coverage period', order.coverage_start ? dateLabel(order.coverage_start) + ' – ' + dateLabel(order.coverage_end, true) : unavailable],
            ['Safety stock', show(order.safety_stock.quantity)],
            ['Demand shortfall', show(order.peak_shortage)],
            ['Closing stock requirement', show(order.closing_requirement)],
          ]} />
          {!!order.scheduled_incoming_during_coverage.length && <div className="scheduled-list">
            <strong>Receipts during coverage</strong>
            {order.scheduled_incoming_during_coverage.map((entry) => <div key={entry.date}>{dateLabel(entry.date, true)} · {show(entry.quantity)}</div>)}
          </div>}
          {shortage && <p className="shortage-note"><strong>Before arrival:</strong> {show(shortage.known_backlog_at_arrival)} backlog and {show(shortage.known_lost_sales)} lost demand.</p>}
        </Section>
        <Section title="Projected inventory" className="projection-panel">
          <ProjectionChart days={data.daily_inventory_projection} stockoutDate={row.projected_stockout_date} unit={row.selling_unit} />
          {data.daily_inventory_projection.some((day) => !day.demand_complete) && <p className="panel-caption caution">Some dates use incomplete demand.</p>}
          <p className="panel-caption">Projection through {dateLabel(data.projection_end, true)} · Inventory snapshot {dateLabel(data.inventory_snapshot_date, true)}</p>
        </Section>
      </div>
      {!!data.data_quality_warnings.length && <details className="warning-box quality-details">
        <summary>Data to review ({data.data_quality_warnings.length})</summary>
        <ul>{data.data_quality_warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>
      </details>}
      <Section title="Inventory by lot">
        <DataTable name="Inventory by lot" rows={data.inventory_lots} rowKey={(lot) => lot.location + lot.lot_no}
          empty="No inventory lots in the snapshot."
          columns={[
            ['Lot', (lot) => lot.lot_no],
            ['Warehouse', (lot) => locations[lot.location] || lot.location],
            ['On hand', (lot) => quantity(lot.original_quantity, lot.original_unit)],
            ['Sellable', (lot) => show(lot.normalized_sellable_quantity)],
            ['Expires', (lot) => dateLabel(lot.expiry_date, true)],
            ['Status', (lot) => <>{label(lot.status)}{lot.exclusion_reason && <small className="cell-note">{lot.exclusion_reason}</small>}</>],
          ]}
        />
      </Section>
      <div className="detail-grid supporting-detail"><DemandSections demand={data.demand} show={show} /></div>
      <Section title="Customer commitments">
        <DataTable name="Open customer commitments" rows={data.demand.open_customer_orders}
          rowKey={(entry) => entry.order_no + ':' + entry.line_no} empty="No open customer orders for this SKU."
          columns={[
            ['Order', (entry) => entry.order_no + ' · ' + entry.line_no],
            ['Customer', (entry) => entry.customer_name],
            ['Ordered', (entry) => quantity(entry.original_quantity, entry.original_unit)],
            ['Booked', (entry) => show(entry.normalized_quantity)],
            ['Scheduled shipment', (entry) => dateLabel(entry.scheduled_ship_date, true)],
            ['Planning due date', (entry) => dateLabel(entry.planning_due_date, true)],
          ]}
        />
      </Section>
      <Section title="Incoming purchase orders">
        <DataTable name="Incoming purchase orders" rows={data.open_purchase_orders}
          rowKey={(entry) => entry.po_no + ':' + entry.line_no} empty="No outstanding purchase orders for this SKU."
          columns={[
            ['PO / line', (entry) => entry.source === 'manual' ? entry.po_no + ' · Phone order' : entry.po_no + ' · ' + entry.line_no],
            ['Vendor', (entry) => entry.vendor_name],
            ['Ordered', (entry) => quantity(entry.ordered_quantity, entry.original_unit)],
            ['Received', (entry) => quantity(entry.received_quantity, entry.original_unit)],
            ['Outstanding', (entry) => show(entry.normalized_outstanding_quantity)],
            ['Recorded ETA', (entry) => dateLabel(entry.original_eta, true)],
            ['Planning ETA', (entry) => entry.included_in_dated_supply ? dateLabel(entry.effective_arrival_date, true) : 'Unscheduled'],
            ['Basis', (entry) => label(entry.arrival_basis)],
            ['Confirmed ETA', (entry) => entry.confirmed_arrival_date
              ? dateLabel(entry.confirmed_arrival_date, true) : 'Unconfirmed'],
            ['Update ETA', (entry) => entry.source === 'manual' ? '—' : (
              <PurchaseOrderEtaEditor order={entry} planningDate={data.planning_date} onSaved={onEtaSaved} />
            )],
          ]}
        />
      </Section>
    </>
  )
}

export default function ProductDetail({ sku, onBack, onEtaSaved }) {
  const request = useApi(purchasingUrl + '/' + encodeURIComponent(sku))
  const back = useRef(null)
  useEffect(() => { back.current?.focus() }, [])
  return (
    <div className="product-detail">
      <button className="back-button" ref={back} onClick={onBack}><Icon name="back" size={17} /> Back to purchasing recommendations</button>
      {request.status === 'ready' ? <ProductAnalysis data={request.data} onEtaSaved={() => { request.retry(); onEtaSaved() }} /> : <RequestState request={request} loading="Loading product analysis…" />}
    </div>
  )
}

