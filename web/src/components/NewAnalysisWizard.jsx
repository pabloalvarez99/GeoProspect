export default function NewAnalysisWizard({ onClose }) {
  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50">
      <div className="bg-gray-900 rounded-xl p-8 w-full max-w-lg">
        <p className="text-gray-400">Wizard coming in Task 12</p>
        <button onClick={onClose} className="mt-4 text-sm text-gray-500">Close</button>
      </div>
    </div>
  )
}
