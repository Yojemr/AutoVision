# Evaluación local de ultralite

Windows, Python 3.12.16 y CPU AMD Ryzen 7 5700G. Detector YOLOv8n exportado
en FP32 a 640 px, ONNX Runtime 1.32.0, RapidOCR 3.10.0 y PP-OCRv4 mobile.

| Prueba | Resultado |
| --- | --- |
| Matrícula exacta en seis recortes ficticios con DejaVu Sans Bold | 6/6 |
| Leyenda en cuatro recortes evaluables | 4/4 estados correctos, dos con municipio y dos indeterminados |
| Tiempo medio por recorte en el evaluador | 162 ms, con el OCR cargado |
| Arranque local de FastAPI hasta `GET /health` | 2,11 s, con los modelos ya descargados |
| Pico de memoria residente del proceso Uvicorn en Windows | 171,68 MiB al iniciar y 209,36 MiB con escaneos |
| Tres escaneos HTTP exitosos de un fotograma | 260, 210 y 211 ms |
| Otros fotogramas en la prueba HTTP | Dos capturas ambiguas y tres sin placa detectada |
| Pico en prueba adicional con imagen de 4000 × 4000 px | 321,37 MiB, con HTTP 200 |

En los mismos seis recortes del equipo, `lite` con EasyOCR 1.7.2 acertó
5/6 matrículas y promedió 1940 ms por recorte. Ambos perfiles coincidieron
en los cuatro estados de leyenda evaluados. La muestra sintética es
complementaria a los fotogramas completos.

Los seis fotogramas completos se redujeron a un lado máximo de 1600 px en
la prueba de la API. Se enviaron tres veces por fotograma, con un solo
proceso de Uvicorn. Una solicitud sin autenticación devolvió HTTP 401 y
un archivo vacío devolvió HTTP 400. Los escaneos dejaron vacía la lista
de visitas activas. La memoria se midió con el máximo del conjunto de
trabajo del proceso de Uvicorn. El consumo y los tiempos corresponden a
Windows local con pesos precargados en disco.

La prueba adicional envió imágenes de 1600, 2000, 2700 y 4000 px por
lado a un proceso Uvicorn separado. El pico para 4000 px bajó de
443,10 a 321,37 MiB al reutilizar los fotogramas que ya estaban en RGB.

La comparación del detector usó las mismas seis imágenes y una entrada
cuadrada fija de 640 px en PyTorch y en ONNX. Ambas versiones devolvieron
1, 2, 3, 0, 0 y 0 cajas, respectivamente. El solapamiento mínimo de las
cajas correspondientes fue 0,9615 y la diferencia máxima de confianza fue
0,000001. El solapamiento mide concordancia entre motores.

## Fuentes de los fotogramas

Las imágenes originales se consultaron en Wikimedia Commons y se
procesaron localmente. El repositorio conserva la medición agregada.

- [Hyundai Grand Metro Taxi](https://commons.wikimedia.org/wiki/File:Hyundai_Grand_Metro_Taxi_(53375786047).jpg)
- [Taxis en Medellín](https://commons.wikimedia.org/wiki/File:Taxis_in_Medell%C3%ADn.jpg)
- [Taxi BYD en Medellín](https://commons.wikimedia.org/wiki/File:Taxi_BYD_en_Medell%C3%ADn,_2019.jpg)
- [Bogotá auto KIA](https://commons.wikimedia.org/wiki/File:Bogot%C3%A1_auto_KIA.JPG)
- [2018 Carro Rj Bog N agst](https://commons.wikimedia.org/wiki/File:2018_Carro_Rj_Bog_N_agst.jpg)
- [Puente Berlinas en Cúcuta](https://commons.wikimedia.org/wiki/File:2_Puente_Berlinas_C%C3%BAcuta_ene_2019.jpg)
