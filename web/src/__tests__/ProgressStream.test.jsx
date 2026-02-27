import { render, screen } from '@testing-library/react'
import { describe, test, expect } from 'vitest'
import ProgressStream from '../components/ProgressStream'

// Mock EventSource globally — ProgressStream creates one on mount
global.EventSource = class {
  constructor() { this.close = () => {} }
}

// Mock getToken + API_BASE so ProgressStream can build the EventSource URL
vi.mock('../api/client', () => ({
  getToken: () => 'test-token',
  API_BASE: '',
}))

describe('ProgressStream', () => {
  test('renders pipeline stage labels in Spanish', () => {
    render(<ProgressStream jobId="test-job" />)
    expect(screen.getByText('Descargando')).toBeInTheDocument()
    expect(screen.getByText('Índices espectrales')).toBeInTheDocument()
    expect(screen.getByText('Prospectividad')).toBeInTheDocument()
  })
})
