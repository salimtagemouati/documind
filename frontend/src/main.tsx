import React from 'react'
import ReactDOM from 'react-dom/client'
import '@fontsource-variable/schibsted-grotesk/wght.css'
import '@fontsource-variable/source-serif-4/opsz.css'
import App from './App'
import './index.css'

// Another tab changed accounts. Discard the old workspace and its in-memory cache.
window.addEventListener('storage', event => {
  if (event.key === 'login_id' || event.key === null) window.location.reload()
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
