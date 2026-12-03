# Comparación de detectores para el perfil `full`

- Fecha UTC: 2026-12-02
- Equipo: CPU, 4 núcleos
- Ultralytics 8.4.225, PyTorch 2.15.0+cpu
- Entrada: `imgsz=640`, confianza 0.25, IoU 0.45
- Criterio de acierto en recortes: IoU ≥ 0.5 con la caja etiquetada

Se compararon cuatro artefactos con las mismas imágenes. Los recortes
sintéticos y las cuatro placas colombianas etiquetadas sirven para medir el
recorte de OCR; los fotogramas completos de vehículos son los que miden al
detector en su dominio real.

## Artefactos comparados

| Clave | Arquitectura | Origen | Licencia |
| --- | --- | --- | --- |
| `yolov8n-de` | YOLOv8n | `manitriesCV/License-Plate-Reader` | MIT |
| `yolov8s-alpr` | YOLOv8s | `Babblu2821/alpr-plate-detector` | MIT |
| `yolov8m-iran` | YOLOv8m | `shalchianmh/Iran_license_plate_detection_YOLOv8m` | AGPL-3.0 |
| `yolov8m-tdiblik` | YOLOv8m | `TDiblik/main-gate-alpr` | AGPL-3.0 |

`yolov8s-alpr` y `yolov8m-tdiblik` se usaron solo como comparación. El perfil
`full` adopta `yolov8m-iran`: es el YOLOv8m que más fotogramas colombianos
resolvió y mantiene la confianza media más alta entre los YOLOv8m.

## Recortes con etiqueta

| Detector | Sintéticos (6) | Placas colombianas (4) | Confianza media |
| --- | --- | --- | --- |
| `yolov8n-de` | 0/6 | 0/4 | 0.28 |
| `yolov8s-alpr` | 5/6 | 4/4 | 0.89 |
| `yolov8m-iran` | 0/6 | 0/4 | — |
| `yolov8m-tdiblik` | 0/6 | 0/4 | — |

Los YOLOv8m no están entrenados para recortes ajustados de placa y por eso no
los detectan. Ese resultado no invalida el detector: la evaluación de OCR usa
recortes etiquetados y no carga el detector, mientras que el escaneo real
trabaja sobre el fotograma completo.

## Fotogramas completos de vehículos colombianos

Ocho fotografías de Wikimedia Commons con licencia CC BY-SA, no incluidas en
el repositorio. No tienen cajas etiquetadas: se informa cuántos fotogramas
reciben al menos una detección y la confianza de la caja principal. La imagen
de un bus (`2_Puente_Berlinas_Cúcuta_ene_2019.jpg`) no muestra una placa
legible y se conserva como caso negativo.

| Detector | Fotogramas con detección | Confianza media | IoU medio frente a `yolov8s` |
| --- | --- | --- | --- |
| `yolov8n-de` | 6/8 | 0.693 | 0.827 |
| `yolov8s-alpr` | 6/8 | 0.795 | 1.000 |
| `yolov8m-iran` | **7/8** | **0.785** | 0.698 |
| `yolov8m-tdiblik` | 7/8 | 0.683 | 0.858 |

El IoU frente a `yolov8s` es una medida de concordancia, no de verdad
absoluta. `yolov8s` se toma como referencia porque detectó las cuatro placas
colombianas etiquetadas con confianza media 0.92.

## Resolución de entrada

`yolov8m-iran` empeora al aumentar la entrada a 1280: baja de 7/8 a 6/8
fotogramas y la confianza media cae. Por eso el perfil `full` usa 640, igual
que `lite`, y concentra su ventaja en el detector YOLOv8m, el motor PaddleOCR
y los recortes de OCR más grandes. La comparación se hizo con las mismas
fotografías y el mismo umbral de confianza.

## Reproducción

```bash
cd backend
python - <<'PY'
from pathlib import Path
from PIL import Image
from ultralytics import YOLO

model = YOLO("yolov8m-iran-license-plate.pt")
for path in sorted(Path("fotogramas").glob("*.jpg")):
    result = model.predict(
        source=Image.open(path).convert("RGB"),
        imgsz=640,
        conf=0.25,
        iou=0.45,
        verbose=False,
    )[0]
    print(path.name, len(result.boxes))
PY
```

Los fotogramas reales no se guardan en el repositorio. Para repetir la
medición se deben usar imágenes propias o con licencia que permita el uso
académico.
