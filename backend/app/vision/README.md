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
| `ocr.py` | Normalización de matrículas y adaptadores de EasyOCR y PaddleOCR. |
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
| Detector | YOLOv8n (`yolov8n-license-plate-de`) | YOLOv8m (`yolov8m-iran-license-plate`) |
| Motor de OCR | EasyOCR | PaddleOCR |
| `imgsz` | 640 | 640 |
| Confianza del detector | 0.25 | 0.30 |
| Altura mínima del recorte para OCR | 128 px | 192 px |
| Altura máxima del recorte para OCR | 256 px | 320 px |
| Fracción de leyenda inferior | 0.34 | 0.34 |
| Altura de la leyenda | 128 px | 160 px |
| Confianza mínima de OCR | 0.55 | 0.60 |
| Margen de ambigüedad | 0.15 | 0.15 |

El perfil `full` mantiene el mismo esquema de respuesta. Usa un detector
YOLOv8m distinto y PaddleOCR; no reutiliza los pesos ni el motor de `lite`. La
entrada se mantiene en 640 porque la comparación local mostró que el YOLOv8m
elegido baja de 7/8 a 6/8 fotogramas colombianos con detección al pasar a 1280.
Para sustituir el detector, define `AUTOVISION_WEIGHTS_FULL_URL` y
`AUTOVISION_WEIGHTS_FULL_SHA256` con un artefacto aprobado y verificado.

### Selección del motor de OCR

La decisión se tomó con las mismas imágenes preparadas y el mismo
preprocesamiento. PaddleOCR 2.10.0 (PP-OCRv3 en) fue mejor en precisión,
latencia y arranque que EasyOCR 1.7.2:

| Motor | Matrícula exacta | CER medio | Latencia media | Carga en frío |
| --- | --- | --- | --- | --- |
| PaddleOCR | 9/9 | 0.00 | 429 ms | 3.6 s |
| EasyOCR | 7/9 | 0.074 | 12 258 ms | 16.2 s |

La comparación usó los 6 recortes sintéticos y las 4 fotografías colombianas
etiquetadas. El reporte del perfil `full` sobre los recortes sintéticos está en
[`evidence/evaluacion-full-ocr.md`](evidence/evaluacion-full-ocr.md).

### Pesos registrados

| Artefacto | Origen | Versión | Licencia | SHA-256 |
| --- | --- | --- | --- | --- |
| `yolov8n-license-plate-de` | Hugging Face: `manitriesCV/License-Plate-Reader` | YOLOv8n, 39 épocas, mAP50 0.992 sobre `german-license-plates` (600 imágenes, Roboflow v3) | MIT en el repositorio; conjunto de datos Public Domain | `85f007de4d9c5f300d496ffb7d9fd6ca100a689bc6a22b631707756549b55f97` |
| `yolov8m-iran-license-plate` | Hugging Face: `shalchianmh/Iran_license_plate_detection_YOLOv8m` | YOLOv8m, ajuste fino sobre Iran Vehicle Plate Dataset (Kaggle: `samyarr/iranvehicleplatedataset`) | AGPL-3.0 | `bdd33de7fb5d32cc502a922433a0f65af8857b7196759a2dfa77da8ff3477926` |

Los pesos no se guardan en el repositorio: `backend/weights/` está ignorado.
Se descargan al arrancar o con el comando de apoyo, y siempre se verifica la
huella antes de cargarlos:

```bash
cd backend
python -m app.vision.weights            # tabla del manifiesto
python -m app.vision.weights --fetch all
python -m app.vision.weights --record ruta/al/modelo.pt
```

**Limitación conocida:** ninguno de los detectores fue entrenado con placas
colombianas. `lite` usa un YOLOv8n ajustado con placas alemanas y `full` un
YOLOv8m ajustado con placas de Irán. En la comprobación local con ocho
fotografías colombianas CC BY-SA (no incluidas en el repositorio), el YOLOv8m
de `full` devolvió detección en 7/8 fotogramas y el YOLOv8n de `lite` en 6/8 a
640. La imagen de un bus sin placa legible se conserva como caso negativo. El
detalle está en
[`evidence/evaluacion-full-deteccion.md`](evidence/evaluacion-full-deteccion.md).
Las placas planas sintéticas no pertenecen al dominio de los detectores, por
eso la evaluación de OCR usa recortes etiquetados. Para el despliegue conviene
ajustar el detector con imágenes colombianas autorizadas. Para medir el
fotograma completo, prepara etiquetas sin `bbox` y ejecuta el mismo script en
modo `fotograma completo`.

PaddleOCR descarga sus modelos en `weights/paddleocr/{det,rec,cls}` y los
verifica al cargarlos. El contenedor de despliegue debe incluir las
bibliotecas de sistema que necesitan OpenCV y PaddlePaddle; las dependencias
`opencv-*-headless` se declaran al final de `requirements.txt` para que
PaddleOCR no imponga las variantes de escritorio. En un servidor sin GPU,
PaddleOCR y YOLOv8m comparten CPU y memoria, por lo que el dimensionamiento
debe medirse con el perfil completo cargado.

