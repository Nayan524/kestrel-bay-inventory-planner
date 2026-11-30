import { useEffect, useState } from 'react'

export const purchasingUrl = '/api/purchasing/recommendations'
export const excessUrl = '/api/inventory/excess'

export async function updatePurchaseOrderEta(poNumber, lineNumber, confirmedDate) {
  const path = '/api/purchasing/purchase-orders/' + encodeURIComponent(poNumber) + '/lines/' + lineNumber + '/eta'
  const response = await fetch(path, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Protection': '1' },
    body: JSON.stringify({ confirmed_arrival_date: confirmedDate }),
  })
  signalExpiredSession(response)
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not save the confirmed ETA. Try again.')
  }
}

export const authenticationExpiredEvent = 'kestrel-authentication-expired'

export async function authRequest(action, options = {}) {
  const response = await fetch('/api/auth/' + action, {
    ...options,
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Protection': '1' },
  })
  if (action === 'me' && response.status === 401) return null
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : 'Unable to reach the sign-in service. Try again.')
  }
  return response.status === 204 ? null : response.json()
}

function signalExpiredSession(response) {
  if (response.status === 401) window.dispatchEvent(new Event(authenticationExpiredEvent))
}

export function useApi(url) {
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState({ status: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const response = await fetch(url, { signal: controller.signal, cache: 'no-store' })
        if (!controller.signal.aborted) signalExpiredSession(response)
        if (!response.ok) {
          if (response.status === 404) throw new Error('This product is no longer available in the purchasing plan.')
          throw new Error('The inventory service could not load this data. Try again.')
        }
        const data = await response.json()
        if (!controller.signal.aborted) setState({ status: 'ready', data })
      } catch (error) {
        if (!controller.signal.aborted) {
          const message = error instanceof TypeError
            ? 'Unable to reach the inventory service. Check that the backend is running and try again.'
            : error.message
          setState((current) => current.status === 'ready'
            ? { ...current, refreshing: false, refreshError: message }
            : { status: 'error', message })
        }
      }
    }
    load()
    return () => controller.abort()
  }, [url, attempt])

  function retry() {
    setState({ status: 'loading' })
    setAttempt((current) => current + 1)
  }

  function refresh() {
    setState((current) => current.status === 'ready'
      ? { ...current, refreshing: true, refreshError: null }
      : { status: 'loading' })
    setAttempt((current) => current + 1)
  }

  return { ...state, retry, refresh }
}

