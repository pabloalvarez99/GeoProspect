import { useEffect } from 'react'
import { Capacitor } from '@capacitor/core'
import { useNavigate } from 'react-router-dom'

/**
 * Handles Android hardware back button.
 * - On pages other than /dashboard: navigate back
 * - On /dashboard: minimize app (App.minimizeApp()) instead of exiting
 */
export function useAndroidBack() {
  const navigate = useNavigate()

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) return

    let App = null
    let listener = null

    const setup = async () => {
      try {
        const mod = await import('@capacitor/app')
        App = mod.App
        listener = await App.addListener('backButton', ({ canGoBack }) => {
          if (canGoBack) {
            navigate(-1)
          } else {
            App.minimizeApp()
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
  }, [navigate])
}