## Variables de entorno

| Variable | Por defecto | Uso |
| --- | --- | --- |
| `AUTOVISION_MODEL_PROFILE` | `lite` | Perfil activo `lite`, `full` o `ultralite`. Un valor desconocido impide el arranque. |
| `AUTOVISION_WEIGHTS_DIR` | `backend/weights` | Carpeta local de pesos y modelos de OCR (`easyocr/` o `paddleocr/`). |
| `AUTOVISION_WEIGHTS_LITE_URL` / `_SHA256` | vacío | Sustituye el artefacto del perfil `lite`; ambas variables son obligatorias juntas. |
| `AUTOVISION_WEIGHTS_FULL_URL` / `_SHA256` | vacío | Sustituye el artefacto del perfil `full`. |
| `AUTOVISION_WEIGHTS_ULTRALITE_URL` / `_SHA256` | vacío | Configura un ONNX alojado con su SHA-256. Para una exportación local basta la huella si difiere de la registrada. |
| `AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD` | `true` | Permite descargar pesos del detector y modelos de OCR ausentes al arrancar. |
| `AUTOVISION_MAX_UPLOAD_BYTES` | `8388608` | Tamaño máximo del fotograma (8 MiB). |
| `AUTOVISION_MAX_IMAGE_PIXELS` | `16000000` | Píxeles máximos antes de inferir. |
| `AUTOVISION_OCR_LANGS` | `en` | Idiomas del OCR separados por coma. EasyOCR usa la lista; PaddleOCR usa el primero. |
| `AUTOVISION_OCR_GPU` | `false` | El taller exige inferencia en CPU. |

## Evaluación en CPU

Los reportes reproducibles están en
[`evidence/evaluacion-lite-ocr.md`](evidence/evaluacion-lite-ocr.md) y
[`evidence/evaluacion-full-ocr.md`](evidence/evaluacion-full-ocr.md), con sus
JSON equivalentes. Se generaron con las mismas placas ficticias y en CPU:

| Métrica | `lite` (EasyOCR 1.7.2) | `full` (PaddleOCR 2.10.0) |
| --- | --- | --- |
| Matrícula exacta | 5/6 (83.3 %), CER medio 0.03 | **6/6 (100 %), CER medio 0** |
| Leyenda con localidad | 2/2; 2 sin determinar correctos | 2/2; 2 sin determinar correctos |
| Servicio determinado | 3/3; 3 indeterminados correctos | 3/3; 3 indeterminados correctos |
| Latencia del recorte | media 3750 ms, p50 3433 ms, p95 5291 ms | **media 467 ms, p50 453 ms, p95 672 ms** |
| Carga del OCR en frío | 7447 ms | **6228 ms** |
| Memoria máxima del proceso | 855.2 MB | **634.8 MB** |

La evaluación de OCR usa recortes etiquetados y no carga el detector, así que
la memoria de `full` no incluye YOLOv8m. El perfil completo debe medirse en el
servicio real antes de fijar el plan de despliegue.

En `lite`, el único error de matrícula es el caso de moto `XYZ78D`, leído como
`XYZZ8D`: el OCR confunde `7` con `Z`. La lectura queda `inconclusive` y el
operario la corrige, tal como exige la guía. `full` lee ese caso correctamente.

Para reproducir la medición:

```bash
cd backend
python -m app.vision.samples --output /tmp/autovision-placas
python -m app.vision.evaluation \
    --images /tmp/autovision-placas \
    --labels /tmp/autovision-placas/labels.json \
    --profile lite \
    --output-json /tmp/autovision-placas/reporte-lite.json \
    --output-md /tmp/autovision-placas/reporte-lite.md
python -m app.vision.evaluation \
    --images /tmp/autovision-placas \
    --labels /tmp/autovision-placas/labels.json \
    --profile full \
    --output-json /tmp/autovision-placas/reporte-full.json \
    --output-md /tmp/autovision-placas/reporte-full.md
```

`app/vision/evaluation.py` informa coincidencia exacta, error por carácter,
aciertos de leyenda y servicio separando casos claros e indeterminados, latencia
por percentiles, tiempo de carga en frío, memoria máxima y la procedencia del
modelo. Si todas las etiquetas traen `bbox`, evalúa los recortes sin cargar el
detector. Si falta `bbox` en alguna, aplica detección a todos los fotogramas,
incluidos los que tienen `bbox`.
Las opciones `--profile` y `--weights-dir` tienen prioridad sobre las variables
de entorno correspondientes.
Con `--no-download`, los modelos que requiere la evaluación deben estar
disponibles localmente.

### Instalación de `ultralite`

El perfil ejecuta YOLOv8n en ONNX Runtime con entrada fija de 640 px y usa
RapidOCR con los modelos móviles PP-OCRv4. La API mantiene las rutas, los
campos de respuesta y la revisión humana de los demás perfiles. El archivo
`requirements-ultralite.txt` instala el runtime de CPU, con una hebra por
sesión. El inglés es el alfabeto configurado para leer matrículas y leyendas
latinas. El reconocimiento de municipios aplica la misma normalización del
módulo de visión.

