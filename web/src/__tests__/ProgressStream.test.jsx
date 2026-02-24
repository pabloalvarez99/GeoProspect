import { render, screen } from '@testing-library/react'
import { describe, test, expect } from 'vitest'
import ProgressStream from '../components/ProgressStream'

// Mock EventSource globally — ProgressStream creates one on mount
global.EventSource = class {
  constructor() { this.close = () => {} }
}

// Mock getToken so ProgressStream can build the EventSource URL
vi.mock('../api/client', () => ({
  getToken: () => 'test-token',
}))

describe('ProgressStream', () => {
  test('renders pipeline stage labels', () => {
    render(<ProgressStream jobId="test-job" />)
    expect(screen.getByText('downloading')).toBeInTheDocument()
    expect(screen.getByText('spectral')).toBeInTheDocument()
    expect(screen.getByText('prospectivity')).toBeInTheDocument()
  })
})
