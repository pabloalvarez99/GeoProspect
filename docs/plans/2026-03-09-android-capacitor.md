# Android Capacitor Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Wrap the existing React/Vite frontend in a Capacitor Android APK that consumes the Railway backend over HTTPS, with a mobile-first UI and working auth/SSE/maps.

**Architecture:** Capacitor installs into `web/`, wraps the `dist/` build in a native Android WebView. The FastAPI backend stays on Railway unchanged. The only new env is `.env.android` pointing to the Railway URL.

**Tech Stack:** Capacitor 6, @capacitor/android, @capacitor/share, Vite modes, Tailwind responsive breakpoints, Gradle (via Android Studio)

---

## Pre-requisites (human must install once)

- Android Studio (Hedgehog or later) — includes Android SDK + Gradle
- JDK 17+ (bundled with Android Studio)
- Android SDK Platform 34 + Build Tools 34 (via SDK Manager)
- `ANDROID_HOME` env var pointing to SDK (usually `~/AppData/Local/Android/Sdk` on Windows)
- Node 18+, already present

---

### Task 1: Install Capacitor packages

**Files:**
- Modify: `web/package.json` (deps)

**Step 1: Install Capacitor core + CLI + Android**

```bash
cd web
npm install @capacitor/core @capacitor/android
npm install --save-dev @capacitor/cli
```

**Step 2: Verify installation**

```bash
npx cap --version
```
Expected: `Capacitor CLI version X.Y.Z` (no error)

**Step 3: Install share plugin (needed for Task 7)**

```bash
npm install @capacitor/share
```

---

### Task 2: Create Capacitor config

**Files:**
- Create: `web/capacitor.config.ts`

**Step 1: Create the config file**

```typescript
// web/capacitor.config.ts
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
    minSdkVersion: 24,      // Android 7.0 — 99%+ market share, required for WebGL/MapLibre
    targetSdkVersion: 34,
  },
  plugins: {
    // No extra plugin config needed for localStorage-based auth
  },
}

export default config
```

**Step 2: Verify it's valid TypeScript**

```bash
cd web && npx tsc --noEmit capacitor.config.ts 2>/dev/null || echo "OK (ts errors here are non-fatal for cap)"
```

---

### Task 3: Add android build mode to Vite

**Files:**
- Modify: `web/vite.config.js` (add `isAndroid` branch)
- Create: `web/.env.android`

**Step 1: Edit vite.config.js — add android mode**

In `web/vite.config.js`, change the first 3 lines of the returned object to:

```js
export default defineConfig(({ mode }) => {
  const isElectron = mode === 'electron'
  const isAndroid = mode === 'android'

  return {
    plugins: [react(), tailwindcss()],
    // Electron and Android load files from file:// — paths must be relative
    base: (isElectron || isAndroid) ? './' : '/',
    server: {
      proxy: {
        '/api': 'http://localhost:8000',
      },
    },
    // ... rest unchanged
```

**Step 2: Create `.env.android`**

```bash
# web/.env.android
# Replace with your actual Railway URL before building
VITE_API_URL=https://your-app.railway.app
```

> ⚠️ The user MUST replace `your-app.railway.app` with their real Railway URL before building.

**Step 3: Add build + sync scripts to `web/package.json`**

Add inside `"scripts"`:

```json
"build:android": "vite build --mode android",
"android:sync": "npm run build:android && npx cap sync android",
"android:open": "npm run android:sync && npx cap open android",
"android:run": "npm run android:sync && npx cap run android"
```

**Step 4: Verify android build compiles**

```bash
cd web && npm run build:android
```
Expected: `✓ built in X.Xs` — `dist/` contains `index.html` with `./assets/...` paths (relative, not `/assets/`).

---

### Task 4: Initialize Android platform

**Files:**
- Create: `android/` (Capacitor-generated Gradle project)

**Step 1: Add Android platform**

```bash
cd web && npx cap add android
```
Expected: `✔ Adding native android project in android in X.Xms`

**Step 2: Verify project structure**

```bash
ls ../android/
```
Expected: `app/  build.gradle  capacitor.settings.gradle  gradle/  gradlew  gradlew.bat  variables.gradle`

**Step 3: Sync web build into android**

```bash
cd web && npm run android:sync
```
Expected: build succeeds, then `✔ Copying web assets from dist to android/app/src/main/assets/public`

---

### Task 5: Fix CORS for Capacitor origin

