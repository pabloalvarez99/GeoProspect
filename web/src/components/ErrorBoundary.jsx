import { Component } from 'react'

export default class ErrorBoundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  render() {
    if (this.state.error) {
      return (
        <div className="flex items-center justify-center h-screen">
          <div className="bg-gray-800 rounded-xl p-8 max-w-md text-center">
            <p className="text-red-400 font-semibold mb-2">Something went wrong</p>
            <p className="text-gray-400 text-sm">{this.state.error.message}</p>
            <button
              className="mt-4 px-4 py-2 bg-emerald-600 rounded text-sm"
              onClick={() => this.setState({ error: null })}
            >
              Try again
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
