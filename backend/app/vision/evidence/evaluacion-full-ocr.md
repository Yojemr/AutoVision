# Evaluación del perfil `full`

- Fecha UTC: 2026-12-03T02:21:18+00:00
- Modo: recorte etiquetado
- Muestras: 6
- Errores de escaneo: 0

## Matrícula (OCR)

| Métrica | Valor |
| --- | --- |
| Coincidencia exacta | 6/6 (100.0 %) |
| CER medio | 0 |

## Leyenda inferior

| Casos | Acierto |
| --- | --- |
| Totales | 4 |
| Con localidad esperada | 2 |
| Sin determinar esperados | 2 |
| Exactitud | 100.0 % |

## Tipo de servicio

| Casos | Exactitud |
| --- | --- |
| Determinados esperados | 3 (100.0 %) |
| Indeterminados esperados | 3 (100.0 %) |

## Latencia (ms)

| Media | p50 | p95 | Máxima |
| --- | --- | --- | --- |
| 466.75 | 452.72 | 671.55 | 671.55 |

| Carga | ms |
| --- | --- |
| ocr | 6228.41 |
| Memoria máxima del proceso | 634.8 MB |

## Detalle por muestra

| Archivo | Esperada | Leída | Estado | CER | Conf. | Leyenda | Servicio | ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01_blanca_bogota.png | ABC123 | ABC123 | ok | 0 | 1 | Bogotá D.C. | publico | 671.55 |
| 02_amarilla_medellin.png | XYZ78D | XYZ78D | ok | 0 | 0.87 | Medellín | indeterminado | 584.68 |
| 03_blanca_colombia.png | QWE456 | QWE456 | ok | 0 | 0.99 | sin determinar | publico | 496.03 |
| 04_sin_leyenda.png | JKL321 | JKL321 | ok | 0 | 1 | sin determinar | indeterminado | 249.61 |
| 05_reflejo.png | MNO789 | MNO789 | ok | 0 | 0.97 | Cali | indeterminado | 345.89 |
| 06_desenfocada.png | PQR654 | PQR654 | ok | 0 | 0.99 | Bogotá D.C. | publico | 452.72 |

## Procedencia del modelo

- Artefacto: `yolov8m-iran-license-plate`
- Versión: YOLOv8m, ajuste fino sobre Iran Vehicle Plate Dataset (Kaggle: samyarr/iranvehicleplatedataset)
- Licencia: AGPL-3.0
- Origen: Hugging Face: shalchianmh/Iran_license_plate_detection_YOLOv8m
- SHA-256: `bdd33de7fb5d32cc502a922433a0f65af8857b7196759a2dfa77da8ff3477926`
- OCR: paddleocr 2.10.0 (idiomas: en, GPU: False)

Las muestras no incluyen nombres ni datos del padrón.

