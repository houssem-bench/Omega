import React from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/plus-jakarta-sans'
import './styles.css'
import App from './App'

/** Last safety net: a message and a Reload button, never a blank page. */
class Guard extends React.Component<{ children: React.ReactNode }, { msg: string }> {
  state = { msg: '' }
  static getDerivedStateFromError(e: Error) { return { msg: e.message || 'Unknown problem' } }
  render() {
    if (!this.state.msg) return this.props.children
    return (
      <div className="fatal">
        <h2>Something went wrong on this page</h2>
        <p>{this.state.msg}</p>
        <button className="primary" onClick={() => location.reload()}>Reload</button>
      </div>
    )
  }
}

createRoot(document.getElementById('root')!).render(<Guard><App /></Guard>)
