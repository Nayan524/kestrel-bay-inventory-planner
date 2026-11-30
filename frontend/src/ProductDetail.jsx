import { useEffect, useRef, useState } from 'react'
import { purchasingUrl, updatePurchaseOrderEta, useApi } from './api'
import { DataTable, Empty, Icon, RequestState } from './components'
import { dateLabel, hasQuantity, label, locations, positive, quantity, unavailable } from './format'

function Facts({ entries }) {
  return <dl className="facts">{entries.map(([title, value]) => (
    <div key={title}><dt>{title}</dt><dd>{value}</dd></div>
  ))}</dl>
}

function Section({ title, children, className = '', id }) {
  return <section id={id} className={'detail-panel ' + className}><h2>{title}</h2>{children}</section>
}

function ProjectionChart({ days, stockoutDate, unit }) {
  const marker = days.findIndex((day) => day.day === stockoutDate)
  const [selected, setSelected] = useState(null)
  if (!days.some((day) => hasQuantity(day.ending_quantity))) return <Empty>Inventory projection unavailable.</Empty>

  const index = Math.min(selected ?? Math.max(0, marker), days.length - 1)
  const day = days[index]
  const left = 74, right = 744, top = 33, bottom = 192
  const maximum = Math.max(1, ...days.filter((entry) => hasQuantity(entry.ending_quantity)).map((entry) => Number(entry.ending_quantity)))
  const ceiling = Math.ceil(maximum)
  const x = (point) => left + (right - left) * point / Math.max(1, days.length - 1)
  const y = (value) => bottom - (bottom - top) * Number(value) / ceiling
  const paths = []
  let segment = []
  days.forEach((entry, point) => {
    if (hasQuantity(entry.ending_quantity)) segment.push([x(point), y(entry.ending_quantity)])
    else if (segment.length) {
      paths.push(segment)
      segment = []
    }
  })
  if (segment.length) paths.push(segment)
  const dates = Array.from(new Set([0, Math.round((days.length - 1) / 2), days.length - 1]))
  const stockoutLabelAnchor = marker >= 0 && x(marker) > (left + right) / 2 ? 'end' : 'start'

  function selectFromChart(event) {
    const rect = event.currentTarget.getBoundingClientRect()
    const point = (event.clientX - rect.left) * 764 / rect.width
    const selectedIndex = Math.round((point - left) * (days.length - 1) / (right - left))
    setSelected(Math.min(days.length - 1, Math.max(0, selectedIndex)))
  }

  return (
    <figure className="projection-chart">
      <svg viewBox="0 0 764 225" role="img" onPointerDown={selectFromChart}
        aria-label={'Projected closing inventory. ' + (stockoutDate ? 'Expected stockout on ' + dateLabel(stockoutDate, true) : 'No dated stockout in the projection.')}>
        {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
          const value = ceiling * fraction
          return <g key={fraction}><line x1={left} x2={right} y1={y(value)} y2={y(value)} className="chart-grid" />
            <text x={left - 10} y={y(value) + 4} textAnchor="end">{quantity(value)}</text></g>
        })}
        {dates.map((point, position) => <text key={point} x={x(point)} y={217}
          textAnchor={position === 0 ? 'start' : position === dates.length - 1 ? 'end' : 'middle'}>{dateLabel(days[point].day)}</text>)}
        {paths.map((points, point) => points.length === 1
          ? <circle key={point} cx={points[0][0]} cy={points[0][1]} r="4" fill="var(--teal)" />
          : <polyline key={point} className="chart-series" points={points.map((pair) => pair.join(',')).join(' ')} />)}
        {days.map((entry, point) => positive(entry.incoming_quantity) && hasQuantity(entry.ending_quantity) && (
          <circle className="receipt-marker" key={entry.day} cx={x(point)} cy={y(entry.ending_quantity)} r="4">
            <title>{dateLabel(entry.day, true) + ' · Incoming ' + quantity(entry.incoming_quantity, unit)}</title>
          </circle>
        ))}
        {marker >= 0 && <g>
          <line className="chart-marker" x1={x(marker)} x2={x(marker)} y1={top} y2={bottom} />
          <text className="stockout-chart-label" x={x(marker)} y={21} textAnchor={stockoutLabelAnchor}>Expected stockout · {dateLabel(stockoutDate)}</text>
        </g>}
        {index !== marker && <line className="chart-selection" x1={x(index)} x2={x(index)} y1={top} y2={bottom} />}
      </svg>
      <figcaption>
        <span><i className="legend-line" />Closing inventory ({unit})</span>
        <span><i className="legend-receipt" />Scheduled receipt</span>
        {stockoutDate && <span className="critical-text"><i className="legend-line dashed" />Expected stockout · {dateLabel(stockoutDate, true)}</span>}
      </figcaption>
      <div className="chart-inspector">
        <label htmlFor="projection-date">Inspect date <strong>{dateLabel(day.day, true)}</strong></label>
        <input id="projection-date" type="range" min="0" max={days.length - 1}
          value={index} aria-valuetext={dateLabel(day.day, true)} onChange={(event) => setSelected(Number(event.target.value))} />
        <Facts entries={[
          ['Closing stock', quantity(day.ending_quantity, unit)],
          ['Booked demand', quantity(day.booked_quantity, unit)],
          ['Unbooked demand', quantity(day.unbooked_quantity, unit)],
          ['Incoming that day', quantity(day.incoming_quantity, unit)],
        ]} />
      </div>
    </figure>
  )
}