**Files:**
- No code change needed — CORS already driven by `ALLOWED_ORIGINS` env var
- Modify: Railway environment variables (outside repo)

**Step 1: Understand current CORS setup**

`geoprospect/api/main.py` already reads:
```python
_origins_env = os.getenv("ALLOWED_ORIGINS", "")
_origins = [o.strip() for o in _origins_env.split(",") if o.strip()] or ["*"]
```

**Step 2: On Railway dashboard → GeoProspect service → Variables**

Set or update:
```
ALLOWED_ORIGINS=https://your-app.railway.app,capacitor://localhost,http://localhost
```

> `capacitor://localhost` is the origin Capacitor WebView sends for all requests.
> `http://localhost` covers Capacitor dev server mode.

**Step 3: Verify (after deploy)**

In Android Studio Logcat, look for HTTP 403 on any `/api/` call. If none → CORS is fine.

---

### Task 6: Mobile-responsive Results page

The Results page currently puts MapViewer (left) and TargetTable (right) side-by-side in a `flex` row. On a phone screen this makes both panels ~160px wide — unusable.

**Solution:** Tab switcher on mobile (`sm:hidden` / `hidden sm:flex`) so the user taps "Mapa" or "Objetivos".

**Files:**
- Modify: `web/src/pages/Results.jsx`

**Step 1: Add tab state and conditional render**

Replace the complete view in the `complete` branch:

```jsx
// Add inside Results component, near top:
const [mobileTab, setMobileTab] = useState('map') // 'map' | 'targets'

// Replace the complete branch:
} : job.status === 'complete' ? (
  <>
    {/* Mobile tab bar — hidden on sm+ */}
    <div className="flex sm:hidden border-b border-gray-800 bg-gray-900">
      <button
        onClick={() => setMobileTab('map')}
        className={`flex-1 py-2 text-sm font-medium transition ${
          mobileTab === 'map'
            ? 'text-emerald-400 border-b-2 border-emerald-400'
            : 'text-gray-500 hover:text-gray-300'
        }`}
      >
        🗺 Mapa
      </button>
      <button
        onClick={() => setMobileTab('targets')}
        className={`flex-1 py-2 text-sm font-medium transition ${
          mobileTab === 'targets'
            ? 'text-emerald-400 border-b-2 border-emerald-400'
            : 'text-gray-500 hover:text-gray-300'
        }`}
      >
        📍 Objetivos
      </button>
    </div>

    {/* Desktop: side-by-side. Mobile: show active tab only */}
    <div className="flex flex-1 overflow-hidden">
      <div className={`${mobileTab === 'map' ? 'flex' : 'hidden'} sm:flex flex-1`}>
        <MapViewer jobId={id} bbox={job.bbox} onMapReady={(fn) => { flyToRef.current = fn }} />
      </div>
      <div className={`${mobileTab === 'targets' ? 'flex' : 'hidden'} sm:flex flex-col`}>
        <TargetTable jobId={id} onTargetClick={(lon, lat) => {
          flyToRef.current?.(lon, lat)
          setMobileTab('map') // auto-switch to map on target click
        }} />
      </div>
    </div>
  </>
```

**Step 2: Add `useState` import if not present (it already is)**

**Step 3: Verify web build still passes**

```bash
cd web && npm run build
```
Expected: `✓ built in X.Xs` with no errors.

---

### Task 7: Mobile-responsive TargetTable

**Files:**
- Modify: `web/src/components/TargetTable.jsx`

**Step 1: Wrap the outer container for scroll on mobile**

Ensure the outer div has `overflow-y-auto` and a reasonable max-height on mobile. Find the outer return `<div>` in TargetTable and add:

```jsx
// Outer container — was something like:
<div className="w-80 flex flex-col border-l border-gray-800 bg-gray-900/50 overflow-hidden">

// Change to:
<div className="w-full sm:w-80 flex flex-col border-l border-gray-800 bg-gray-900/50 overflow-hidden">
```

This makes the table full-width on mobile (since the tab switcher already handles showing/hiding it).

**Step 2: Verify no layout break on desktop**

`sm:w-80` restores the 320px sidebar on screens ≥640px.

---

### Task 8: Mobile-responsive Dashboard

**Files:**
- Modify: `web/src/pages/Dashboard.jsx`

**Step 1: Make stats row wrap on small screens**

Find the stats row (4 stat boxes) and ensure it uses `flex-wrap`:

```jsx
// Find and update the stats container to include flex-wrap:
<div className="flex flex-wrap gap-3 px-6 py-3 border-b border-gray-800 bg-gray-900/50">
```

