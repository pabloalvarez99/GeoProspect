import { render, screen } from '@testing-library/react'
import { describe, test, expect } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import JobCard from '../components/JobCard'

const baseJob = {
  id: 'abc123',
  name: 'Test Job',
  status: 'complete',
  created_at: new Date().toISOString(),
}

// JobCard uses useNavigate, which requires a Router context
const renderWithRouter = (ui) => render(<MemoryRouter>{ui}</MemoryRouter>)

describe('JobCard', () => {
  test('renders job name', () => {
    renderWithRouter(<JobCard job={baseJob} />)
    expect(screen.getByText('Test Job')).toBeInTheDocument()
  })

  test('shows status badge', () => {
    renderWithRouter(<JobCard job={baseJob} />)
    expect(screen.getByText('complete')).toBeInTheDocument()
  })

  test('failed status badge present', () => {
    renderWithRouter(<JobCard job={{ ...baseJob, status: 'failed' }} />)
    expect(screen.getByText('failed')).toBeInTheDocument()
  })
})
