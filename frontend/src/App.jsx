import { useRef, useState } from 'react'
import { excessUrl, purchasingUrl, useApi } from './api'
import { Icon, RequestState } from './components'
import { dateLabel, hasHarborAlert, positive, quantity } from './format'
import { usePage } from './Pagination'
import ProductDetail from './ProductDetail'
import ExcessDetail from './ExcessDetail'
import { ExcessTable, PurchasingTable } from './Tables'
import './styles.css'

const tabs = [
  ['purchasing', 'Purchasing Recommendations'],
  ['excess', 'Excess Inventory'],
]

function SummaryCard({ name, count, status, icon, tone, onClick, selected }) {
  const value = status === 'ready' ? quantity(count) : status === 'loading' ? '—' : 'Unavailable'
  return (
    <button className={'summary-card ' + (selected ? 'selected' : '')} disabled={status !== 'ready'}
      onClick={onClick} aria-pressed={selected} aria-label={name + ': ' + value}>
      <span className={'metric-icon ' + tone}><Icon name={icon} /></span>
      <span className="metric-label">{name}</span>
      <strong className={'metric-value ' + (status === 'error' ? 'metric-unavailable' : '')}>{value}</strong>
    </button>
  )
}

export default function App({ username, onSignOut, signingOut, logoutError }) {
  const purchasing = useApi(purchasingUrl)
  const excess = useApi(excessUrl)
  const [tab, setTab] = useState('purchasing')
  const [sku, setSku] = useState(null)
  const [excessSku, setExcessSku] = useState(null)
  const [purchasingSearch, setPurchasingSearch] = useState('')
  const [excessSearch, setExcessSearch] = useState('')
  const [urgency, setUrgency] = useState('')
  const [exposure, setExposure] = useState('')
  const tabButtons = useRef({})
  const refreshPurchasingOnReturn = useRef(false)
  const purchasingPage = usePage()
  const excessPage = usePage()
  const overview = purchasing.data || excess.data
  const recommendations = purchasing.data?.recommendations ?? []
  const inventory = excess.data?.items ?? []
  const selectedExcess = inventory.find((item) => item.item_code === excessSku)
  const excessListScroll = useRef(0)
  const activeRequest = tab === 'purchasing' ? purchasing : excess

  function chooseCard(target, filter) {
    setTab(target)
    if (target === 'purchasing') {
      purchasingPage.reset()
      setPurchasingSearch('')
      setUrgency(filter)
    } else {
      excessPage.reset()
      setExcessSearch('')
      setExposure(filter)
    }
  }

  function openProduct(itemCode) {
    setSku(itemCode)
    window.scrollTo(0, 0)
  }

  function closeProduct() {
    setSku(null)
    if (refreshPurchasingOnReturn.current) {
      refreshPurchasingOnReturn.current = false
      purchasing.refresh()
    }
  }

  function openExcess(itemCode) {
    excessListScroll.current = window.scrollY
    setExcessSku(itemCode)
    window.scrollTo(0, 0)
  }

  function closeExcess() {
    setExcessSku(null)
    window.requestAnimationFrame(() => window.scrollTo(0, excessListScroll.current))
  }

  function keyTabs(event) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
    event.preventDefault()
    const target = event.key === 'Home' ? 'purchasing' : event.key === 'End' ? 'excess'
      : tab === 'purchasing' ? 'excess' : 'purchasing'
    setTab(target)
    tabButtons.current[target]?.focus()
  }

  return (
    <>
      <header className="top-header">
        <div className="top-inner">
          <div className="brand"><span className="brand-mark"><Icon name="layers" size={22} /></span><span>Kestrel Bay Seafood</span></div>
          <div className="header-controls">
            <div className="planning-date"><Icon name="calendar" size={16} /><span>Planning date</span><strong>{dateLabel(overview?.planning_date, true)}</strong></div>
            {onSignOut && <button className="button signout-button" aria-label={'Sign out ' + username}
              onClick={onSignOut} disabled={signingOut}>{signingOut ? 'Signing out…' : 'Sign out'}</button>}
          </div>
        </div>
      </header>
      <main className="main">
        {logoutError && <p role="alert" className="warning-box">{logoutError}</p>}
        {sku ? <ProductDetail key={sku} sku={sku} onBack={closeProduct} onEtaSaved={() => { refreshPurchasingOnReturn.current = true }} /> : selectedExcess ? (
          <ExcessDetail key={excessSku} item={selectedExcess} report={excess.data} onBack={closeExcess} />
        ) : (
          <>
            <div className="page-heading">
              <h1>Inventory planner</h1>
              <p className="muted">Inventory snapshot <strong>{dateLabel(overview?.inventory_snapshot_date, true)}</strong></p>
            </div>
            <section className="summary-grid" aria-label="Inventory summary">
              <SummaryCard name="Stockout before delivery" status={purchasing.status} icon="alert" tone="red"
                count={recommendations.filter((row) => row.urgency === 'Critical').length}
                selected={tab === 'purchasing' && urgency === 'Critical'} onClick={() => chooseCard('purchasing', 'Critical')} />
              <SummaryCard name="Order this cycle" status={purchasing.status} icon="cart" tone="amber"
                count={recommendations.filter((row) => row.urgency === 'Order this cycle').length}
                selected={tab === 'purchasing' && urgency === 'Order this cycle'} onClick={() => chooseCard('purchasing', 'Order this cycle')} />
              <SummaryCard name="Excess stock" status={excess.status} icon="box" tone="teal"
                count={inventory.filter((row) => positive(row.excess_quantity)).length}
                selected={tab === 'excess' && exposure === 'excess'} onClick={() => chooseCard('excess', 'excess')} />
              <SummaryCard name="Review Harbor stock" status={excess.status} icon="warehouse" tone="blue"
                count={inventory.filter(hasHarborAlert).length}
                selected={tab === 'excess' && exposure === 'harbor'} onClick={() => chooseCard('excess', 'harbor')} />
            </section>
            {tab === 'purchasing' && purchasing.refreshError && <div className="warning-box" role="alert">
              The purchasing summary could not refresh. Showing the previous results.{' '}
              <button className="button" onClick={purchasing.refresh}>Refresh summary</button>
            </div>}
            <section className="workspace-panel">
              <div className="tabs" role="tablist" aria-label="Inventory views" onKeyDown={keyTabs}>
                {tabs.map(([id, title]) => (
                  <button key={id} id={id + '-tab'} ref={(element) => { tabButtons.current[id] = element }}
                    type="button" role="tab" aria-selected={tab === id} tabIndex={tab === id ? 0 : -1}
                    aria-controls={id + '-panel'} onClick={() => setTab(id)}>{title}</button>
                ))}
              </div>
              <div role="tabpanel" id="purchasing-panel" aria-labelledby="purchasing-tab" hidden={tab !== 'purchasing'}>
                {tab === 'purchasing' && (activeRequest.status === 'ready'
                  ? <PurchasingTable items={recommendations} onOpen={openProduct} search={purchasingSearch}
                      pagination={purchasingPage} filter={urgency}
                      setSearch={(value) => { purchasingPage.reset(); setPurchasingSearch(value) }}
                      setFilter={(value) => { purchasingPage.reset(); setUrgency(value) }} />
                  : <RequestState request={purchasing} loading="Loading purchasing recommendations…" />)}
              </div>
              <div role="tabpanel" id="excess-panel" aria-labelledby="excess-tab" hidden={tab !== 'excess'}>
                {tab === 'excess' && (activeRequest.status === 'ready'
                  ? <ExcessTable data={excess.data} onOpen={openExcess} search={excessSearch} filter={exposure} pagination={excessPage}
                      setSearch={(value) => { excessPage.reset(); setExcessSearch(value) }}
                      setFilter={(value) => { excessPage.reset(); setExposure(value) }} />
                  : <RequestState request={excess} loading="Loading excess inventory…" />)}
              </div>
            </section>
          </>
        )}
      </main>
    </>
  )
}