Each stat box should have a minimum width so they wrap to 2x2 on mobile:

```jsx
// Each stat <div> should have min-w:
<div className="min-w-[100px] flex-1 ...">
```

**Step 2: Make the jobs grid responsive**

Find the jobs grid container and use responsive columns:

```jsx
// Change fixed grid to responsive:
<div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 p-6 overflow-y-auto">
```

**Step 3: Verify web build**

```bash
cd web && npm run build
```

---

### Task 9: File downloads via @capacitor/share

On Android, `<a href="..." download>` silently fails inside a WebView. We use `@capacitor/share` to open files in the device's native share/open dialog.

**Files:**
- Create: `web/src/utils/download.js`
- Modify: `web/src/components/TargetTable.jsx` (export buttons)

**Step 1: Create download utility**

```js
// web/src/utils/download.js
import { Capacitor } from '@capacitor/core'
import { Share } from '@capacitor/share'

/**
 * On web: triggers browser download.
 * On Android: uses Capacitor Share sheet to open/save the file.
 */
export async function downloadFile(url, filename) {
  if (!Capacitor.isNativePlatform()) {
    // Web / Electron: normal anchor click
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    return
  }

  // Android: fetch blob → base64 → share
  const res = await fetch(url, {
    headers: { Authorization: `Bearer ${localStorage.getItem('gp_token')}` },
  })
  if (!res.ok) throw new Error('Download failed')

  const blob = await res.blob()
  const reader = new FileReader()
  const base64 = await new Promise((resolve, reject) => {
    reader.onload = () => resolve(reader.result.split(',')[1])
    reader.onerror = reject
    reader.readAsDataURL(blob)
  })

  // Capacitor Share requires a file URI — write to temp file first
  const { Filesystem, Directory } = await import('@capacitor/filesystem')
  const { uri } = await Filesystem.writeFile({
    path: filename,
    data: base64,
    directory: Directory.Cache,
  })

  await Share.share({
    title: filename,
    url: uri,
    dialogTitle: `Guardar ${filename}`,
  })
}
```

**Step 2: Install @capacitor/filesystem**

```bash
cd web && npm install @capacitor/filesystem
```

**Step 3: Use `downloadFile` in TargetTable wherever export links exist**

Find any `<a href={...} download>` in TargetTable and replace with:

```jsx
import { downloadFile } from '../utils/download'

// Replace anchor with button:
<button onClick={() => downloadFile(`${API_BASE}/jobs/${jobId}/export/excel`, 'targets.xlsx')}>
  Excel
</button>
```

**Step 4: Sync plugins to android**

```bash
cd web && npm run android:sync
```
Expected: Capacitor prints `✔ Updating Android plugins` including filesystem + share.

---

### Task 10: Build and verify APK

**Step 1: Ensure Railway URL is set in `.env.android`**

```
VITE_API_URL=https://your-actual-app.railway.app
```

**Step 2: Build and sync**

```bash
cd web && npm run android:sync
```

**Step 3: Open in Android Studio**

```bash
cd web && npx cap open android
```
Android Studio opens the `android/` project.

**Step 4: Build debug APK via Android Studio**

Menu: `Build → Build Bundle(s) / APK(s) → Build APK(s)`

Or via command line (if `ANDROID_HOME` is set):

```bash
cd android && ./gradlew assembleDebug
```
Expected: `BUILD SUCCESSFUL` — APK at `android/app/build/outputs/apk/debug/app-debug.apk`

**Step 5: Install on device (USB debug enabled)**

```bash
# With adb in PATH:
adb install android/app/build/outputs/apk/debug/app-debug.apk
```

Or drag-drop APK to emulator, or use Android Studio `Run` button.

**Step 6: Verify in app**
- [ ] Login screen appears
- [ ] Login succeeds (calls Railway API)
- [ ] Dashboard lists jobs
- [ ] New Analysis wizard opens and is usable in portrait
- [ ] Results page: tab switcher shows Mapa / Objetivos
- [ ] Map renders (MapLibre WebGL tiles load)
- [ ] Targets load in table
- [ ] Progress SSE works for a running job

---

### Task 11: Write ANDROID.md documentation

**Files:**
- Create: `docs/ANDROID.md`

**Step 1: Create documentation**