function DemandSections({ demand, show }) {
  return (
    <>
      <Section title="Demand forecast">
        <DataTable
          name="Weekly demand forecast" rows={demand.weekly_forecast} rowKey={(row) => row.week_start} empty="No weekly forecasts available."
          columns={[
            ['Week of', (row) => dateLabel(row.week_start, true)],
            ['Season', (row) => label(row.season)],
            ['Forecast', (row) => show(row.quantity)],
          ]}
        />
        <Facts entries={[['Weighted weekly baseline', show(demand.weighted_weekly_baseline)], ['Weeks used in baseline', demand.baseline_weeks]]} />
        {!!demand.seasonal_adjustments.length && <div className="season-factors">{demand.seasonal_adjustments.map((entry) => (
          <span key={entry.season}>{label(entry.season)} × {quantity(entry.factor)}{!entry.estimated && ' (neutral)'}</span>
        ))}</div>}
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
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const input = useRef(null)

  async function save(value) {
    if (saving || (value !== null && !input.current?.reportValidity())) return
    setSaving(true)
    setMessage('')
    setError('')
    try {
      await updatePurchaseOrderEta(order.po_no, order.line_no, value)
      setDate(value ?? '')
      setMessage(value === null ? 'ETA cleared' : 'ETA saved')
      onSaved()
    } catch (failure) {
      setError(failure.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <details className="eta-editor">
      <summary>{order.confirmed_arrival_date ? 'Edit confirmed ETA' : 'Confirm ETA'}</summary>
      <div className="eta-fields">
        <label>
          Confirmed arrival
          <input ref={input} type="date" required min={planningDate} value={date} disabled={saving}
            onChange={(event) => { setDate(event.target.value); setMessage(''); setError('') }}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.preventDefault()
                save(date)
              }
            }} />
        </label>
        <div className="eta-actions">
          <button type="button" className="button" disabled={saving} onClick={() => save(date)}>{saving ? 'Saving…' : 'Save ETA'}</button>
          {order.confirmed_arrival_date && (
            <button type="button" className="button" disabled={saving} onClick={() => save(null)}>Clear ETA</button>
          )}
        </div>
        {message && <p role="status" className="cell-note">{message}</p>}
        {error && <p role="alert" className="critical-text">{error}</p>}
      </div>
    </details>
  )
}

