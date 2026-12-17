import type { ComponentType } from 'react'
import Documents from './pages/Documents'
import type { Person } from './types'

export type PageProps = { person: Person; onChanged: () => void }

/** One line per section, keyed by its menu label. A label listed here becomes clickable. */
export const SECTIONS: Record<string, ComponentType<PageProps>> = {
  Documents,
}
