# AutoVision

Lector automático de placas vehiculares (ALPR) para parqueaderos. Proyecto 4 del Taller de Python, ML y FastAPI.

## Alcance del taller y de AutoVision

El taller asigna cinco roles y un sprint de 12 horas. La entrega tiene cuatro commits hito y una exposición presencial de hasta 20 minutos el 7 de diciembre. El `README.md` de entrega identifica a los cinco integrantes e incluye las URL del frontend y el backend desplegados.

| Alcance | Funciones |
| --- | --- |
| Obligatorio según la guía | Captura manual o por disparo de la parte frontal o trasera del vehículo. Detección de la placa, recorte visible, OCR, texto editable y confirmación humana del ingreso. Consulta de vehículos activos y tiempo de permanencia. |
| Funcionalidades de AutoVision | Lectura del texto inferior de la placa, estimación visual del tipo de servicio, cruce con el padrón interno, registro de salidas y consulta del tiempo acumulado por placa. |
| Extensiones opcionales | Capacidad configurable y ocupación, alertas por permanencia superior a un límite configurable, visitas por periodo, filtros por placa, fecha o estado y acceso a la consulta oficial del SIMIT. |

El flujo empieza con vista de cámara y captura manual. El operario revisa el recorte y el texto, puede corregirlo o volver a capturar y confirma el movimiento. La lectura y la previsualización no escriben movimientos por sí solas. El panel muestra las visitas activas y permite cerrar una visita por su identificador.

## Interpretación de la imagen

| Dato | Regla de interpretación |
| --- | --- |
| Matrícula | OCR de los caracteres grandes. Guardar la matrícula confirmada en mayúsculas y sin espacios ni guiones usados como separadores. Una lectura dudosa mantiene la edición habilitada. La corrección de caracteres parecidos corresponde al operario. |
| Texto inferior | Leer en un segundo recorte, con ajustes de OCR independientes. Identificar un municipio o distrito de matrícula solo cuando el texto sea legible y corresponda a una localidad reconocida. Conservar el texto leído por separado. Si el texto dice `COLOMBIA`, está ausente o es ambiguo, dejar el municipio sin determinar. La leyenda se refiere a la matrícula del vehículo. |
| Tipo de servicio | Estimar el color de fondo desde el recorte en color, separado del preprocesamiento en escala de grises para OCR. El fondo blanco compatible con el diseño admitido es un indicio de servicio público. El amarillo es compatible con particular y oficial, por lo que requiere evidencia adicional para distinguirlos. Reflejos, placas de formatos especiales y señales débiles producen un resultado indeterminado. Mostrar si el resultado se estimó visualmente o se verificó contra un registro habilitado. |
| Clase de vehículo | `vehicle_type` describe el vehículo, por ejemplo `car`. Su valor procede de una clasificación del vehículo o de una fuente interna validada. Una detección de placa sin evidencia del tipo devuelve `unknown`. Las clases admitidas y su normalización se verifican con imágenes de prueba. |

### Perfiles de inferencia

`AUTOVISION_MODEL_PROFILE` selecciona un perfil de inferencia en el backend. Cada perfil define el detector, sus pesos, el motor de OCR y los parámetros de resolución y procesamiento. Cada instalación carga durante el arranque el perfil asignado y expone el mismo esquema en `POST /api/v1/parking/scan-plate`. El adaptador de visión traduce los resultados de cada modelo a las coordenadas y los campos comunes de la API.

