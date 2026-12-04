# Despliegue del frontend en Vercel

Configura el proyecto de Vercel con la raíz (`Root Directory`) en `frontend/`. Declara estas variables en **Settings → Environment Variables** para cada ambiente que uses; Vercel no carga automáticamente archivos `.env` del repositorio.

| Variable | Ejemplo de producción | Uso |
| --- | --- | --- |
| `AUTOVISION_API_URL` | `https://tu-api.onrender.com` | URL HTTPS del backend FastAPI, sin `/` al final. |
| `DJANGO_SECRET_KEY` | Valor aleatorio largo y privado | Secreto de Django. Genera uno nuevo y guárdalo como variable secreta en Vercel; nunca uses la clave local ni la subas al repositorio. |
| `DJANGO_DEBUG` | `false` | Desactiva el modo de depuración en producción. |
| `DJANGO_ALLOWED_HOSTS` | `autovision.vercel.app,tu-dominio.example` | Lista separada por comas de los dominios que sirven Django. Añade el dominio de producción y cualquier dominio propio que utilices. No uses `*`. |

En Vercel, añade las variables a `Production` y, cuando corresponda, a `Preview` y `Development`. Para previews con dominios dinámicos, revisa el dominio exacto asignado por Vercel y configúralo explícitamente; Django rechaza hosts que no estén en `DJANGO_ALLOWED_HOSTS`.

El backend debe permitir por CORS el origen HTTPS del frontend. Esa lista se configura en el servicio backend y es independiente de `DJANGO_ALLOWED_HOSTS`; este documento solo prepara Django y no cambia la configuración de FastAPI.

Para desarrollo local, `frontend/.env.example` muestra valores de referencia. La clave de ese ejemplo es solo ilustrativa: crea una clave privada para cualquier despliegue real.

La capacidad del parqueadero y el umbral de alertas que se configuran en la interfaz se guardan en `localStorage` de ese navegador. No se sincronizan con otros equipos ni modifican la configuración del backend.
