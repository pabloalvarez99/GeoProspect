# GeoProspect — Roadmap de mejoras

> Estado actual: MVP funcional en Railway + Vercel. Pipeline completo, tiles con colormaps, UI española completa, presets minerales, scores por índice, persistencia Railway Volume.
>
> ✅ = implementado | 🔲 = pendiente

---

## 🔴 CRÍTICO — Bloqueantes para uso real

### ✅ 1. Persistencia de datos (Railway Volume o S3)
**Problema:** Railway es ephemeral — cada deploy borra todos los jobs y resultados.
**Solución:** Montar un Railway Volume (`/data`) o mover outputs a S3/R2.
**Archivos:** `geoprospect/api/config.py`, `worker.py`, `Dockerfile.backend`
**Impacto:** Sin esto, el producto no es usable en producción.

### ✅ 2. Export Excel/QGIS realmente funciona
**Problema:** El botón "Download Excel" existe en el frontend pero los exporters nunca se llaman — el directorio `export/` no se crea.
**Solución:** Invocar `ExcelExporter`, `QGISExporter`, `DatamineExporter` al final del pipeline en `worker.py`.
**Archivos:** `geoprospect/api/worker.py`, `geoprospect/export/`
**Impacto:** Feature prometida que no funciona.

### ✅ 3. CRS dinámico (no hardcodeado a EPSG:32719)
**Problema:** `EPSG:32719` (UTM Zona 19S) está hardcodeado en 4 lugares — la app solo funciona para el norte de Chile.
**Solución:** Detectar automáticamente la zona UTM del bbox del job: `zone = math.floor((lon_center + 180) / 6) + 1`.
**Archivos:** `geoprospect/api/routes/jobs.py`, `geoprospect/config/schema.py`
**Impacto:** Necesario para cualquier otro país o región.

---

## 🟠 ALTO IMPACTO — Mejoras clave

### ✅ 4. Separación de jobs por usuario
**Problema:** Todos los usuarios autenticados ven todos los jobs.
**Solución:** Agregar `owner_id` FK en `Job` → `User`. Filtrar `GET /api/jobs` por `current_user.id`.
**Archivos:** `geoprospect/api/models.py`, `routes/jobs.py`

### ✅ 5. Cola de trabajos real
**Problema:** `BackgroundTasks` de FastAPI no es una queue — si llegan 2 jobs, el segundo espera indefinidamente sin feedback.
**Solución A (simple):** Limitar a 1 job simultáneo con un `threading.Semaphore`, mostrar posición en cola.
**Solución B (robusta):** Migrar worker a proceso separado con `multiprocessing.Queue` o ARQ (Redis-backed).
**Archivos:** `worker.py`, `tasks.py`, `routes/jobs.py`

### ✅ 6. PDF Report funcional
**Problema:** `reporting/pdf_report.py` existe con reportlab pero nunca se invoca.
**Solución:** Llamar `PdfReporter` post-ranking, guardar en `outputs/report.pdf`, agregar endpoint de descarga.
**Archivos:** `worker.py`, `reporting/pdf_report.py`, `routes/layers.py`

### ✅ 7. Cancelación de jobs
**Problema:** Un job iniciado no se puede detener — bloquea el worker indefinidamente.
**Solución:** `DELETE /api/jobs/{id}` (ya existe) debería también matar el hilo/proceso del pipeline.
**Archivos:** `worker.py`, `tasks.py`, `routes/jobs.py`

---

## 🟡 VISUALIZACIÓN — UI/UX profesional

### ✅ 8. Zoom automático al AOI al cargar resultados
**Problema:** El mapa arranca centrado en coordenadas hardcodeadas `[-70.7, -30.5]`.
**Solución:** Calcular `fitBounds` del bbox del job al cargar `MapViewer`, animado.
**Archivos:** `web/src/components/MapViewer.jsx`

### ✅ 9. Polígono AOI visible en el mapa
**Problema:** No hay forma de ver dónde se hizo el análisis.
**Solución:** Agregar layer GeoJSON con el rectángulo del AOI (línea punteada verde).
**Archivos:** `MapViewer.jsx`, `geoprospect/api/routes/jobs.py` (exponer bbox en response)

### ✅ 10. Targets como polígonos (no triángulos)
**Problema:** Los targets se muestran como triángulos de marcador. El pipeline genera polígonos reales en `targets.gpkg`.
**Solución:** Usar los polígonos del GeoJSON (fill + outline) como ya está en el código, y agregar marcador de centroide encima.
**Archivos:** `MapViewer.jsx`

