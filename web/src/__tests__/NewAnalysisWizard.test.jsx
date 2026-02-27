import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, test, expect, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import NewAnalysisWizard from '../components/NewAnalysisWizard'

vi.mock('../api/jobs', () => ({ createJob: vi.fn() }))
vi.mock('../api/client', () => ({ fetchConfig: vi.fn().mockResolvedValue(null) }))

// maplibre-gl requires WebGL which is unavailable in jsdom — stub it out
vi.mock('maplibre-gl', () => {
  class MockMap {
    constructor() {
      this.on = (event, cb) => { if (event === 'load') cb() }
      this.once = (event, cb) => { if (event === 'load') cb() }
      this.addSource = () => {}
      this.addLayer = () => {}
      this.getSource = () => ({ setData: () => {} })
      this.fitBounds = () => {}
      this.loaded = () => true
      this.remove = () => {}
    }
  }
  return { default: { Map: MockMap } }
})

const renderWizard = (props = {}) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <NewAnalysisWizard onClose={vi.fn()} onCreated={vi.fn()} {...props} />
    </QueryClientProvider>
  )
}

describe('NewAnalysisWizard', () => {
  test('renders step 1 header in Spanish', () => {
    renderWizard()
    expect(screen.getByText(/Nuevo Análisis/i)).toBeInTheDocument()
    expect(screen.getByText(/Nombre del proyecto/i)).toBeInTheDocument()
  })

  test('Next button disabled when project name is empty', () => {
    renderWizard()
    const next = screen.getByRole('button', { name: /Siguiente/i })
    expect(next).toBeDisabled()
  })

  test('Next button enabled after entering project name', async () => {
    renderWizard()
    const nameInput = document.querySelectorAll('input')[0]
    await userEvent.type(nameInput, 'Mi Proyecto')
    const next = screen.getByRole('button', { name: /Siguiente/i })
    expect(next).not.toBeDisabled()
  })

  test('Cancel button calls onClose', async () => {
    const onClose = vi.fn()
    renderWizard({ onClose })
    await userEvent.click(screen.getByRole('button', { name: /Cancelar/i }))
    expect(onClose).toHaveBeenCalledOnce()
  })

  test('mineral preset dropdown is present on weights step', async () => {
    renderWizard()
    // Type a name so Next is enabled, then advance to step 2, 3
    const nameInput = document.querySelectorAll('input')[0]
    await userEvent.type(nameInput, 'Test')
    await userEvent.click(screen.getByRole('button', { name: /Siguiente/i }))
    await userEvent.click(screen.getByRole('button', { name: /Siguiente/i }))
    // Now on Parámetros step
    expect(screen.getByText(/Mineral objetivo/i)).toBeInTheDocument()
    expect(screen.getByText(/Cobre porfídico/i)).toBeInTheDocument()
  })
})