| Perfil | Uso previsto | Candidatos de detección y lectura |
| --- | --- | --- |
| `lite` | Perfil inicial para equipos de recursos limitados y candidato para el despliegue. | YOLOv8n con pesos específicos para placas y EasyOCR en CPU. Evaluar un formato de inferencia ligero si el conjunto rebasa el presupuesto de memoria del servidor. |
| `full` | Equipos con mayor capacidad y servidores dimensionados para esta carga. | Evaluar un detector de placas más grande, por ejemplo YOLOv8s o YOLOv8m si hay pesos aptos, y una resolución de entrada mayor. Mantener el OCR inicial para aislar la comparación y evaluar PaddleOCR si aporta una mejora verificable. |
| `ultralite` | Candidato para servicios con memoria y CPU limitadas. | YOLOv8n exportado a ONNX a 640 px y RapidOCR con PP-OCRv4 mobile en ONNX Runtime. Usar las dependencias de `backend/requirements-ultralite.txt`. |

El criterio del taller es inferencia en CPU. La guía también contempla Haar Cascade o Roboflow para detección y PaddleOCR para lectura. Registrar por perfil la procedencia, versión, huella y condiciones de uso de los pesos seleccionados. Obtener los pesos de una fuente aprobada al construir o arrancar el servicio. Cargar solo el detector y el OCR del perfil activo. Ante un perfil desconocido o pesos inválidos, el servicio informa el error de inicio.

Comparar los perfiles con las mismas imágenes de prueba. Medir coincidencia exacta de la matrícula, aciertos de localidad sobre imágenes con leyenda legible, latencia con el modelo cargado, tiempo de arranque en frío y memoria máxima del proceso. Adoptar `full` donde su mejora justifique el costo de procesamiento.

Vercel sirve la interfaz Django y el navegador envía el fotograma directamente a FastAPI mediante HTTPS. En uso local, cada equipo puede apuntar su frontend a su backend y elegir un perfil distinto. En el sitio desplegado, el perfil depende de la configuración y de los recursos del backend de Render. Render Free asigna 512 MB de RAM y 0,1 CPU por servicio web y suspende el servicio tras 15 minutos sin tráfico entrante. La aceptación de ese entorno exige medir el conjunto completo de FastAPI, detector y OCR. Un perfil más exigente puede ejecutarse en un servicio con capacidad suficiente y mantener la misma API para Vercel.

## Padrón interno y privacidad

El padrón asocia la placa confirmada con el nombre y la relación registrados en el parqueadero. Diferenciar propietario declarado, responsable y autorizado según el dato disponible. Consultar por placa normalizada y presentar el resultado como `registrado`, `no registrado` o `registro inactivo`. La coincidencia vincula el vehículo con una ficha interna y se muestra al personal autorizado. Una placa sin coincidencia puede seguir el procedimiento de visitante definido por el parqueadero.

La consulta ciudadana de vehículos del RUNT requiere la identificación del propietario además de la placa. El padrón interno es la fuente de la comparación en AutoVision. La demostración y las pruebas usan datos ficticios y muestras visuales permitidas. El sistema limita los datos del padrón a los necesarios para el control de acceso y valida permisos en el backend para consultar el padrón, registrar movimientos y ver historiales. El uso de datos reales exige una finalidad definida y los permisos de tratamiento aplicables.

Procesar las imágenes durante la solicitud y limitar tamaño, formato y dimensiones antes de inferir. Mantener imágenes, nombres, credenciales y registros reales fuera del repositorio, los ejemplos de Swagger y los registros técnicos. Una interfaz de acceso autenticada restringe la información operativa. CORS limita el origen del navegador y la autorización del usuario se comprueba de forma independiente.

### Consulta opcional de comparendos y multas

El panel puede incluir la acción **Consultar en SIMIT**. Esta abre el portal oficial en una pestaña independiente, mediante un enlace sin números de identificación ni otros datos del padrón. El titular o la persona autorizada ingresa el dato directamente en el portal. El SIMIT admite consultas por documento o por placa. Una consulta por placa puede mostrar comparendos asociados al vehículo y no acredita quién es el infractor. Un comparendo y una multa son estados distintos en esta consulta.

