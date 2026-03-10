import { useEffect } from 'react'
import { Capacitor } from '@capacitor/core'
import { useNavigate, useLocation } from 'react-router-dom'

/**
 * Handles Android hardware back button.
 * - On /dashboard or /login: minimize app instead of exiting
 * - On all other pages: navigate back in React Router history
 */
export function useAndroidBack() {
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) return

    let App = null
    let listener = null

    const setup = async () => {
      try {
        const mod = await import('@capacitor/app')
        App = mod.App
        listener = await App.addListener('backButton', () => {
          const isRoot = location.pathname === '/dashboard' || location.pathname === '/login'
          if (isRoot) {
            App.minimizeApp()
          } else {
            navigate(-1)
          }
        })
      } catch (e) {
        // Plugin not available — skip silently
      }
    }

    setup()

    return () => {
      listener?.remove()
    }
  }, [navigate, location.pathname])
}