Desde `backend/`, preparar el detector en un entorno de exportación con
Python 3.12. El exportador verifica la huella del YOLOv8n original, usa la
carga restringida de Ultralytics y genera `weights/yolov8n-license-plate-de-640.onnx`.

```shell
python -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-ultralite-export.txt
python -m app.vision.export_ultralite
```

En un entorno de ejecución independiente, instalar
`python -m pip install -r requirements-ultralite.txt`, configurar
`AUTOVISION_MODEL_PROFILE=ultralite` y arrancar
`uvicorn app.main:app --host 127.0.0.1 --port 8000`. Si el exportador obtiene
una huella distinta de la registrada, configurar la que imprime el comando en
`AUTOVISION_WEIGHTS_ULTRALITE_SHA256`. Para descargar el detector en otro
servidor, configurar además `AUTOVISION_WEIGHTS_ULTRALITE_URL` con la URL del
artefacto validado. Los pesos se mantienen fuera del repositorio.

Los modelos móviles del OCR se descargan y verifican al arrancar cuando
`AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD=true`. Para arrancar sin red, usar
`AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD=false` con los tres modelos ya preparados
en `AUTOVISION_WEIGHTS_DIR`: el detector en la raíz y los dos modelos de OCR
en `rapidocr/`. La aplicación verifica sus huellas y precarga el OCR durante
el arranque.

La [evaluación local de ultralite](evidence/evaluacion-ultralite.md) registra
los resultados del OCR, del detector y de la API completa.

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

La comparación de motores con el perfil `full` y los mismos recortes etiquetados
dio estos resultados:

| Motor | Matrícula exacta (3) | CER medio | Leyenda (4) | Latencia media (9 recortes) |
| --- | --- | --- | --- | --- |
| PaddleOCR | 3/3 | 0.00 | 4/4 | 429 ms |
| EasyOCR | 2/3 | 0.167 | 4/4 | 12 258 ms |

La placa de 1991 sigue siendo el caso más difícil; PaddleOCR la resolvió en el
recorte etiquetado y EasyOCR no. La detección sobre el fotograma completo se
mide aparte en
[`evidence/evaluacion-full-deteccion.md`](evidence/evaluacion-full-deteccion.md).

### Lectura de los resultados

- **Memoria:** el OCR de `lite` usa 855.2 MB y el de `full` 634.8 MB. Una
  prueba de humo local con el lector completo de `full` (YOLOv8m + PaddleOCR)
  alcanzó 1021.4 MB, por encima de los 512 MB de Render Free. Antes de
  desplegar hay que medir en el servicio real y, si no cabe, reducir el
  runtime (por ejemplo OCR cuantizado u ONNX) o usar un plan con más memoria.
- **Latencia:** `lite` tarda unos 3.9 s por recorte. En `full`, el OCR de un
  recorte tarda unos 0.46 s, pero un fotograma completo con detector y OCR
  tardó entre 3.9 s y 6.9 s en esta máquina. La captura debe mostrar un estado
  de espera y no disparar escaneos duplicados.
- **Arranque:** la carga del OCR tarda entre 6.2 s y 7.4 s; el lector completo
  de `full` tardó 9.9 s en frío. Debe ocurrir en el arranque del servicio y no
  en la primera solicitud del operario.

## Verificación reproducible

Las pruebas automatizadas de visión usan fotogramas sintéticos y simulan el
detector y el OCR. El evaluador mide la inferencia en CPU y guarda los resultados
en `evidence/`.

```bash
cd backend
python -m app.vision.evaluation --help
python -m app.vision.samples --output /tmp/autovision-placas
```

En los seis recortes sintéticos, EasyOCR (`lite`) leyó 5/6 matrículas exactas y
PaddleOCR (`full`) obtuvo 6/6 con 467 ms de latencia media. La evaluación de
[detección en fotogramas completos](evidence/evaluacion-full-deteccion.md) se
documenta por separado. Los fotogramas reales se mantienen fuera del repositorio.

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

1. Ajustar los detectores con un conjunto colombiano autorizado y repetir la
   medición de `lite` y `full` con las mismas fotografías. La comprobación
   inicial con ocho fotos CC BY-SA ya está registrada en este documento.
2. Revisar la licencia AGPL-3.0 del YOLOv8m y evaluar un artefacto con licencia
   permisiva si el proyecto se distribuye fuera del alcance académico.
3. Definir la fuente validada de la clase de vehículo; mientras no exista,
   `vehicle_type` se informa como `unknown`.
4. Recalibrar umbrales de color, confianza y ambigüedad con imágenes reales
   autorizadas.
5. Reducir el consumo de memoria si el despliegue debe caber en 512 MB. El
   proceso completo de `full` debe medirse con YOLOv8m y PaddleOCR cargados.
