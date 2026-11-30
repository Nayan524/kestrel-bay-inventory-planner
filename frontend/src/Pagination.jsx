import { useState } from 'react'

const PAGE_SIZES = [10, 25, 50]

export function usePage() {
  const [page, setPage] = useState(0)
  const [pageSize, setSize] = useState(PAGE_SIZES[0])

  function setPageSize(size) {
    setSize(size)
    setPage(0)
  }

  return { page, pageSize, setPage, setPageSize, reset: () => setPage(0) }
}

export function paginate(rows, page, pageSize) {
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize))
  const current = Math.min(page, pageCount - 1)
  const start = current * pageSize
  const end = Math.min(start + pageSize, rows.length)
  return { current, pageCount, start, end, total: rows.length, rows: rows.slice(start, end) }
}

export function Pagination({ name, controls, result }) {
  if (result.total <= PAGE_SIZES[0]) return null
  return (
    <nav className="pagination" aria-label={name + ' pagination'}>
      <span className="pagination-range" aria-live="polite">
        {result.start + 1}–{result.end} of {result.total}
      </span>
      <label className="pagination-size">
        Rows per page
        <select value={controls.pageSize} onChange={(event) => controls.setPageSize(Number(event.target.value))}>
          {PAGE_SIZES.map((size) => <option key={size} value={size}>{size}</option>)}
        </select>
      </label>
      <div className="pagination-buttons">
        <button className="button" type="button" disabled={result.current === 0}
          onClick={() => controls.setPage(result.current - 1)}>Previous</button>
        <span>Page {result.current + 1} of {result.pageCount}</span>
        <button className="button" type="button" disabled={result.current + 1 === result.pageCount}
          onClick={() => controls.setPage(result.current + 1)}>Next</button>
      </div>
    </nav>
  )
}

