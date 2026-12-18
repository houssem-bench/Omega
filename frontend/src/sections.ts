import type { ComponentType } from 'react'
import Dashboard from './pages/Dashboard'
import Documents from './pages/Documents'
import Knowledge from './pages/Knowledge'
import Treatments from './pages/Treatments'
import type { Person } from './types'

export type PageProps = { person: Person; onChanged: () => void }

/** One line per section, keyed by its menu label. A label listed here becomes clickable. */
export const SECTIONS: Record<string, ComponentType<PageProps>> = {
  Dashboard,
  Documents,
  Knowledge,
  Treatments,
}
