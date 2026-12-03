# Módulo de visión (`feat(ai-core)`)

Parte 2 del equipo: **Especialista IA & Visión Artificial**. Este módulo cubre
la carga de pesos, la detección y el recorte de la placa, el OCR de la
matrícula, la lectura de la leyenda inferior, la estimación visual del tipo de
servicio y la evidencia de la clase de vehículo.

No incluye rutas HTTP, esquemas de FastAPI, registro de visitas, padrón ni
interfaz. Esas piezas corresponden a los otros roles y se integran en los
hitos `feat(api)` y `feat(ui-cam)`.

## Archivos

| Archivo | Responsabilidad |
| --- | --- |
| `profiles.py` | Perfil activo, parámetros del detector y del OCR, ajustes por entorno. |
| `weights.py` | Manifiesto de pesos, descarga y verificación SHA-256. |
| `image_input.py` | Validación de tamaño, formato y dimensiones antes de inferir. |
| `preprocess.py` | Recortes, geometría, escala de grises y medidas de color del borde. |
| `detector.py` | Adaptador YOLOv8; traduce cajas al fotograma original. |
| `ocr.py` | Normalización de matrículas y adaptador de EasyOCR. |
| `legend.py` | Lectura del texto inferior y reconocimiento de municipio o distrito. |
| `municipalities.py` | Localidades reconocidas y alias normalizados. |
| `text.py` | Normalización común de nombres (mayúsculas, sin tildes). |
| `service.py` | Estimación visual del tipo de servicio con sus alternativas. |
| `vehicle.py` | Normalización de clases de vehículo y su evidencia. |
| `reader.py` | Orquestación del escaneo, estado de la lectura y tiempos. |
| `errors.py` | Errores tipados del dominio de visión. |
| `samples.py` | Genera placas ficticias y sus etiquetas de evaluación. |
| `evaluation.py` | Mide matrícula, leyenda, servicio, latencia y memoria. |
| `evidence/` | Reporte reproducible de la evaluación en CPU. |

## Uso desde la API

Los modelos se cargan durante el arranque, nunca dentro de la ruta de escaneo.
La capa HTTP del hito `feat(api)` solo necesita inicializar el lector y luego
pedir una lectura:

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.vision import get_reader, init_reader


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_reader()  # descarga/verifica pesos y carga detector + OCR una vez
    yield


app = FastAPI(lifespan=lifespan)

