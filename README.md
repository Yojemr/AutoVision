# AutoVision

Lector automático de placas vehiculares y sistema de control de parqueaderos. Proyecto 4 del Taller de Python, ML y FastAPI del programa ADSO del SENA.

[Swagger de la API](https://autovision-lite-test.onrender.com/docs) · [Salud de la API](https://autovision-lite-test.onrender.com/health) · [OpenAPI](https://autovision-lite-test.onrender.com/openapi.json) · [Despliegue web en Vercel](frontend/DEPLOYMENT.md)

## Funciones

- Vista de cámara en vivo, escaneo por captura manual y carga de imágenes JPEG, PNG y WebP.
- Detección y recorte de la placa, OCR y revisión humana. Si no hay lectura automática, se muestra la imagen enviada para que el operador pueda escribir la matrícula.
- Lectura de la leyenda inferior y estimación visual del servicio cuando hay evidencia suficiente.
- Registro de ingresos y salidas, vehículos activos, tiempo de permanencia y reporte de uso acumulado.
- Consulta contra el padrón del parqueadero. El operador ve el estado del registro y el administrador puede acceder al nombre y la relación registrados.
- Acceso al portal oficial de SIMIT desde la interfaz. La consulta de comparendos se hace en ese portal.

Escanear una placa solo prepara la lectura. El operador debe corregir o confirmar la matrícula y pulsar **Confirmar ingreso** para registrar la visita.

## Arquitectura

```mermaid
flowchart LR
    Django["Django en Vercel"] -->|"HTML, CSS y JavaScript"| Browser["Navegador y cámara"]
    Browser -->|"HTTPS, JSON o imagen"| API["FastAPI en Render"]
    API --> Vision["YOLOv8 y OCR en CPU"]
    API --> Database["SQLAlchemy · SQLite o PostgreSQL"]
```

Django sirve las páginas y recursos estáticos. El navegador llama directamente a FastAPI, que valida las solicitudes con Pydantic, publica el contrato con OpenAPI y guarda el estado del parqueadero mediante SQLAlchemy.

## Perfiles de inferencia

| Perfil | Detector a 640 px | OCR | Entorno |
| --- | --- | --- | --- |
| `ultralite` | YOLOv8n con ONNX Runtime | RapidOCR con PP-OCRv4 mobile | Demo en Render y equipos con pocos recursos |
| `lite` | YOLOv8n con PyTorch | EasyOCR | Local en CPU |
| `full` | YOLOv8m con PyTorch | PaddleOCR | Local en CPU con mayor capacidad |

`AUTOVISION_MODEL_PROFILE` selecciona el perfil en el backend. El [README de visión](backend/app/vision/README.md) documenta los pesos, motores, parámetros y evaluaciones.

## Instalación local

Usa Git y Python 3.12, la versión de GitHub Actions. La [evaluación de visión](backend/app/vision/evidence/evaluacion-ultralite.md) se hizo con Python 3.12.16. El script opcional `dev.sh` usa Bash, `ss`, `nohup` y `curl` en Linux.

```bash
git clone https://github.com/Yojemr/AutoVision.git
cd AutoVision
```

### 1. Backend

En una terminal, desde la raíz:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ultralite.txt
cp .env.example .env
```

En `backend/.env`, configura el [detector publicado](https://github.com/Yojemr/AutoVision/releases/tag/ultralite-onnx-v1) con su huella:

```dotenv
AUTOVISION_MODEL_PROFILE=ultralite
AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD=true
AUTOVISION_WEIGHTS_ULTRALITE_URL=https://github.com/Yojemr/AutoVision/releases/download/ultralite-onnx-v1/yolov8n-license-plate-de-640.onnx
AUTOVISION_WEIGHTS_ULTRALITE_SHA256=e7edf1cdcf103610fd31bd17c8e7cee7db454ca64d3415580442f5d3c3dc4c11
```

La aplicación verifica las huellas del detector y de los modelos de OCR. Para `lite` o `full`, utiliza un entorno aparte e instala `requirements.txt` con las [dependencias del perfil](backend/app/vision/README.md#selección-del-motor-de-ocr).

Para probar solo el flujo de visitas sin descargar modelos, usa `AUTOVISION_LOAD_MODELS=false`. El escaneo automático requiere los modelos cargados.

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

En PowerShell, sustituye la creación y activación del entorno por `python -m venv .venv` con Python 3.12 y `.\.venv\Scripts\Activate.ps1`. Copia el ejemplo con `Copy-Item .env.example .env`. También puedes usar `.\.venv\Scripts\python.exe` en lugar de activar el entorno.

### 2. Frontend

En otra terminal, desde la raíz:

```bash
cd frontend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py runserver 127.0.0.1:8001
```

Abre [AutoVision local](http://127.0.0.1:8001/) y [Swagger local](http://127.0.0.1:8000/docs). Django usa `http://127.0.0.1:8000` como valor local predeterminado de `AUTOVISION_API_URL`. Para cambiarlo, exporta la variable antes de arrancar. En PowerShell usa `$env:AUTOVISION_API_URL = "http://127.0.0.1:8000"`. Django lee el entorno del proceso. El archivo [`frontend/.env.example`](frontend/.env.example) lista valores de referencia.

En Linux, una vez creados ambos entornos, puedes usar `./dev.sh start` desde la raíz. También están disponibles `status`, `logs`, `stop` y `restart`.

### Variables principales

| Variable | Servicio | Uso |
| --- | --- | --- |
| `AUTOVISION_API_URL` | Django | URL base de FastAPI. |
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS` | Django | Secreto, depuración y dominios autorizados. |
| `AUTOVISION_CORS_ORIGINS` | FastAPI | Orígenes del frontend, con esquema y separados por comas. |
| `AUTOVISION_DATABASE_URL`, `AUTOVISION_SEED_DEMO` | FastAPI | Conexión de la base y carga opcional del padrón ficticio. |
| `AUTOVISION_AUTH_ENABLED`, `AUTOVISION_OPERATOR_TOKEN`, `AUTOVISION_ADMIN_TOKEN` | FastAPI | Control de acceso y credenciales por rol. |
| `AUTOVISION_MODEL_PROFILE`, `AUTOVISION_LOAD_MODELS`, `AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD` | FastAPI | Selección y carga de los modelos. |

## API

| Método | Ruta | Permiso con autenticación activa |
| --- | --- | --- |
| GET | `/health` | Público |
| POST | `/api/v1/parking/scan-plate` | Operador |
| POST | `/api/v1/parking/entry` | Operador |
| GET | `/api/v1/parking/active` | Operador |
| POST | `/api/v1/parking/exit` | Operador |
| POST | `/api/v1/parking/registry/lookup` | Operador, con datos personales reservados al administrador |
| GET | `/api/v1/parking/usage` | Administrador |

El administrador también puede ejecutar las operaciones del operador. En [Swagger](https://autovision-lite-test.onrender.com/docs), usa **Authorize** para ingresar el token del rol. El escaneo recibe un archivo en el campo multipart `file`. Los esquemas, errores y ejemplos se consultan en Swagger.

## Despliegue

| Servicio | Raíz | Configuración |
| --- | --- | --- |
| FastAPI en Render | `backend/` | Para la demo en CPU se instala `requirements-ultralite.txt` y se inicia con `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. La ruta de salud es `/health`. |
| Django en Vercel | `frontend/` | La rama de producción es `main`. El [procedimiento de Vercel](frontend/DEPLOYMENT.md) detalla el preset, las variables y la prueba de cámara. |

En Render, configura el perfil, la URL y la huella del detector y los orígenes CORS según [`backend/.env.example`](backend/.env.example). El [Blueprint](render.yaml) define un servicio con el perfil `lite` y una base PostgreSQL. La demo enlazada arriba usa un servicio configurado por separado con `ultralite`. Para conservar el historial entre reinicios del servicio, usa PostgreSQL en lugar de SQLite en el disco efímero del plan Free.

## Pruebas y evaluación

Desde la raíz, en el entorno del backend:

```bash
python -m pip install pytest httpx ruff "Django>=5.2,<5.3"
python -m ruff check --isolated --no-cache backend frontend .github/ci
python -m pytest -ra --import-mode=importlib .github/ci backend/tests frontend/tests
```

GitHub Actions ejecuta las pruebas en Ubuntu y Windows. Para validar el flujo web con modelos cargados, captura una placa ficticia, revisa el recorte, confirma un ingreso y comprueba que aparece en **Movimientos**. Luego registra la salida.

En seis recortes sintéticos de [la evaluación local](backend/app/vision/evidence/evaluacion-ultralite.md), el OCR de `ultralite` acertó 6/6 matrículas y promedió 162 ms por recorte. `lite` acertó 5/6 y promedió 1940 ms en la misma muestra. El pico local adicional del proceso para una imagen de 4000 × 4000 px fue de 321,37 MiB. Estas cifras corresponden al equipo y las muestras documentadas.

## Seguridad y límites

- La cámara requiere permisos del navegador y HTTPS fuera de localhost. El análisis se realiza por captura.
- Usa datos ficticios o autorizados en demostraciones. El padrón es interno y la estimación visual de servicio no sustituye un registro oficial.
- En producción, activa la autenticación de la API, limita CORS al origen de Vercel y usa `DJANGO_DEBUG=false`. Con la autenticación desactivada, las solicitudes tienen permisos de administrador y se reservan para desarrollo local.
- La interfaz de demostración conserva el token durante la sesión de la pestaña. Los secretos reales se configuran fuera del repositorio.
- La capacidad y el umbral de alertas de ocupación se guardan por navegador. La matrícula, el municipio y el servicio pueden requerir revisión humana según la imagen.

## Estructura del repositorio

| Ruta | Contenido |
| --- | --- |
| `backend/app/main.py`, `backend/app/api/` | Arranque, rutas HTTP y esquemas. |
| `backend/app/parking/`, `backend/app/vision/` | Persistencia y reglas del parqueadero, inferencia y evaluación. |
| `backend/requirements*.txt`, `backend/.env.example`, `render.yaml` | Dependencias y configuración de ejemplo del backend. |
| `frontend/manage.py`, `frontend/config/`, `frontend/parking/` | Aplicación Django, vistas y configuración WSGI. |
| `frontend/templates/`, `frontend/static/`, `frontend/DEPLOYMENT.md` | Interfaz y despliegue web. |
| `backend/tests/`, `frontend/tests/`, `.github/` | Pruebas y automatización de GitHub. |

## Integrantes

| Integrante | GitHub |
| --- | --- |
| Juan Esteban Maya Rodríguez | [Yojemr](https://github.com/Yojemr) |
| Carlos Arturo Narváez Zambrano | [22CarlosNarvaez](https://github.com/22CarlosNarvaez) |
| John David Díaz Correa | [johndaviddiax-ai](https://github.com/johndaviddiax-ai) |
| Kevin Alejandro Osorio Parra | [kevin28052018y-afk](https://github.com/kevin28052018y-afk) |
| Joan Stiven Rios Valderrama | [joanstvn](https://github.com/joanstvn) |

## Contribución y referencias

- [Plan técnico y roles](AGENTS.md) y [flujo de contribución](CONTRIBUTING.md).
- [Guía del Taller 4 en Notion](https://app.notion.com/p/Taller-4-Python-ML-Fastapi-3dc77e4d98fb804699e8eef1ea74c38e).
- [Procedencia y licencias de los modelos](backend/app/vision/weights.py), [fuentes de las imágenes de evaluación](backend/app/vision/evidence/evaluacion-ultralite.md#fuentes-de-los-fotogramas) y [licencia de DM Sans](frontend/static/parking/fonts/OFL.txt). Cada recurso conserva sus condiciones. El repositorio carece de una licencia general.
