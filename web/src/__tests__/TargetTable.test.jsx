import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, test, expect, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

// Mock the jobs API so TargetTable can render without a real backend
vi.mock('../api/jobs', () => ({
  fetchTargets: vi.fn().mockResolvedValue({
    type: 'FeatureCollection',
    features: [
      {
        properties: {
          rank: 1, score_mean: 0.82, area_ha: 14.5,
          lat: -29.87, lon: -71.05,
          iron_oxide: 0.75, clay_mineral: 0.40, ndvi: 0.10, structural_density: 0.60,
        },
        geometry: { type: 'Point', coordinates: [-71.05, -29.87] },
      },
      {
        properties: {
          rank: 2, score_mean: 0.71, area_ha: 8.2,
          lat: -30.10, lon: -70.90,
          iron_oxide: 0.55, clay_mineral: 0.65, ndvi: 0.08, structural_density: 0.45,
        },
        geometry: { type: 'Point', coordinates: [-70.90, -30.10] },
      },
    ],
  }),
}))

vi.mock('../api/client', () => ({
  API_BASE: '',
  authHeaders: () => ({}),
}))

const renderTable = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <TargetTable jobId="test-job" />
    </QueryClientProvider>
  )
}

// Dynamic import after mocks are set up
let TargetTable
beforeAll(async () => {
  const mod = await import('../components/TargetTable')
  TargetTable = mod.default
})

describe('TargetTable', () => {
  test('shows target count header', async () => {
    renderTable()
    expect(await screen.findByText(/zonas identificadas/i)).toBeInTheDocument()
  })

  test('shows target ranks', async () => {
    renderTable()
    expect(await screen.findByText('Objetivo #1')).toBeInTheDocument()
    expect(await screen.findByText('Objetivo #2')).toBeInTheDocument()
  })

  test('shows sort dropdown with Prospectividad option', async () => {
    renderTable()
    const select = await screen.findByRole('combobox')
    expect(select).toBeInTheDocument()
    expect(screen.getByText('Prospectividad')).toBeInTheDocument()
    expect(screen.getByText('Óxido de Hierro')).toBeInTheDocument()
  })

  test('dominant index badge shown for target with index data', async () => {
    renderTable()
    // Target #1 has iron_oxide=0.75 as highest index → badge "Fe"
    expect(await screen.findAllByText('Fe')).toBeTruthy()
  })
})
