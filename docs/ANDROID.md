# GeoProspect — Android APK (Uso Personal / Sideload)

> **Nota:** Esta app es para uso personal por sideload directo — no requiere Play Store ni firma de release.
> El APK debug funciona en cualquier Android con "Fuentes desconocidas" habilitado.

## Prerequisites

| Tool | Version | Link |
|------|---------|------|
| Android Studio | Hedgehog+ | https://developer.android.com/studio |
| JDK | 17+ | Bundled with Android Studio |
| Android SDK Platform | 34 | Android Studio → SDK Manager |
| Node.js | 18+ | https://nodejs.org |

Set `ANDROID_HOME` to your SDK path before building:
- **Windows:** `C:\Users\<you>\AppData\Local\Android\Sdk`
- **macOS/Linux:** `~/Library/Android/sdk` or `~/Android/Sdk`

---

## 1. Configure Railway URL

Edit `web/.env.android` and set your Railway backend URL:

```env
VITE_API_URL=https://your-actual-app.railway.app
```

Also update the `ALLOWED_ORIGINS` environment variable on Railway to include:
```
capacitor://localhost,https://your-actual-app.railway.app
```

---

## 2. Install dependencies (first time only)

```bash
cd web
npm install
```

---

## 3. Build Debug APK

**Option A — Android Studio (recommended):**

```bash
cd web
npm run android:sync        # builds web + syncs to web/android/
npx cap open android        # opens Android Studio
```

In Android Studio: **Build → Build Bundle(s) / APK(s) → Build APK(s)**

APK output: `web/android/app/build/outputs/apk/debug/app-debug.apk`

**Option B — Command line (requires ANDROID_HOME set):**

```bash
cd web
npm run android:sync
cd android
./gradlew assembleDebug
```

---

## 4. Instalar en el Dispositivo (Sideload)

### Opción A — USB (más rápido)

1. Habilita **Depuración USB** en el teléfono: Ajustes → Opciones de desarrollador
2. Conecta por USB
3. ```bash
   adb install web/android/app/build/outputs/apk/debug/app-debug.apk
   ```

### Opción B — Compartir APK por WhatsApp/Drive/etc.

1. Copia `web/android/app/build/outputs/apk/debug/app-debug.apk` al teléfono
2. En el teléfono: habilita **"Instalar de fuentes desconocidas"** para el gestor de archivos
   (Ajustes → Seguridad → Fuentes desconocidas, o por app en Android 8+)
3. Abre el APK desde el gestor de archivos e instala

> El APK debug funciona igual que el release para uso personal. No necesita firma adicional.

---

## 5. Build Release APK

**Step 1 — Generate signing keystore (one-time):**

```bash
keytool -genkey -v -keystore geoprospect.jks -alias geoprospect \
  -keyalg RSA -keysize 2048 -validity 10000
```

**Step 2 — Sign via Android Studio:**

Build → Generate Signed Bundle/APK → APK → select `geoprospect.jks`

**Step 3 — Or via Gradle, add to `web/android/app/build.gradle`:**

```groovy
signingConfigs {
  release {
    storeFile file("../../../geoprospect.jks")
    storePassword System.getenv("KEYSTORE_PASS")
    keyAlias "geoprospect"
    keyPassword System.getenv("KEY_PASS")
  }
}
buildTypes {
  release { signingConfig signingConfigs.release }
}
```

Then:
```bash
cd web/android && ./gradlew assembleRelease
```

---

## 6. Live-Reload Dev (optional)

For faster iteration without rebuilding the APK each time:

1. In `web/capacitor.config.ts`, uncomment:
   ```ts
   server: { url: 'https://your-actual-app.railway.app' }
   ```
2. Run:
   ```bash
   cd web && npm run android:sync && npx cap open android
   ```
3. The WebView loads directly from Railway — no local rebuild needed.

---

## Workflow Summary

```bash
# Develop
cd web && npm run android:sync && npx cap open android

# Iterate (after code changes)
cd web && npm run android:sync   # re-build + re-sync

# Quick sync without full rebuild (Capacitor plugin changes only)
cd web && npx cap sync android
```

---

## Known Limitations

| Limitation | Notes |
|-----------|-------|
| File downloads (PDF, Excel, QGIS ZIP) | Uses native Share sheet instead of browser Save As |
| Offline mode | Not supported — backend must be reachable via HTTPS |
| Play Store distribution | Requires release signing + Google Play Console account |
| Push notifications | Not implemented (would need `@capacitor/push-notifications`) |
| GPS-based bbox selection | Not implemented (could use `@capacitor/geolocation`) |

---

## Troubleshooting

**Map (MapLibre) blank on device:** Ensure minSdkVersion ≥ 24 in `web/capacitor.config.ts`.

**API calls fail (CORS error):** Add `capacitor://localhost` to `ALLOWED_ORIGINS` on Railway.

**"net::ERR_CLEARTEXT_NOT_PERMITTED":** Your Railway URL must be HTTPS (not HTTP). `androidScheme: 'https'` in `capacitor.config.ts` enforces this.

**Gradle build fails (SDK not found):** Verify `ANDROID_HOME` is set and SDK Platform 34 is installed via SDK Manager.
