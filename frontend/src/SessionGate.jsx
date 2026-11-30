import { useEffect, useState } from 'react'
import App from './App'
import { authenticationExpiredEvent, authRequest } from './api'
import { Icon } from './components'

function SignIn({ onSignedIn }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setError('')
    setBusy(true)
    try {
      const user = await authRequest('login', {
        method: 'POST',
        body: JSON.stringify({ username: fields.get('username'), password: fields.get('password') }),
      })
      onSignedIn(user)
    } catch (failure) {
      setError(failure.message)
      setBusy(false)
    }
  }

  return (
    <main className="signin-shell">
      <section className="signin-card" aria-labelledby="signin-title">
        <div className="brand"><span className="brand-mark"><Icon name="layers" size={22} /></span>Kestrel Bay Seafood</div>
        <h1 id="signin-title">Sign in</h1>
        <form className="signin-form" onSubmit={submit}>
          <label>Username<input name="username" autoComplete="username" required maxLength={64} /></label>
          <label>Password<input type="password" name="password" autoComplete="current-password" required maxLength={256} /></label>
          {error && <p role="alert" className="critical-text">{error}</p>}
          <button type="submit" className="button signin-submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        </form>
      </section>
    </main>
  )
}

export default function SessionGate() {
  const [state, setState] = useState({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [logout, setLogout] = useState({ pending: false, error: '' })

  useEffect(() => {
    const controller = new AbortController()
    const expire = () => setState({ status: 'signed-out' })
    window.addEventListener(authenticationExpiredEvent, expire)
    authRequest('me', { signal: controller.signal }).then((user) => {
      if (!controller.signal.aborted) setState(user ? { status: 'signed-in', user } : { status: 'signed-out' })
    }).catch((error) => {
      if (!controller.signal.aborted) setState({ status: 'error', message: error.message })
    })
    return () => {
      controller.abort()
      window.removeEventListener(authenticationExpiredEvent, expire)
    }
  }, [attempt])

  async function signOut() {
    setLogout({ pending: true, error: '' })
    try {
      await authRequest('logout', { method: 'POST' })
      setState({ status: 'signed-out' })
      setLogout({ pending: false, error: '' })
    } catch (error) {
      setLogout({ pending: false, error: error.message })
    }
  }

  if (state.status === 'signed-in') {
    return <App username={state.user.username} onSignOut={signOut} signingOut={logout.pending} logoutError={logout.error} />
  }
  if (state.status === 'signed-out') return <SignIn onSignedIn={(user) => setState({ status: 'signed-in', user })} />
  return <main className="signin-shell">
    {state.status === 'loading' ? <div role="status">Checking your session…</div> :
      <div className="signin-card" role="alert">
        <p>{state.message}</p>
        <button className="button" onClick={() => { setState({ status: 'loading' }); setAttempt(attempt + 1) }}>Try again</button>
      </div>}
  </main>
}