La versión académica usa registros ficticios para demostrar la interfaz. La consulta es informativa e independiente del escaneo, el registro de visitas y la autorización de ingreso. Los resultados permanecen en el portal oficial. Una futura consulta desde AutoVision requiere un medio oficial habilitado para el proyecto, una finalidad autorizada para usar la identificación registrada y controles de acceso, trazabilidad y conservación. El hecho de que el documento ya figure en el padrón no amplía por sí solo las finalidades autorizadas.

## API HTTP

| Método y ruta | Contrato |
| --- | --- |
| `POST /api/v1/parking/scan-plate` | Ruta obligatoria. Recibe un fotograma con `multipart/form-data`. Devuelve `plate`, `vehicle_type` y `confidence`. `bbox` contiene las coordenadas del recorte respecto del fotograma enviado. Los datos opcionales de leyenda y servicio se entregan con su estado de lectura. La confianza de `plate` se refiere al OCR. Documentar aparte las puntuaciones de otras etapas si se exponen. |
| `POST /api/v1/parking/entry` | Ruta obligatoria. Recibe la placa confirmada, la valida y crea la visita con la hora del servidor. Devuelve `201` para un ingreso nuevo y `409` para una placa con visita abierta. |
| `GET /api/v1/parking/active` | Ruta obligatoria. Lista las visitas abiertas con identificador, placa, hora de ingreso y permanencia en segundos. |
| `POST /api/v1/parking/exit` | Extensión de AutoVision. Cierra la visita activa mediante su identificador y devuelve la hora de salida y la duración final. Una repetición sobre la misma visita preserva su hora de salida original. |
| `POST /api/v1/parking/registry/lookup` | Extensión de AutoVision. El operador autenticado consulta el padrón por la placa confirmada. Devuelve estado de registro y, con el permiso correspondiente, el nombre y la relación registrados. |
| `GET /api/v1/parking/usage` | Extensión de AutoVision. Consulta tiempo acumulado y visitas por placa y periodo para un usuario autorizado. |

Conservar un esquema OpenAPI tipado con ejemplos de éxito y error, `summary` y `description`. En la captura, diferenciar imagen inválida, placa no detectada y lectura no concluyente. Si un fotograma tiene varias placas ambiguas, solicitar otra captura. Las respuestas de escaneo no contienen nombres del padrón.

## Datos y métricas

- `vehicle_registry`: placa normalizada única, nombre de la persona registrada, relación con el vehículo, tipo de servicio verificado cuando exista y estado de autorización.
- `parking_visit`: identificador, placa normalizada, fecha y hora de ingreso y de salida, y referencia opcional al padrón. Una placa tiene como máximo una visita abierta. Aplicar esa restricción en el almacenamiento para evitar duplicados simultáneos.
- Almacenar las marcas de tiempo en UTC y mostrarlas en `America/Bogota`. Los intervalos se expresan en segundos y se calculan con las horas del servidor.
- **Permanencia actual** = instante de consulta menos ingreso, para una visita abierta.
- **Duración de una visita cerrada** = salida menos ingreso. Validar que la salida no preceda al ingreso.
- **Uso acumulado en un periodo** = suma de la parte de cada visita cerrada que se solapa con el intervalo `[inicio, fin)`. La permanencia de una visita abierta se informa por separado. Una visita sin solapamiento aporta cero segundos.
- **Ocupación**, si se implementa = visitas activas divididas por la capacidad configurada, multiplicado por 100. Sin una capacidad positiva configurada se muestra solo el número de vehículos activos.
- SQLite permite persistencia local. El despliegue que deba conservar el historial entre reinicios requiere almacenamiento persistente, por ejemplo PostgreSQL en Render. En el plan Free, el sistema de archivos del servicio es efímero.

## Monorepo y responsabilidades

