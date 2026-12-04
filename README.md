# AutoVision

Proyecto 4 del Taller de Python, ML y FastAPI. AutoVision es un lector automático de placas vehiculares para parqueaderos.

## API del parqueadero

La API de demostración está desplegada en Render. Swagger describe la carga de
fotogramas, la confirmación del ingreso y la consulta de visitas activas.

- [Swagger de AutoVision](https://autovision-lite-test.onrender.com/docs)
- [Comprobación de salud](https://autovision-lite-test.onrender.com/health)
- [Contrato OpenAPI](https://autovision-lite-test.onrender.com/openapi.json)

El perfil de despliegue es `ultralite`, con YOLOv8n en ONNX Runtime y RapidOCR
en CPU. El Blueprint instala sus dependencias y verifica la huella del detector
publicado en la [prerelease ultralite-onnx-v1](https://github.com/Yojemr/AutoVision/releases/tag/ultralite-onnx-v1).
En Swagger, usa **Authorize** con el token de operador para escanear, registrar
ingresos o salidas y consultar visitas activas. El reporte de uso requiere el
token de administrador.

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
| `backend/app/api/` | Contrato HTTP y esquemas de FastAPI. API desplegada en Render. |
| `backend/app/vision/` | Detección, recorte, OCR y perfiles de inferencia en CPU. |
| `backend/app/parking/` | Padrón, ingresos, salidas y tiempos de permanencia. |
| `frontend/` | Interfaz Django, recursos estáticos y captura desde el navegador. Despliegue previsto en Vercel. |
| `backend/tests/` y `frontend/tests/` | Pruebas de cada componente. |
| `.github/` | Plantilla de PR y carpeta para las verificaciones de integración. |

El [plan técnico](AGENTS.md) reúne el alcance, los requisitos del taller, los roles del equipo y cómo validar cada entrega. El [flujo de contribución](CONTRIBUTING.md) describe las ramas, las revisiones y los mensajes de los cuatro commits hito.

## Referencia

- [Guía del Taller 4 en Notion](https://app.notion.com/p/Taller-4-Python-ML-Fastapi-3dc77e4d98fb804699e8eef1ea74c38e)
