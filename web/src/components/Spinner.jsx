export default function Spinner({ size = 'md' }) {
  const cls = size === 'sm' ? 'h-4 w-4' : size === 'lg' ? 'h-12 w-12' : 'h-8 w-8'
  return (
    <div className={`animate-spin rounded-full border-2 border-gray-600 border-t-emerald-500 ${cls}`} />
  )
}
