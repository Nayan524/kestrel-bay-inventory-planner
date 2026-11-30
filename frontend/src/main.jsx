import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import SessionGate from './SessionGate.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <SessionGate />
  </StrictMode>,
)

