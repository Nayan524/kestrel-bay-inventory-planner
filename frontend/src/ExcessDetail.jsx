import { useEffect, useRef } from 'react'
import { DataTable, Icon } from './components'
import { coverageLabel, dateLabel, label, locations, positive, quantity } from './format'

function InventoryFacts({ title, entries }) {
  return (
    <section className="detail-panel">
      <h2>{title}</h2>
      <dl className="facts">
        {entries.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
      </dl>
    </section>
  )
}

export default function ExcessDetail({ item, report, onBack }) {
  const back = useRef(null)
  useEffect(() => { back.current?.focus({ preventScroll: true }) }, [])
  const show = (amount) => quantity(amount, item.selling_unit)
  const affected = item.lots.filter((lot) => (
    lot.status !== 'sellable' || positive(lot.excess_quantity) || positive(lot.at_risk_quantity)
  ))

  return (
    <div className="product-detail excess-detail">
      <button type="button" className="back-button" ref={back} onClick={onBack}>
        <Icon name="back" size={17} /> Back to Excess Inventory
      </button>
      <div className="detail-heading">
        <div>
          <p className="detail-sku">{item.item_code}</p>
          <h1>{item.description}</h1>
          <p className="muted">Inventory snapshot {dateLabel(report.inventory_snapshot_date, true)} · {report.coverage_weeks}-week excess window</p>
        </div>
      </div>
      <div className="detail-grid supporting-detail">
        <InventoryFacts title="Stock and demand" entries={[
          ['Physical inventory', show(item.total_physical_inventory)],
          ['Sellable inventory', show(item.sellable_inventory)],
          ['Weekly demand', show(item.forecasted_weekly_demand)],
          ['Inventory coverage', coverageLabel(item.inventory_coverage)],
        ]} />
        <InventoryFacts title="Harbor Cold Storage" entries={[
          ['Total stored', show(item.harbor.total_physical_inventory)],
          ['Sellable', show(item.harbor.sellable_inventory)],
          ['Excess', show(item.harbor.excess_quantity)],
          ['Expired', show(item.harbor.expired_quantity)],
          ['Short-dated', show(item.harbor.short_dated_quantity)],
          ['At risk', show(item.harbor.at_risk_quantity)],
        ]} />
      </div>
      {!!item.recommended_actions.length && <section className="detail-panel">
        <h2>Recommended actions</h2>
        <ul className="detail-actions">{item.recommended_actions.map((action) => <li key={action}>{action}</li>)}</ul>
      </section>}
      {!!item.data_quality_warnings.length && <section className="warning-box">
        <strong>Data to review</strong>
        <ul>{item.data_quality_warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>
      </section>}
      <section className="detail-panel">
        <h2>Affected lots</h2>
        <DataTable
          name="Affected lots" rows={affected} rowKey={(lot) => lot.location + ':' + lot.lot_no}
          empty="No affected lots were found for this SKU."
          columns={[
            ['Lot', (lot) => lot.lot_no],
            ['Location', (lot) => locations[lot.location] || lot.location],
            ['Original qty', (lot) => quantity(lot.original_quantity, lot.original_unit)],
            ['Expiry', (lot) => dateLabel(lot.expiry_date, true)],
            ['Status', (lot) => label(lot.status)],
            ['Excess', (lot) => show(lot.excess_quantity)],
            ['At risk', (lot) => show(lot.at_risk_quantity)],
            ['Becomes unsellable', (lot) => lot.projected_unsellable_date ? dateLabel(lot.projected_unsellable_date, true) : '—'],
          ]}
        />
      </section>
    </div>
  )
}