# Dentro de POST /api/v1/parking/scan-plate:
# result = get_reader().read_bytes(data, content_type=content_type)
# respuesta = result.to_dict()
```

Un escaneo **no crea ni cierra visitas**. Solo devuelve una lectura para que el
operario la confirme o la corrija.

### Resultado

`ScanResult.to_dict()` produce un diccionario serializable con este contenido:

| Campo | Tipo | Nota |
| --- | --- | --- |
| `status` | `ok` \| `inconclusive` | Una lectura dudosa se devuelve con su mejor texto y la edición habilitada. |
| `plate` | `str` | Matrícula normalizada: mayúsculas, sin espacios ni guiones. No se corrigen caracteres parecidos. |
| `plate_valid` | `bool` | Cumple `ABC123` o `ABC12D`. |
| `confidence` | `float` | Confianza del OCR de la matrícula. Las demás etapas informan su propio estado. |
| `bbox` | `[x1, y1, x2, y2]` | Coordenadas en píxeles respecto del fotograma enviado. |
| `frame_size` | `[ancho, alto]` | Dimensiones del fotograma procesado. |
| `legend` | objeto | `text`, `municipality`, `status` (`read`/`undetermined`/`missing`), `confidence`, `reason`. |
| `service` | objeto | `value` (`particular`/`publico`/`oficial`/`indeterminado`), `evidence` (`visual`/`none`), `confidence`, `candidates`, `reason`. |
| `vehicle_type` | `str` | `car`, `motorcycle`, `truck`, `bus`, `van`, `suv` o `unknown`. |
| `vehicle_evidence` | `str` | `detector`, `registry` o `none`. |
| `detections` | `int` | Placas detectadas en el fotograma. |
| `timings_ms` | objeto | `decode`, `detect`, `crop`, `ocr`, `legend`, `service`, `vehicle`, `total`. |
| `reason` | `str` | Motivo cuando `status` es `inconclusive`. |

### Errores y traducción sugerida

| Error | `code` | Situación |
| --- | --- | --- |
| `InvalidImage` | `imagen_invalida` | Cuerpo vacío, formato no admitido, demasiado grande o píxeles excesivos. |
| `NoPlateDetected` | `placa_no_detectada` | No hay ninguna placa en el fotograma. |
| `AmbiguousPlates` | `varias_placas` | Varias placas con confianza comparable: pedir otra captura. |
| `ProfileError` | `perfil_invalido` | Perfil desconocido, parámetro inválido o motor no instalado. |
| `WeightsError` | `pesos_invalidos` | Pesos ausentes, descarga fallida o huella distinta. |
| `ReaderNotInitialized` | `lector_no_inicializado` | La API escaneó antes de llamar a `init_reader()`. |
| `OcrError` | `ocr_error` | Fallo del motor de OCR durante la lectura. |

Sugerencia para el contrato HTTP: `InvalidImage`, `NoPlateDetected` y
`AmbiguousPlates` como `422` con su `code`; `status="inconclusive"` como `200`
para permitir la corrección del operario; los fallos de arranque como `500` o
`503`. La decisión final corresponde al rol de backend.

## Perfiles de inferencia

`AUTOVISION_MODEL_PROFILE` selecciona el perfil. Solo se cargan el detector y
el OCR del perfil activo.

| Parámetro | `lite` | `full` |
| --- | --- | --- |
| Detector | YOLOv8n (`yolov8n-license-plate-de`) | Mismo artefacto por defecto, sustituible por YOLOv8s/m |
| `imgsz` | 640 | 1280 |
| Confianza del detector | 0.25 | 0.30 |
| Altura mínima del recorte para OCR | 128 px | 192 px |
| Altura máxima del recorte para OCR | 256 px | 320 px |
| Fracción de leyenda inferior | 0.34 | 0.34 |
| Altura de la leyenda | 128 px | 160 px |
| Confianza mínima de OCR | 0.55 | 0.60 |
| Margen de ambigüedad | 0.15 | 0.15 |

El perfil `full` mantiene el mismo esquema de respuesta. Para usar un detector
más grande, define `AUTOVISION_WEIGHTS_FULL_URL` y
`AUTOVISION_WEIGHTS_FULL_SHA256` con un artefacto aprobado y verificado.

### Pesos registrados

| Artefacto | Origen | Versión | Licencia | SHA-256 |
| --- | --- | --- | --- | --- |
| `yolov8n-license-plate-de` | Hugging Face: `manitriesCV/License-Plate-Reader` | YOLOv8n, 39 épocas, mAP50 0.992 sobre `german-license-plates` (600 imágenes, Roboflow v3) | MIT en el repositorio; conjunto de datos Public Domain | `85f007de4d9c5f300d496ffb7d9fd6ca100a689bc6a22b631707756549b55f97` |

Los pesos no se guardan en el repositorio: `backend/weights/` está ignorado.
Se descargan al arrancar o con el comando de apoyo, y siempre se verifica la
huella antes de cargarlos:

```bash
cd backend
python -m app.vision.weights            # tabla del manifiesto
python -m app.vision.weights --fetch all
python -m app.vision.weights --record ruta/al/modelo.pt
```

**Limitación conocida:** el detector disponible fue entrenado con placas
alemanas. Localiza regiones rectangulares de placa, pero su precisión con
placas colombianas debe medirse con fotografías permitidas antes de usarlo en
producción. Las placas planas sintéticas de la evaluación no pertenecen a su
dominio, por eso la evaluación de OCR usa recortes etiquetados. En una
comprobación local con cuatro fotografías colombianas CC BY-SA (no incluidas en
el repositorio), el adaptador detectó una sola al umbral del perfil `lite` y el
resto devolvió `NoPlateDetected`. Para el despliegue conviene ajustar el
detector con imágenes colombianas autorizadas. Para medir el fotograma completo,
prepara etiquetas sin `bbox` y ejecuta el mismo script en modo
`fotograma completo`.

## Variables de entorno

| Variable | Por defecto | Uso |
| --- | --- | --- |
| `AUTOVISION_MODEL_PROFILE` | `lite` | Perfil activo: `lite` o `full`. Un valor desconocido impide el arranque. |
| `AUTOVISION_WEIGHTS_DIR` | `backend/weights` | Carpeta local de pesos y modelos de OCR. |
| `AUTOVISION_WEIGHTS_LITE_URL` / `_SHA256` | vacío | Sustituye el artefacto del perfil `lite`; ambas variables son obligatorias juntas. |
| `AUTOVISION_WEIGHTS_FULL_URL` / `_SHA256` | vacío | Sustituye el artefacto del perfil `full`. |
| `AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD` | `true` | Permite descargar pesos del detector y modelos de EasyOCR ausentes al arrancar. |
| `AUTOVISION_MAX_UPLOAD_BYTES` | `8388608` | Tamaño máximo del fotograma (8 MiB). |
| `AUTOVISION_MAX_IMAGE_PIXELS` | `16000000` | Píxeles máximos antes de inferir. |
| `AUTOVISION_OCR_LANGS` | `en` | Idiomas de EasyOCR separados por coma. |
| `AUTOVISION_OCR_GPU` | `false` | El taller exige inferencia en CPU. |

## Evaluación en CPU

El reporte reproducible está en
[`evidence/evaluacion-lite-ocr.md`](evidence/evaluacion-lite-ocr.md) y su JSON
en [`evidence/evaluacion-lite-ocr.json`](evidence/evaluacion-lite-ocr.json).
Se generó con placas ficticias, EasyOCR 1.7.2 y el perfil `lite` en CPU:

| Métrica | Resultado |
| --- | --- |
| Matrícula exacta | 5/6 (83.3 %), CER medio 0.03 |
| Leyenda con localidad | 2/2; 2 casos sin determinar correctos |
| Servicio determinado | 3/3; 3 indeterminados correctos |
| Latencia del recorte | media 3750 ms, p50 3433 ms, p95 5291 ms |
| Carga del OCR en frío | 7447 ms |
| Memoria máxima del proceso | 855.2 MB |

El único error de matrícula es el caso de moto `XYZ78D`, leído como `XYZZ8D`:
el OCR confunde `7` con `Z`. La lectura queda `inconclusive` y el operario la
corrige, tal como exige la guía.

Para reproducir la medición:

```bash
cd backend
python -m app.vision.samples --output /tmp/autovision-placas
python -m app.vision.evaluation \
    --images /tmp/autovision-placas \
    --labels /tmp/autovision-placas/labels.json \
    --output-json /tmp/autovision-placas/reporte.json \
    --output-md /tmp/autovision-placas/reporte.md