```text
AutoVision/
├── AGENTS.md                   # Guía técnica y criterios de revisión
├── README.md                   # Instalación, integrantes y despliegues
├── CONTRIBUTING.md             # Ramas, PR y criterios de aceptación
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── api/                # Rutas, esquemas y errores API
│   │   ├── vision/             # Detección, OCR y lectura de servicio
│   │   │   └── profiles.py     # Selección de modelos por entorno
│   │   └── parking/            # Padrón, visitas, dominio y almacenamiento
│   └── tests/
├── frontend/
│   ├── requirements.txt
│   ├── manage.py
│   ├── config/                 # Configuración Django y WSGI
│   ├── templates/              # Panel de parqueadero
│   └── static/                 # Cámara, captura y consumo de API
└── .github/
    ├── pull_request_template.md
    └── workflows/              # Verificaciones de integración
```

FastAPI corre con Uvicorn en Render. Django usa plantillas HTML, Bootstrap 5 y JavaScript con `getUserMedia()` y `canvas`, y se despliega en Vercel con WSGI y la configuración que requiera la plataforma. El backend admite explícitamente el origen autorizado de Vercel. Las dependencias de frontend y backend se declaran por separado.

Los proyectos de despliegue apuntan a `frontend/` en Vercel y a `backend/` en Render dentro del mismo repositorio. Vercel admite Django y sus archivos estáticos. Render ejecuta el proceso de FastAPI y expone su comprobación de salud. Después de cargar el perfil, verificar un escaneo desde el sitio desplegado, incluidos el arranque en frío, la latencia con el proceso iniciado y el pico de memoria. La validación web incluye HTTPS, los permisos de cámara y CORS entre los dominios de entrega.

### Base ejecutable del primer hito

El primer commit reúne la estructura funcional mínima y la documentación compartida:

- `backend/`: aplicación FastAPI, `GET /health` con respuesta tipada, Swagger en `/docs`, origen de CORS configurable por entorno, dependencias y configuración de arranque para Render. La selección del perfil se documenta en las variables de ejemplo y se conecta a los modelos en el hito de visión.
- `frontend/`: proyecto Django con `manage.py`, configuración WSGI, página inicial de AutoVision, dependencias, URL del backend configurable y configuración de despliegue para Vercel cuando corresponda.
- Raíz: `README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `.gitignore` y archivos de variables de ejemplo sin secretos. `.github/` contiene la plantilla de PR y los checks iniciales de calidad y pruebas.
- Secuencia del taller: pesos y OCR en `feat(ai-core)`, rutas de parqueadero en `feat(api)` y flujo de cámara en `feat(ui-cam)`.

### Comprobaciones del primer hito

Cada responsable realiza estas comprobaciones al integrar su componente. Las direcciones locales de referencia son `http://127.0.0.1:8000` para FastAPI y `http://127.0.0.1:8001` para Django.

| Comprobación | Cómo probarla | Resultado esperado |
| --- | --- | --- |
| Salud y contrato | Abrir `GET /health`, `/docs` y `/openapi.json` en FastAPI. | HTTP `200`, cuerpo `{"status":"ok"}` en `/health` y método, descripción y ejemplo visibles en Swagger. |
| CORS válido | Configurar el origen exacto de Django y enviar una solicitud con ese valor en `Origin`. | La respuesta contiene `Access-Control-Allow-Origin` con el origen esperado. |
| CORS no autorizado | Repetir con un origen distinto. | La respuesta carece de `Access-Control-Allow-Origin`. |
| Interfaz local | Abrir `/` en Django, comprobar que carga la hoja de estilos y seguir el enlace a Swagger. | La página muestra AutoVision y el enlace llega a la API configurada. |
| Despliegue y revisión | Comprobar las raíces del monorepo, la configuración de entorno y los checks definidos por el equipo en el PR. | Vercel apunta a `frontend/`, Render apunta a `backend/` y la configuración de ejemplo contiene nombres de variables y valores de prueba. |