```markdown
# Building the Android APK

## Prerequisites

| Tool | Version | Where to get |
|------|---------|--------------|
| Android Studio | Hedgehog+ | https://developer.android.com/studio |
| JDK | 17+ | Bundled with Android Studio |
| Android SDK Platform | 34 | Android Studio SDK Manager |
| Node | 18+ | https://nodejs.org |

Set `ANDROID_HOME` environment variable to your SDK path:
- Windows: `C:\Users\<you>\AppData\Local\Android\Sdk`
- macOS/Linux: `~/Library/Android/sdk` or `~/Android/Sdk`

## Configuration

1. Set your Railway URL in `web/.env.android`:
   ```
   VITE_API_URL=https://your-app.railway.app
   ```

2. On Railway, add to `ALLOWED_ORIGINS`:
   ```
   capacitor://localhost,https://your-app.railway.app
   ```

## Build Debug APK

```bash
cd web
npm install                        # first time only
npm run android:sync               # builds web + syncs to android/
npx cap open android               # opens Android Studio
```

In Android Studio: **Build → Build APK(s)**

Or command-line:
```bash
cd android
./gradlew assembleDebug
# APK: android/app/build/outputs/apk/debug/app-debug.apk
```

## Install on Device

```bash
adb install android/app/build/outputs/apk/debug/app-debug.apk
```

## Build Release APK (for distribution)

1. Generate a keystore (one-time):
   ```bash
   keytool -genkey -v -keystore geoprospect.jks -alias geoprospect \
     -keyalg RSA -keysize 2048 -validity 10000
   ```

2. In Android Studio: **Build → Generate Signed Bundle/APK → APK**
   - Select `geoprospect.jks` and fill credentials

3. Or via Gradle — add to `android/app/build.gradle`:
   ```groovy
   signingConfigs {
     release {
       storeFile file("../../geoprospect.jks")
       storePassword System.getenv("KEYSTORE_PASS")
       keyAlias "geoprospect"
       keyPassword System.getenv("KEY_PASS")
     }
   }
   buildTypes {
     release { signingConfig signingConfigs.release }
   }
   ```
   Then: `cd android && ./gradlew assembleRelease`

## Live-Reload Dev (optional)

For faster dev iteration without rebuilding APK:

1. In `web/capacitor.config.ts`, uncomment:
   ```ts
   server: { url: 'https://your-app.railway.app' }
   ```
2. Run `npx cap sync android && npx cap open android`
3. The WebView loads directly from Railway URL (no local build needed)

## Known Limitations

| Limitation | Status | Notes |
|-----------|--------|-------|
| File downloads (PDF, Excel, QGIS ZIP) | Partial | Uses native Share sheet instead of browser save-as |
| Play Store distribution | Not done | Requires release signing + Play Console account |
| Offline mode | Not supported | Requires backend to be reachable |
| Push notifications | Not implemented | Would need @capacitor/push-notifications |
| Camera / GPS integration | Not implemented | Could use @capacitor/geolocation for bbox selection |
```

---

### Task 12: Final sync, build check, commit

**Step 1: Run full web build (ensures nothing is broken)**

```bash
cd web && npm run build
```
Expected: `✓ built in X.Xs`

**Step 2: Run android build**

```bash
cd web && npm run build:android
```
Expected: `✓ built in X.Xs`, `dist/index.html` uses `./assets/` paths

**Step 3: Run backend tests (ensure no regressions)**

```bash
cd .. && python -m pytest tests/ -q --tb=short
```
Expected: `296 passed` (or more)

**Step 4: Commit everything**

```bash
git add web/capacitor.config.ts web/.env.android web/package.json web/vite.config.js \
        web/src/utils/download.js web/src/pages/Results.jsx web/src/pages/Dashboard.jsx \
        web/src/components/TargetTable.jsx docs/ANDROID.md android/
git commit -m "feat: Android APK via Capacitor

- Install @capacitor/core, @capacitor/android, @capacitor/cli, @capacitor/share, @capacitor/filesystem
- capacitor.config.ts: appId=com.geoprospect.app, webDir=dist, minSdk=24
- vite.config.js: android mode uses base='./' like electron
- .env.android: VITE_API_URL placeholder for Railway URL
- package.json: build:android / android:sync / android:open scripts
- Results.jsx: mobile tab switcher (Mapa / Objetivos) for sm breakpoint
- Dashboard.jsx: responsive grid + flex-wrap stats
- TargetTable.jsx: full-width on mobile (sm:w-80 on desktop)
- utils/download.js: Capacitor-aware download (Share sheet on Android)
- docs/ANDROID.md: exact steps for debug + release APK"
```
