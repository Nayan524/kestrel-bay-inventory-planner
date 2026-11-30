import { paginate, Pagination, usePage } from './Pagination'
import { unavailable } from './format'

export function Icon({ name, size = 18 }) {
  const paths = {
    search: <><circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/></>,
    calendar: <><rect x="4" y="6" width="16" height="15" rx="2"/><path d="M8 3v6m8-6v6M4 11h16"/></>,
    alert: <><path d="M10.3 5 3 18a1 1 0 0 0 .9 1.5h16.2a1 1 0 0 0 .9-1.5L13.7 5a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4m0 3h.01"/></>,
    cart: <><path d="M3 4h2l2.5 11h10.8l2-7H6"/><circle cx="9" cy="19" r="1"/><circle cx="17" cy="19" r="1"/></>,
    box: <><path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Zm0 9 8-4.5M12 12 4 7.5M12 12v9m-4-16 8 4.5"/></>,
    warehouse: <><path d="M3 21V9l9-6 9 6v12M3 21h18M7 21V11h10v10M7 15h10m-10 3h10"/></>,
    arrow: <path d="m9 6 6 6-6 6"/>,
    down: <path d="m6 9 6 6 6-6"/>,
    back: <path d="m12 5-7 7 7 7M5 12h14"/>,
    chart: <path d="M4 4v16h16M7 14l4-4 4 3 5-6"/>,
    layers: <path d="m12 4 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5"/>,
  }
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>
}

export function StatusBadge({ status }) {
  const tone = { Critical: 'red', 'Order this cycle': 'amber', 'Needs review': 'gray', 'No action': 'green' }[status] || 'gray'
  return <span className={'status-badge ' + tone}><span className="status-dot" />{status || unavailable}</span>
}

export function RequestState({ request, loading }) {
  if (request.status === 'loading') return <div className="state" role="status">{loading}</div>
  if (request.status === 'error') return (
    <div className="state" role="alert">
      <strong>Couldn’t load data</strong>
      <p>{request.message}</p>
      <button className="button" onClick={request.retry}>Try again</button>
    </div>
  )
  return null
}

export function Empty({ children }) {
  return <div className="state">{children}</div>
}

export function DataTable({ columns, rows, empty, rowKey, name }) {
  const pagination = usePage()
  const page = paginate(rows, pagination.page, pagination.pageSize)
  if (!rows.length) return <Empty>{empty}</Empty>
  return (
    <>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={name}>
        <table className="detail-table">
          <thead><tr>{columns.map(([title]) => <th key={title} scope="col">{title}</th>)}</tr></thead>
          <tbody>{page.rows.map((row) => (
            <tr key={rowKey(row)}>{columns.map(([title, render]) => <td key={title}>{render(row)}</td>)}</tr>
          ))}</tbody>
        </table>
      </div>
      <Pagination name={name} controls={pagination} result={page} />
    </>
  )
}