### ✅ 11. Coordenadas lat/lon en la tabla de targets
**Problema:** La tabla muestra `X: 316706 Y: 6735538` (UTM) — confuso para el usuario.
**Solución:** Usar los campos `lon`/`lat` que ya calculamos en el endpoint de targets, mostrarlos como `Lat: -29.87 Lon: -71.05`.
**Archivos:** `web/src/components/TargetTable.jsx`

### ✅ 12. Colorbar con valores reales (no solo Low/High)
**Problema:** La leyenda actual no muestra valores numéricos.
**Solución:** Exponer el rango del raster (p2, p98) vía endpoint, mostrar ticks numéricos sobre el gradiente.
**Archivos:** `routes/layers.py` (nuevo endpoint `/api/jobs/{id}/stats`), `LayerPanel.jsx`

### ✅ 13. Indicador de posición en cola
**Problema:** Si hay un job corriendo y alguien crea otro, el segundo queda en `pending` sin feedback.
**Solución:** Mostrar "En cola — posición #2" en el ProgressStream.
**Archivos:** `ProgressStream.jsx`, `worker.py`

---

## 🟢 CALIDAD DE ANÁLISIS — Resultados más precisos

### ✅ 14. Scores más discriminantes
**Problema:** Los scores están muy comprimidos (0.510–0.532) — difícil distinguir buenos de malos targets.
**Análisis:** El overlay ponderado normalizado a [0,1] pero los pesos suman 1.0 y la varianza natural de los índices es baja.
**Solución:** Aplicar stretch de contraste al score final (percentil 2–98 → [0,1]) o usar un modelo más discriminante.
**Archivos:** `geoprospect/prospectivity/model.py`

### 15. Cloud masking con banda SCL
**Problema:** No se usa la banda SCL (Scene Classification Layer) de Sentinel-2 L2A para enmascarar nubes.
**Solución:** Descargar B_SCL, usarla como máscara en `stack_bands()` para invalidar pixels nubosos.
**Archivos:** `ingestion/aws_sentinel.py`, `preprocessing/band_stack.py`

### ✅ 16. Salida como Cloud Optimized GeoTIFF (COG)
**Problema:** Los `.tif` de salida son GeoTIFFs normales — rio-tiler puede servir tiles de COGs mucho más rápido.
**Solución:** Al guardar cada output, agregar `copy_src_overviews=True` + `COMPRESS=DEFLATE` + overviews vía rasterio.
**Archivos:** `spectral_indices/index_stage.py`, `structural_stage.py`, `prospectivity/model.py`

### ✅ 17. Reporte de calidad del análisis
**Problema:** No hay indicador de qué tan confiables son los resultados (% de nubes, cobertura de datos, fecha).
**Solución:** Agregar metadata al job response: cloud_cover_pct, valid_pixel_pct, date_used, tile_used.

---

## 🔵 INFRAESTRUCTURA & CÓDIGO

### ✅ 18. Limpieza automática de jobs viejos
**Problema:** Los jobs y archivos se acumulan indefinidamente. Railway tiene límite de disco.
**Solución:** Background task que borra jobs > 30 días o cuando el disco supere 80% de uso.

### 19. Eliminar CORS `"*"` en producción
**Problema:** `ALLOWED_ORIGINS` default es `"*"` — cualquier sitio puede hacer requests al backend.
**Solución:** Forzar `ALLOWED_ORIGINS` en Railway env, validar que esté seteada en startup.
**Archivos:** `geoprospect/api/main.py`

### 20. Tests para frontend
**Problema:** Los tests de React (Jest/Vitest) son stubs mínimos para JobCard y ProgressStream.
**Solución:** Tests con React Testing Library para MapViewer, TargetTable, NewAnalysisWizard.

### ✅ 21. Typing estricto en API responses
**Problema:** Algunos endpoints retornan dicts crudos sin Pydantic model → errores difíciles de detectar.
**Solución:** `response_model=` en todos los routers, validar con `model_validate`.

### ✅ 22. Variables de entorno documentadas
**Problema:** No hay `.env.example` — quien clone el repo no sabe qué variables necesita.
**Solución:** Crear `.env.example` con todas las variables: `SECRET_KEY`, `ADMIN_PASSWORD`, `ALLOWED_ORIGINS`, `DATABASE_URL`, `DATA_DIR`, `VITE_API_URL`.

---

## Priorización sugerida

| Sprint | Items | Objetivo |
|--------|-------|----------|
| **Sprint 1** | #1, #2, #3 | App usable en producción real |
| **Sprint 2** | #4, #8, #9, #11 | UX sólida para demos a clientes |
| **Sprint 3** | #5, #7, #14, #16 | Estabilidad y precisión |
| **Sprint 4** | #6, #15, #17 | Diferenciación profesional |
| **Sprint 5** | #18–#22 | Calidad de código / producción |
