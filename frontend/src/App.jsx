import { useRef, useState } from 'react'
import { excessUrl, purchasingUrl, useApi } from './api'
import { Icon, RequestState } from './components'
import { dateLabel, hasHarborAlert, positive, quantity } from './format'
import ProductDetail from './ProductDetail'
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

export default function App() {
  const purchasing = useApi(purchasingUrl)
  const excess = useApi(excessUrl)
  const [tab, setTab] = useState('purchasing')
  const [sku, setSku] = useState(null)
  const [purchasingSearch, setPurchasingSearch] = useState('')
  const [excessSearch, setExcessSearch] = useState('')
  const [urgency, setUrgency] = useState('')
  const [exposure, setExposure] = useState('')
  const tabButtons = useRef({})
  const overview = purchasing.data || excess.data
  const recommendations = purchasing.data?.recommendations ?? []
  const inventory = excess.data?.items ?? []
  const activeRequest = tab === 'purchasing' ? purchasing : excess

  function chooseCard(target, filter) {
    setTab(target)
    if (target === 'purchasing') {
      setPurchasingSearch('')
      setUrgency(filter)
    } else {
      setExcessSearch('')
      setExposure(filter)
    }
  }

  function openProduct(itemCode) {
    setSku(itemCode)
    window.scrollTo(0, 0)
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
          <div className="planning-date"><Icon name="calendar" size={16} /><span>Planning date</span><strong>{dateLabel(overview?.planning_date, true)}</strong></div>
        </div>
      </header>
      <main className="main">
        {sku ? <ProductDetail key={sku} sku={sku} onBack={() => setSku(null)} onEtaSaved={purchasing.retry} /> : (
          <>
            <div className="page-heading">
              <h1>Inventory planner</h1>
              <p className="muted">Inventory snapshot <strong>{dateLabel(overview?.inventory_snapshot_date, true)}</strong></p>
            </div>
            <section className="summary-grid" aria-label="Inventory summary">
              <SummaryCard name="Critical stockout risks" status={purchasing.status} icon="alert" tone="red"
                count={recommendations.filter((row) => row.urgency === 'Critical').length}
                selected={tab === 'purchasing' && urgency === 'Critical'} onClick={() => chooseCard('purchasing', 'Critical')} />
              <SummaryCard name="Products requiring orders" status={purchasing.status} icon="cart" tone="amber"
                count={recommendations.filter((row) => row.urgency === 'Order this cycle').length}
                selected={tab === 'purchasing' && urgency === 'Order this cycle'} onClick={() => chooseCard('purchasing', 'Order this cycle')} />
              <SummaryCard name="Overstocked products" status={excess.status} icon="box" tone="teal"
                count={inventory.filter((row) => positive(row.excess_quantity)).length}
                selected={tab === 'excess' && exposure === 'excess'} onClick={() => chooseCard('excess', 'excess')} />
              <SummaryCard name="Harbor storage alerts" status={excess.status} icon="warehouse" tone="blue"
                count={inventory.filter(hasHarborAlert).length}
                selected={tab === 'excess' && exposure === 'harbor'} onClick={() => chooseCard('excess', 'harbor')} />
            </section>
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
                      setSearch={setPurchasingSearch} filter={urgency} setFilter={setUrgency} />
                  : <RequestState request={purchasing} loading="Loading purchasing recommendations…" />)}
              </div>
              <div role="tabpanel" id="excess-panel" aria-labelledby="excess-tab" hidden={tab !== 'excess'}>
                {tab === 'excess' && (activeRequest.status === 'ready'
                  ? <ExcessTable data={excess.data} search={excessSearch} setSearch={setExcessSearch} filter={exposure} setFilter={setExposure} />
                  : <RequestState request={excess} loading="Loading excess inventory…" />)}
              </div>
            </section>
          </>
        )}
      </main>
    </>
  )
}

