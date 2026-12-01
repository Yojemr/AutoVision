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

## Referencia

- [Guía del Taller 4 en Notion](https://app.notion.com/p/Taller-4-Python-ML-Fastapi-3dc77e4d98fb804699e8eef1ea74c38e)
