import { Fragment, useState } from 'react'
import { DataTable, Empty, Icon, StatusBadge } from './components'
import { coverageLabel, dateLabel, hasHarborAlert, label, locations, positive, quantity, stockoutLabel, unavailable, urgencyOrder } from './format'

const purchasingHeaders = [
  'Product / SKU', 'Vendor', 'Lead time', 'Sellable', 'Weekly demand', 'Incoming POs',
  'Stockout', 'New order arrival', 'Safety stock', 'Order qty', 'Urgency',
]
const excessHeaders = [
  'Product / SKU', 'Physical', 'Sellable', 'Weekly demand', 'Coverage',
  'Excess', 'Expired', 'Short-dated', 'At risk', 'At Harbor',
]

function ProductButton({ row, onClick, expanded }) {
  return (
    <button className="product-button" onClick={onClick} aria-expanded={expanded}>
      <span><strong>{row.description}</strong><small>{row.item_code}</small></span>
      <Icon name={expanded ? 'down' : 'arrow'} size={15} />
    </button>
  )
}

function InventoryTable({ headers, count, children, name, className = '' }) {
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label={name}>
      <table className={'inventory-table ' + className}>
        <thead><tr>{headers.map((title) => <th key={title} scope="col">{title}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
      {!count && <Empty>No products match these filters.</Empty>}
    </div>
  )
}

function Search({ value, onChange }) {
  return (
    <label className="search">
      <Icon name="search" size={17} />
      <span className="sr-only">Search by product or SKU</span>
      <input type="search" value={value} onChange={(event) => onChange(event.target.value)} placeholder="Search by product or SKU" />
    </label>
  )
}

function matches(row, query) {
  return (row.description + ' ' + row.item_code).toLowerCase().includes(query.trim().toLowerCase())
}

export function PurchasingTable({ items, onOpen, search, setSearch, filter, setFilter }) {
  const rows = items.filter((row) => matches(row, search) && (!filter || row.urgency === filter))
    .sort((a, b) => urgencyOrder.indexOf(a.urgency) - urgencyOrder.indexOf(b.urgency))
  if (!items.length) return <Empty>No frozen products are available in the purchasing plan.</Empty>
  return (
    <>
      <div className="table-tools">
        <Search value={search} onChange={setSearch} />
        <select aria-label="Filter by urgency" value={filter} onChange={(event) => setFilter(event.target.value)}>
          <option value="">All statuses</option>
          {urgencyOrder.map((status) => <option key={status}>{status}</option>)}
        </select>
        <span className="result-count" aria-live="polite">{rows.length} of {items.length} products</span>
      </div>
      <InventoryTable name="Purchasing recommendations" headers={purchasingHeaders} count={rows.length}>
        {rows.map((row) => (
          <tr key={row.item_code}>
            <th scope="row"><ProductButton row={row} onClick={() => onOpen(row.item_code)} /></th>
            <td className="vendor-cell">{row.vendor_name || unavailable}</td>
            <td>{row.effective_lead_time_days === null ? unavailable : row.effective_lead_time_days + ' days'}</td>
            <td>{quantity(row.sellable_inventory, row.selling_unit)}</td>
            <td>{quantity(row.forecasted_weekly_demand, row.selling_unit)}</td>
            <td>
              {quantity(row.scheduled_incoming_quantity, row.selling_unit)}
              {row.next_scheduled_receipt && <small className="cell-note">Next {dateLabel(row.next_scheduled_receipt.date)}</small>}
              {positive(row.known_unscheduled_incoming_quantity) && <small className="cell-note caution">+ {quantity(row.known_unscheduled_incoming_quantity, row.selling_unit)} unscheduled</small>}
              {row.overdue_po_shortage && <small className="cell-note caution">Confirm ETA: overdue stock could cover shortage</small>}
              {row.manual_order_warnings?.map((warning) => <small key={warning} className="cell-note caution">{warning}</small>)}
            </td>
            <td className={row.urgency === 'Critical' ? 'critical-text' : ''}>{stockoutLabel(row)}</td>
            <td>{dateLabel(row.earliest_new_order_arrival_date, true)}</td>
            <td>{quantity(row.safety_stock_quantity, row.selling_unit)}</td>
            <td className="emphasis">{quantity(row.recommended_purchase_quantity, row.selling_unit)}</td>
            <td><StatusBadge status={row.urgency} /></td>
          </tr>
        ))}
      </InventoryTable>
    </>
  )
}

function ExcessDetails({ row }) {
  const affected = row.lots.filter((lot) => lot.status !== 'sellable' || positive(lot.excess_quantity) || positive(lot.at_risk_quantity))
  return (
    <div className="excess-details">
      <div className="excess-actions">
        <div>
          <h3>Recommended actions</h3>
          {row.recommended_actions.length ? <ul>{row.recommended_actions.map((action) => <li key={action}>{action}</li>)}</ul>
            : <p className="muted">No recommended actions for this SKU.</p>}
        </div>
        <div>
          <h3>Harbor Cold Storage</h3>
          <p>{quantity(row.harbor.excess_quantity, row.selling_unit)} excess · {quantity(row.harbor.expired_quantity, row.selling_unit)} expired</p>
          <p>{quantity(row.harbor.short_dated_quantity, row.selling_unit)} short-dated · {quantity(row.harbor.at_risk_quantity, row.selling_unit)} at risk</p>
        </div>
      </div>
      {!!row.data_quality_warnings.length && <div className="warning-box">
        <strong>Data to review</strong>
        <ul>{row.data_quality_warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>
      </div>}
      <h3>Affected lots</h3>
      <DataTable
        name="Affected lots" rows={affected} rowKey={(lot) => lot.location + lot.lot_no}
        empty="No affected lots were found for this SKU."
        columns={[
          ['Lot', (lot) => lot.lot_no],
          ['Location', (lot) => locations[lot.location] || lot.location],
          ['Original qty', (lot) => quantity(lot.original_quantity, lot.original_unit)],
          ['Expiry', (lot) => dateLabel(lot.expiry_date, true)],
          ['Status', (lot) => label(lot.status)],
          ['Excess', (lot) => quantity(lot.excess_quantity, row.selling_unit)],
          ['At risk', (lot) => quantity(lot.at_risk_quantity, row.selling_unit)],
          ['Becomes unsellable', (lot) => lot.projected_unsellable_date ? dateLabel(lot.projected_unsellable_date, true) : '—'],
        ]}
      />
    </div>
  )
}

export function ExcessTable({ data, search, setSearch, filter, setFilter }) {
  const [expanded, setExpanded] = useState(null)
  const items = data.items
  function inFilter(row) {
    if (filter === 'excess') return positive(row.excess_quantity)
    if (filter === 'harbor') return hasHarborAlert(row)
    return true
  }
  const rows = items.filter((row) => matches(row, search) && inFilter(row))
  if (!items.length) return <Empty>No frozen products are available for excess inventory review.</Empty>
  return (
    <>
      <div className="table-tools">
        <Search value={search} onChange={setSearch} />
        <select aria-label="Filter inventory exposure" value={filter} onChange={(event) => setFilter(event.target.value)}>
          <option value="">All inventory</option>
          <option value="excess">Sellable excess</option>
          <option value="harbor">Harbor alerts</option>
        </select>
        <span className="coverage-note">{data.coverage_weeks}-week excess window</span>
        <span className="result-count" aria-live="polite">{rows.length} of {items.length} products</span>
      </div>
      <InventoryTable name="Excess inventory" headers={excessHeaders} count={rows.length} className="excess-table">
        {rows.map((row) => (
          <Fragment key={row.item_code}>
            <tr>
              <th scope="row"><ProductButton row={row} expanded={expanded === row.item_code}
                onClick={() => setExpanded(expanded === row.item_code ? null : row.item_code)} /></th>
              <td>{quantity(row.total_physical_inventory, row.selling_unit)}</td>
              <td>{quantity(row.sellable_inventory, row.selling_unit)}</td>
              <td>{quantity(row.forecasted_weekly_demand, row.selling_unit)}</td>
              <td>{coverageLabel(row.inventory_coverage)}</td>
              <td className="emphasis">{quantity(row.excess_quantity, row.selling_unit)}</td>
              <td className={positive(row.expired_quantity) ? 'critical-text' : ''}>{quantity(row.expired_quantity, row.selling_unit)}</td>
              <td>{quantity(row.short_dated_quantity, row.selling_unit)}</td>
              <td>{quantity(row.at_risk_quantity, row.selling_unit)}</td>
              <td>{quantity(row.harbor.total_physical_inventory, row.selling_unit)}{hasHarborAlert(row) && <small className="cell-note caution">Review Harbor</small>}</td>
            </tr>
            {expanded === row.item_code && <tr className="expanded-row"><td colSpan={excessHeaders.length}><ExcessDetails row={row} /></td></tr>}
          </Fragment>
        ))}
      </InventoryTable>
    </>
  )
}