| Rol de la guía | Responsabilidad en AutoVision |
| --- | --- |
| 1 · Backend y FastAPI | Contrato, estado de visitas, persistencia, Swagger, CORS y Render. |
| 2 · IA y visión | Pesos, detección, recorte, OCR, leyenda inferior y evidencias de clasificación. |
| 3 · Frontend Django | Plantillas, flujos de ingreso, salida y consulta, consumo de API y Vercel. |
| 4 · Cámara y UX | Permisos, vista de cámara, captura, recorte visible, corrección y estados de lectura. |
| 5 · DevOps, QA y documentación | Repositorio, revisiones, CI, pruebas, variables de entorno y evidencia de los cuatro hitos. |

## Hitos y colaboración

| Fecha | Commit hito | Criterio de aceptación |
| --- | --- | --- |
| 1 de diciembre | `feat(setup)` | Django y FastAPI ejecutables, dependencias, guía de trabajo, preparación de despliegues, CORS y comprobación de salud. |
| 2 de diciembre | `feat(ai-core)` | Inferencia verificable en CPU con placas de prueba. El OCR registra matrícula exacta, errores y latencia. La lectura del texto inferior y la estimación de servicio tienen casos claros e indeterminados. |
| 3 de diciembre | `feat(api)` | Tres rutas obligatorias verificadas en Swagger. Contratos tipados, validación, manejo de duplicados y pruebas de tiempos. Las rutas ampliadas respetan el alcance del hito y la disponibilidad del almacenamiento. |
| 4 de diciembre | `feat(ui-cam)` | Captura real, recorte, revisión del texto, confirmación y lista de activos de punta a punta. Los flujos implementados tienen evidencia de ejecución en las URL de entrega. |

Las ramas de trabajo nacen de `develop` y regresan por PR. Los cambios aceptados para cada hito se incorporan a una rama `release/<hito>` basada en `main` y se publican mediante squash con el mensaje de la guía. La inicialización de `main` corresponde al `feat(setup)` real. `main` conserva los cuatro commits de entrega y `develop` conserva los PR y el historial de integración.

La revisión de `main` requiere dos aprobaciones humanas vigentes. La de `develop` requiere una. Ambas requieren PR, conversaciones resueltas, historial lineal y protección contra borrado y cambios forzados. El líder coordina prioridades y validación de cada hito.

## Revisiones y resultados de código

| Control | Uso en el PR |
| --- | --- |
| Revisión humana | Comprueba el alcance del hito y valida el cambio con el contrato y los criterios de aceptación. Deja la aprobación en GitHub cuando procede. |
| Revisión con ChatGPT/Codex | Con la integración habilitada para AutoVision, `@codex review` solicita una revisión en GitHub basada en este archivo. Examinar sus hallazgos como parte de la revisión de código. Las aprobaciones requeridas corresponden al equipo. |
| Resultados automáticos | GitHub Actions publica `quality` para análisis estático con Ruff y `tests` para pruebas del backend y comprobaciones de Django. Registrar los checks como obligatorios en `main` y `develop` después de que GitHub muestre sus primeras ejecuciones. |
| Análisis de seguridad | CodeQL analiza lenguajes compatibles del repositorio. Verificar su primer resultado antes de exigirlo como condición de integración. |
| Evidencia del PR | Incluir el hito, el alcance, los cambios de contrato y los resultados de las pruebas manuales pertinentes. Vincular la ejecución de CI y la revisión de Codex cuando estén disponibles. Usar datos ficticios en capturas y ejemplos. |

## Code Review Rules

Redactar en español los resúmenes, los títulos de los hallazgos, las explicaciones y las sugerencias de las revisiones de Codex. Conservar los nombres de archivos, los identificadores de código y los mensajes de error citados en su forma original.

