import { render, screen } from '@testing-library/react'
import { describe, test, expect } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import JobCard from '../components/JobCard'

const baseJob = {
  id: 'abc123',
  name: 'Test Job',
  status: 'complete',
  created_at: new Date().toISOString(),
}

// JobCard uses useNavigate + useQueryClient — needs both providers
const renderWithProviders = (ui) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  )
}

describe('JobCard', () => {
  test('renders job name', () => {
    renderWithProviders(<JobCard job={baseJob} />)
    expect(screen.getByText('Test Job')).toBeInTheDocument()
  })

  test('shows status badge', () => {
    renderWithProviders(<JobCard job={baseJob} />)
    expect(screen.getByText('Completo')).toBeInTheDocument()
  })

  test('failed status badge present', () => {
    renderWithProviders(<JobCard job={{ ...baseJob, status: 'failed' }} />)
    expect(screen.getByText('Fallido')).toBeInTheDocument()
  })
})