```

`app/vision/evaluation.py` informa coincidencia exacta, error por carácter,
aciertos de leyenda y servicio separando casos claros e indeterminados, latencia
por percentiles, tiempo de carga en frío, memoria máxima y la procedencia del
modelo. Si todas las etiquetas traen `bbox`, evalúa los recortes sin cargar el
detector; si falta alguna, carga el detector y procesa el fotograma completo.
Con `--no-download`, los modelos que requiere la evaluación deben estar
disponibles localmente.

### Validación con fotografías reales (local)

Como comprobación complementaria se ejecutó el mismo evaluador sobre cuatro
fotografías de placas colombianas con licencia CC BY-SA obtenidas de Wikimedia
Commons. Las imágenes no se guardan en el repositorio; solo se registra la
medición agregada y su procedencia.

| Métrica | Resultado |
| --- | --- |
| Matrícula exacta | 1/3 (33.3 %), CER medio 0.22 |
| Leyenda con localidad | 4/4 (100 %) |
| Servicio determinado | 2/2 (100 %) |
| Detección automática | 1/4 fotogramas al umbral de `lite` |

Las dos matrículas no exactas corresponden a una placa de 1991 y a una imagen de
440 px con desenfoque; ambas quedan `inconclusive` y editables. La lectura sobre
recortes nítidos y la leyenda inferior sí son correctas. La detección automática
es la etapa más débil con diseños colombianos, como se anota en la limitación
del detector.

### Lectura de los resultados

- **Memoria:** 872.5 MB del proceso supera los 512 MB de Render Free. Antes de
  desplegar el perfil `lite` hay que medir en el servicio real y, si no cabe,
  reducir el runtime (por ejemplo OCR cuantizado u ONNX) o usar un plan con más
  memoria. El perfil `full` consume más.
- **Latencia:** unos 3.9 s por recorte en esta máquina. La captura debe mostrar
  un estado de espera y no disparar escaneos duplicados.
- **Arranque:** la carga del OCR tarda varios segundos; debe ocurrir en el
  arranque del servicio y no en la primera solicitud del operario.

## Verificación sin pruebas en el repositorio

El hito no incluye una carpeta de pruebas: la verificación se hace con el
evaluador y con las comprobaciones de este documento.

```bash
cd backend
python -m app.vision.evaluation --help
python -m app.vision.samples --output /tmp/autovision-placas
```

Resultado local del perfil `lite` con EasyOCR en CPU: 6 muestras procesadas,
5 matrículas exactas (el caso de moto queda `inconclusive`), leyenda y servicio
con sus casos claros e indeterminados correctos, y el reporte guardado en
`evidence/`. Las muestras se generan en memoria; no se guardan fotogramas
reales en el repositorio.

## Privacidad y alcance

- Las imágenes se procesan en memoria y no se escriben en disco.
- La validación de tamaño, formato y dimensiones ocurre antes de inferir.
- Los resultados de escaneo no contienen nombres ni datos del padrón.
- La estimación de servicio es visual (`evidence="visual"`). Una verificación
  contra el padrón corresponde a la consulta de registro y debe informarse como
  `evidence="registry"`.
- La leyenda `COLOMBIA` nunca se registra como municipio, y el fondo amarillo
  por sí solo no distingue particular de oficial.

## Pendientes de esta parte

1. Ajustar el detector con un conjunto colombiano autorizado y repetir la
   medición de `lite` y `full` con las mismas fotografías. La comprobación
   inicial con cuatro fotos CC BY-SA ya está registrada en este documento.
2. Fijar un detector YOLOv8s/m aprobado para `full` cuando exista una mejora
   verificable.
3. Definir la fuente validada de la clase de vehículo; mientras no exista,
   `vehicle_type` se informa como `unknown`.
4. Recalibrar umbrales de color, confianza y ambigüedad con imágenes reales
   autorizadas.
5. Reducir el consumo de memoria si el despliegue debe caber en 512 MB.