1. Verificar que un escaneo jamás cree o cierre una visita. Solo la confirmación del operador produce el movimiento. Probar clic repetido, una placa ya activa y una salida repetida.
2. Conservar compatibilidad de las tres rutas del taller y sus ejemplos. Un cambio en el contrato, las clases de vehículo o las decisiones de clasificación requiere revisión conjunta de backend, visión y frontend.
3. Comprobar que las incertidumbres de OCR, municipio, tipo de servicio y clase de vehículo se conservan como tales. Probar recorte, reflejo, desenfoque y placa no detectada. La leyenda `COLOMBIA` no se registra como municipio. El fondo amarillo, por sí solo, no distingue particular de oficial.
4. Verificar fórmulas de tiempo con visitas abiertas, cerradas y que cruzan el inicio o el fin del periodo. Comparar una suma manual contra el reporte. Probar el límite de una visita activa por placa con intentos concurrentes.
5. Revisar que las rutas operativas apliquen permisos de servidor, que los ejemplos usen datos ficticios y que los pesos se carguen fuera de la ruta de escaneo. Vincular cada PR a un hito y documentar las pruebas realizadas.
6. Verificar que el enlace al SIMIT use el dominio oficial, sin datos personales en la URL, y que el estado de una consulta no cambie los permisos ni los movimientos del parqueadero.
7. Verificar que los perfiles de visión mantengan el mismo esquema de escaneo y que cada servicio cargue solo sus modelos configurados. Las comparaciones de rendimiento usan las mismas imágenes de prueba.

## Referencias

- [Taller 4: Python, ML y FastAPI. Proyecto 4](https://app.notion.com/p/Taller-4-Python-ML-Fastapi-3dc77e4d98fb804699e8eef1ea74c38e)
- [Código Nacional de Tránsito, Ley 769 de 2002, artículos 43 a 45](https://www.bogotajuridica.gov.co/sisjur/normas/Norma1.jsp?i=5557)
- [Ministerio de Transporte, concepto sobre tipos de servicio y colores de placa](https://gestiondocumental.mintransporte.gov.co/nuez/2025/407/20254070972631.pdf#page=3)
- [Ficha técnica MT 001 de placa única nacional, publicada por ITBOY](https://www.itboy.gov.co/attachments/article/1274/1274_ANEXO%20TECNICO%20%20CONVOCATROIA%20010%20DE%202011%20PLACAS.pdf#page=1)
- [RUNT, boletín sobre las consultas ciudadanas](https://www.runt.gov.co/sites/default/files/Bolet%C3%ADn%20de%20Prensa%20004%20de%202025.pdf#page=1)
- [SIMIT, consulta oficial de comparendos, multas y acuerdos de pago](https://www.fcm.org.co/simit/#/home-public)
- [Ministerio de Transporte, consultas de tránsito por identificación o placa](https://mintransporte.gov.co/preguntas-frecuentes/113/transito-infracciones-a-las-normas-de-transito/)
- [Ministerio de Transporte, alcance de la consulta del SIMIT por placa](https://mintransporte.gov.co/info/mintransporte/media/anexos/vC7IcvyY.pdf#page=4)
- [Ley 1581 de 2012, principios del tratamiento de datos personales](https://www1.funcionpublica.gov.co/eva/gestornormativo/norma_pdf.php?i=49981#page=2)
- [SIC, autorización para el tratamiento de datos personales](https://sedeelectronica.sic.gov.co/publicaciones/boletin-juridico/concepto/para-el-adecuado-tratamiento-de-los-datos-es-indispensable-la-autorizacion-expresa-previa-e-informada)
- [Ultralytics, variantes de YOLOv8](https://docs.ultralytics.com/models/yolov8)
- [Vercel, soporte y despliegue de Django](https://vercel.com/changelog/zero-configuration-django-support)
- [Render, persistencia y límites de los servicios gratuitos](https://render.com/docs/free)
- [Render, recursos de CPU y memoria de los servicios web](https://render.com/docs/compute-plans#web-service-plans)
- [GitHub, requisitos de revisión y resultados automáticos](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)
- [OpenAI, revisión de pull requests de GitHub con Codex](https://learn.chatgpt.com/docs/third-party/github)
