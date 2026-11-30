const dateShort = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })
const dateLong = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
const numberFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })

export const unavailable = 'Unavailable'
export const urgencyOrder = ['Critical', 'Order this cycle', 'Needs review', 'No action']
export const locations = {
  NB: 'New Bedford', PVD: 'Providence', HCS: 'Harbor Cold Storage', 'QA-HOLD': 'QA hold', DAMAGED: 'Damaged',
}

export function dateLabel(value, year = false) {
  if (!value) return unavailable
  return (year ? dateLong : dateShort).format(new Date(value + 'T00:00:00Z'))
}

export function hasQuantity(value) {
  return value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value))
}

export function positive(value) {
  return hasQuantity(value) && Number(value) > 0
}

export function quantity(value, unit) {
  if (!hasQuantity(value)) return unavailable
  const text = numberFormat.format(Number(value))
  if (!unit) return text
  return text + ' ' + unit.toUpperCase()
}

export function label(value) {
  if (!value) return unavailable
  const words = value.replaceAll('_', ' ')
  return words[0].toUpperCase() + words.slice(1)
}

export function stockoutLabel(row) {
  if (row.projected_stockout_date) return dateLabel(row.projected_stockout_date, true)
  return row.requires_review ? unavailable : 'Not projected'
}

export function hasHarborAlert(item) {
  const harbor = item.harbor
  return [harbor.excess_quantity, harbor.expired_quantity, harbor.short_dated_quantity, harbor.at_risk_quantity].some(positive)
}

export function coverageLabel(coverage) {
  if (!coverage || coverage.status === 'inventory_unavailable') return unavailable
  if (coverage.status === 'no_demand') return 'No demand'
  if (coverage.status === 'incomplete_demand' && coverage.covered_days === 0) return unavailable
  if (coverage.covered_days === null || coverage.covered_days === undefined) return unavailable
  const lowerBound = ['covers_horizon', 'incomplete_demand'].includes(coverage.status)
  return (lowerBound ? 'At least ' : '') + coverage.covered_days + ' days'
}

export function purchasingAction(row) {
  if (row.urgency === 'Critical') {
    if (row.overdue_po_shortage) return 'Confirm an overdue delivery'
    if (positive(row.scheduled_incoming_quantity) || positive(row.known_unscheduled_incoming_quantity)) {
      return 'Ask the vendor to expedite delivery'
    }
    return null
  }
  if (row.urgency === 'Needs review') return 'Review the flagged information'
  if (row.urgency === 'Order this cycle' && positive(row.recommended_purchase_quantity)) {
    return 'Order ' + quantity(row.recommended_purchase_quantity, row.selling_unit)
  }
  return 'No purchase needed this cycle'
}

