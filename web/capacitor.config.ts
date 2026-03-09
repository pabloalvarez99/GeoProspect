import type { CapacitorConfig } from '@capacitor/cli'

const config: CapacitorConfig = {
  appId: 'com.geoprospect.app',
  appName: 'GeoProspect',
  webDir: 'dist',
  server: {
    androidScheme: 'https',
    // Uncomment for live-reload dev against Railway:
    // url: 'https://<your-railway-url>',
    // cleartext: false,
  },
  android: {
    minSdkVersion: 24,
    targetSdkVersion: 34,
    backgroundColor: '#030712',  // dark background prevents white flash on startup
  },
}

export default config
