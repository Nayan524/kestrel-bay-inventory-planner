import { Empty, Icon, StatusBadge } from './components'
import { paginate, Pagination } from './Pagination'
import { coverageLabel, dateLabel, hasHarborAlert, positive, purchasingAction, quantity, stockoutLabel, urgencyOrder } from './format'

const purchasingHeaders = [
  'Product / SKU', 'Expected stockout', 'New order arrival', 'Suggested order', 'Next step',
]
const excessHeaders = [
  'Product / SKU', 'Coverage',
  'Excess', 'Expired', 'Short-dated', 'At risk', 'Harbor stock', 'Next step',
]

function ProductButton({ row, onClick }) {
  return (
    <button className="product-button" onClick={onClick}>
      <span><strong>{row.description}</strong><small>{row.item_code}</small></span>
      <Icon name="arrow" size={15} />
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

function TableContext({ filter, clearFilter }) {
  return <div className="table-context">
    {filter && <div className="active-filter"><span>Showing {filter}</span>
      <button type="button" onClick={clearFilter}>Clear filter</button>
    </div>}
    <small className="unit-key">CS = cases · LB = pounds</small>
  </div>
}

function matches(row, query) {
  return (row.description + ' ' + row.item_code).toLowerCase().includes(query.trim().toLowerCase())
}

export function PurchasingTable({ items, onOpen, search, setSearch, filter, setFilter, pagination }) {
  const rows = items.filter((row) => matches(row, search) && (!filter || row.urgency === filter))
    .sort((a, b) => urgencyOrder.indexOf(a.urgency) - urgencyOrder.indexOf(b.urgency))
  const page = paginate(rows, pagination.page, pagination.pageSize)
  if (!items.length) return <Empty>No frozen products are available in the purchasing plan.</Empty>
  return (
    <>
      <div className="table-tools">
        <Search value={search} onChange={setSearch} />
        <select aria-label="Filter by urgency" value={filter} onChange={(event) => setFilter(event.target.value)}>
          <option value="">All</option>
          {urgencyOrder.map((status) => <option key={status}>{status}</option>)}
        </select>
        <span className="result-count" aria-live="polite">{rows.length} of {items.length} products</span>
      </div>
      <TableContext filter={filter || (search.trim() && 'search results')} clearFilter={() => { setSearch(''); setFilter('') }} />
      <InventoryTable className="purchasing-table" name="Purchasing recommendations" headers={purchasingHeaders} count={rows.length}>
        {page.rows.map((row) => {
          const action = ['Critical', 'Needs review'].includes(row.urgency) ? purchasingAction(row) : null
          return (
            <tr key={row.item_code}>
              <th scope="row"><ProductButton row={row} onClick={() => onOpen(row.item_code)} /></th>
              <td className={row.urgency === 'Critical' ? 'critical-text' : ''}>{stockoutLabel(row)}</td>
              <td>{dateLabel(row.earliest_new_order_arrival_date, true)}</td>
              <td className="emphasis">{quantity(row.recommended_purchase_quantity, row.selling_unit)}</td>
              <td className="next-step-cell">
                <StatusBadge status={row.urgency} />
                {action && <button type="button" className="next-step-link" onClick={() => onOpen(row.item_code)}>
                  {action}
                </button>}
                {row.manual_order_warnings?.map((warning) => <small key={warning} className="cell-note caution">{warning}</small>)}
              </td>
            </tr>
          )
        })}
      </InventoryTable>
      <Pagination name="Purchasing recommendations" controls={pagination} result={page} />
    </>
  )
}

export function ExcessTable({ data, onOpen, search, setSearch, filter, setFilter, pagination }) {
  const items = data.items
  function inFilter(row) {
    if (filter === 'excess') return positive(row.excess_quantity)
    if (filter === 'harbor') return hasHarborAlert(row)
    return true
  }
  const rows = items.filter((row) => matches(row, search) && inFilter(row))
  const page = paginate(rows, pagination.page, pagination.pageSize)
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
      <TableContext filter={filter === 'harbor' ? 'Harbor alerts' : filter === 'excess' ? 'sellable excess' : search.trim() && 'search results'}
        clearFilter={() => { setSearch(''); setFilter('') }} />
      <InventoryTable name="Excess inventory" headers={excessHeaders} count={rows.length} className="excess-table">
        {page.rows.map((row) => (
          <tr key={row.item_code}>
            <th scope="row"><ProductButton row={row} onClick={() => onOpen(row.item_code)} /></th>
            <td>{coverageLabel(row.inventory_coverage)}</td>
            <td className="emphasis">{quantity(row.excess_quantity, row.selling_unit)}</td>
            <td className={positive(row.expired_quantity) ? 'critical-text' : ''}>{quantity(row.expired_quantity, row.selling_unit)}</td>
            <td>{quantity(row.short_dated_quantity, row.selling_unit)}</td>
            <td>{quantity(row.at_risk_quantity, row.selling_unit)}</td>
            <td>{quantity(row.harbor.total_physical_inventory, row.selling_unit)}</td>
            <td className="next-step-cell">
              {row.recommended_actions.length || row.data_quality_warnings.length
                ? <button type="button" className="next-step-link" onClick={() => onOpen(row.item_code)}>
                    {row.recommended_actions[0] || 'Review the flagged information'}
                  </button>
                : 'No action'}
            </td>
          </tr>
        ))}
      </InventoryTable>
      <Pagination name="Excess inventory" controls={pagination} result={page} />
    </>
  )
}

