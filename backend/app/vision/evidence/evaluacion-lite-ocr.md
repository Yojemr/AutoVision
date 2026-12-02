# Evaluación del perfil `lite`

- Fecha UTC: 2026-12-02T21:50:12+00:00
- Modo: recorte etiquetado
- Muestras: 6 (datos ficticios)
- Errores de escaneo: 0

## Matrícula (OCR)

| Métrica | Valor |
| --- | --- |
| Coincidencia exacta | 5/6 (83.3 %) |
| CER medio | 0.03 |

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
| 3890.52 | 3707.8 | 5275.93 | 5275.93 |

| Carga | ms |
| --- | --- |
| ocr | 7714.77 |
| Memoria máxima del proceso | 872.5 MB |

## Detalle por muestra

| Archivo | Esperada | Leída | Estado | CER | Conf. | Leyenda | Servicio | ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01_blanca_bogota.png | ABC123 | ABC123 | ok | 0 | 0.66 | Bogotá D.C. | publico | 3804.29 |
| 02_amarilla_medellin.png | XYZ78D | XYZZ8D | inconclusive | 0.17 | 0.98 | Medellín | indeterminado | 5275.93 |
| 03_blanca_colombia.png | QWE456 | QWE456 | ok | 0 | 1 | sin determinar | publico | 3804.23 |
| 04_sin_leyenda.png | JKL321 | JKL321 | ok | 0 | 1 | sin determinar | indeterminado | 3371.22 |
| 05_reflejo.png | MNO789 | MNO789 | ok | 0 | 0.96 | Cali | indeterminado | 3379.64 |
| 06_desenfocada.png | PQR654 | PQR654 | ok | 0 | 0.97 | Bogotá D.C. | publico | 3707.8 |

## Procedencia del modelo

- Artefacto: `yolov8n-license-plate-de`
- Versión: YOLOv8n, 39 épocas, mAP50 0.992 sobre german-license-plates (600 imágenes, Roboflow v3)
- Licencia: MIT (repositorio del modelo); dataset Public Domain
- Origen: Hugging Face: manitriesCV/License-Plate-Reader
- SHA-256: `85f007de4d9c5f300d496ffb7d9fd6ca100a689bc6a22b631707756549b55f97`
- OCR: EasyOCR 1.7.2 (idiomas: en, GPU: False)

Las imágenes de esta evaluación son ficticias. El reporte no incluye nombres ni datos del padrón.

