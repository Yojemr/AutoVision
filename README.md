# AutoVision

Proyecto 4 del Taller de Python, ML y FastAPI. AutoVision es un lector automático de placas vehiculares para parqueaderos.

## Estructura del monorepo

```text
AutoVision/
├── AGENTS.md
├── CONTRIBUTING.md
├── README.md
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── parking/
│   │   └── vision/
│   └── tests/
├── frontend/
│   ├── config/
│   ├── static/
│   ├── templates/
│   └── tests/
└── .github/
    ├── pull_request_template.md
    └── workflows/
```

| Directorio | Responsabilidad |
| --- | --- |
| `backend/app/api/` | Contrato HTTP y esquemas de FastAPI. Despliegue previsto en Render. |
| `backend/app/vision/` | Detección, recorte, OCR y perfiles de inferencia en CPU. |
| `backend/app/parking/` | Padrón, ingresos, salidas y tiempos de permanencia. |
| `frontend/` | Interfaz Django, recursos estáticos y captura desde el navegador. Despliegue previsto en Vercel. |
| `backend/tests/` y `frontend/tests/` | Pruebas de cada componente. |
| `.github/` | Plantilla de PR y carpeta para las verificaciones de integración. |

El [plan técnico](AGENTS.md) reúne el alcance, los requisitos del taller, los roles del equipo y cómo validar cada entrega. El [flujo de contribución](CONTRIBUTING.md) describe las ramas, las revisiones y los mensajes de los cuatro commits hito.

## Ejecutar el frontend localmente

```bash
cd frontend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
AUTOVISION_API_URL=http://127.0.0.1:8000 python manage.py runserver 127.0.0.1:8001
```

Abre `http://127.0.0.1:8001/`. El frontend consume la API FastAPI en `AUTOVISION_API_URL`; el backend debe estar disponible en esa dirección. Para Vercel, configura `AUTOVISION_API_URL` con la URL HTTPS del backend y define `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` y `DJANGO_DEBUG=false` como variables de entorno del proyecto.

Consulta [`frontend/DEPLOYMENT.md`](frontend/DEPLOYMENT.md) para ver los valores requeridos y la configuración de variables de entorno en Vercel. `frontend/.env.example` contiene únicamente valores de referencia para el desarrollo local.

## Referencia

- [Guía del Taller 4 en Notion](https://app.notion.com/p/Taller-4-Python-ML-Fastapi-3dc77e4d98fb804699e8eef1ea74c38e)