export function ProductAnalysis({ data, onEtaSaved, refreshing, refreshError, onRefresh }) {
  const row = data.summary
  const order = data.order_calculation
  const item = data.item_details
  const show = (amount) => quantity(amount, row.selling_unit)

  return (
    <>
      <div className="detail-heading">
        <div><p className="detail-sku">{row.item_code}</p><h1>{row.description}</h1>
          <p className="muted">{row.vendor_name} · {row.effective_lead_time_days == null ? 'Lead time unavailable' : row.effective_lead_time_days + '-day lead time'}</p>
        </div>

      </div>
      <Section title="SKU information" className="sku-overview">
        <Facts entries={[
          ['Category', item?.category ?? unavailable],
          ['Pack size', item?.pack_size ?? unavailable],
          ['Storage', label(item?.storage?.toLowerCase())],
          ['Selling unit', row.selling_unit],
          ['Nominal shelf life', item?.shelf_life_months == null ? unavailable : item.shelf_life_months + ' months'],
          ['UPC', item?.upc ?? unavailable],
          ['Default bin', item?.default_bin ?? unavailable],
        ]} />
      </Section>
      <div className="detail-grid action-detail">
        {Boolean(row.overdue_po_shortage || order.scheduled_incoming_during_coverage.length) && (
          <Section title="Supply and shortage notes">
            {row.overdue_po_shortage && <a className="next-step-link" href="#incoming-purchase-orders">Review overdue purchase orders</a>}
            {!!order.scheduled_incoming_during_coverage.length && <div className="scheduled-list">
              <strong>Receipts during coverage</strong>
              {order.scheduled_incoming_during_coverage.map((entry) => <div key={entry.date}>{dateLabel(entry.date, true)} · {show(entry.quantity)}</div>)}
            </div>}
          </Section>
        )}
        <Section title="Projected inventory" className="projection-panel">
          <ProjectionChart days={data.daily_inventory_projection} stockoutDate={row.projected_stockout_date} unit={row.selling_unit} />
          {data.daily_inventory_projection.some((day) => !day.demand_complete) && <p className="panel-caption caution">Some dates use incomplete demand.</p>}
          <p className="panel-caption">Projection through {dateLabel(data.projection_end, true)} · Inventory snapshot {dateLabel(data.inventory_snapshot_date, true)}</p>
        </Section>
      </div>
      {!!data.data_quality_warnings.length && <details className="warning-box quality-details" open={row.requires_review}>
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
            ['Booked quantity', (entry) => (
              <>
                {show(entry.normalized_quantity)}
                {entry.original_unit !== row.selling_unit && (
                  <small className="cell-note">Ordered {quantity(entry.original_quantity, entry.original_unit)}</small>
                )}
              </>
            )],
            ['Scheduled shipment', (entry) => dateLabel(entry.scheduled_ship_date, true)],
            ['Planning due date', (entry) => dateLabel(entry.planning_due_date, true)],
          ]}
        />
      </Section>
      <Section title="Incoming purchase orders" id="incoming-purchase-orders">
        {refreshing && <p role="status" className="muted cell-note">Updating the projection and recommendation…</p>}
        {refreshError && <div className="warning-box" role="alert">
          ETA saved, but the updated projection could not load. Showing the previous results.{' '}
          <button className="button" onClick={onRefresh}>Refresh SKU</button>
        </div>}
        <DataTable name="Incoming purchase orders" rows={data.open_purchase_orders}
          rowKey={(entry) => entry.po_no + ':' + entry.line_no} empty="No outstanding purchase orders for this SKU."
          columns={[
            ['PO / line', (entry) => entry.source === 'manual' ? entry.po_no + ' · Phone order' : entry.po_no + ' · ' + entry.line_no],
            ['Vendor', (entry) => entry.vendor_name],
            ['Ordered', (entry) => quantity(entry.ordered_quantity, entry.original_unit)],
            ['Received', (entry) => quantity(entry.received_quantity, entry.original_unit)],
            ['Outstanding', (entry) => show(entry.normalized_outstanding_quantity)],
            ['Original vendor ETA', (entry) => dateLabel(entry.original_eta, true)],
            ['Expected arrival', (entry) => entry.effective_arrival_date ? <>
              {dateLabel(entry.effective_arrival_date, true)}
              {!entry.included_in_dated_supply && <small className="cell-note caution">Quantity needs review</small>}
            </> : 'Arrival unconfirmed'],
            ['Date source', (entry) => entry.arrival_basis === 'overdue_unconfirmed'
              ? 'Overdue · check with the vendor' : label(entry.arrival_basis)],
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
      {request.status === 'ready' ? <ProductAnalysis data={request.data}
        refreshing={request.refreshing} refreshError={request.refreshError} onRefresh={request.refresh}
        onEtaSaved={() => { request.refresh(); onEtaSaved() }} />
        : <RequestState request={request} loading="Loading product analysis…" />}
    </div>
  )
}

