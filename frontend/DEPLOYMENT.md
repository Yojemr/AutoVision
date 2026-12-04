# Despliegue del frontend en Vercel

Importa `Yojemr/AutoVision` en Vercel con `main` como rama de producción, `frontend/` como raíz y **Django** como preset. Conserva las opciones predeterminadas de compilación e instalación. Vercel utiliza `manage.py`, la aplicación WSGI y la configuración de archivos estáticos de Django.

Declara estas variables en **Settings → Environment Variables** para el ambiente correspondiente.

| Variable | Ejemplo de producción | Uso |
| --- | --- | --- |
| `AUTOVISION_API_URL` | `https://autovision-lite-test.onrender.com` | URL HTTPS del backend FastAPI, sin `/` al final. |
| `DJANGO_SECRET_KEY` | Valor aleatorio largo y privado | Secreto de Django. Genera uno nuevo y guárdalo como variable secreta en Vercel; nunca uses la clave local ni la subas al repositorio. |
| `DJANGO_DEBUG` | `false` | Desactiva el modo de depuración en producción. |
| `DJANGO_ALLOWED_HOSTS` | `autovision.vercel.app,tu-dominio.example` | Lista separada por comas de los dominios que sirven Django. Añade el dominio de producción y cualquier dominio propio que utilices. No uses `*`. |

En Vercel, añade las variables a `Production` y, cuando corresponda, a `Preview` y `Development`. Para previews con dominios dinámicos, revisa el dominio exacto asignado por Vercel y configúralo explícitamente; Django rechaza hosts que no estén en `DJANGO_ALLOWED_HOSTS`.

En **Settings → Domains**, comprueba el dominio asignado. En Render, agrega su origen completo (por ejemplo, `https://autovision.vercel.app`) a `AUTOVISION_CORS_ORIGINS`, separado por comas si hay más orígenes autorizados. Django usa solo el nombre de dominio, mientras que CORS requiere el esquema `https://` y el dominio.

Abre el sitio por HTTPS. Comprueba que carguen los estilos, activa la cámara y captura una placa ficticia. Ingresa un token de operador cuando la interfaz lo solicite. Revisa el resultado, confirma un ingreso y verifica la visita en **Movimientos**. Los tokens de la API se configuran en Render y se ingresan en la interfaz durante la sesión.

En local, Django lee las variables de entorno del proceso. [`.env.example`](.env.example) contiene valores de referencia. Para cambiar la URL de la API, utiliza `export AUTOVISION_API_URL=http://127.0.0.1:8000` en Bash o `$env:AUTOVISION_API_URL = "http://127.0.0.1:8000"` en PowerShell antes de ejecutar `manage.py`. Usa un secreto propio para cualquier despliegue real.

La capacidad del parqueadero y el umbral de alertas que se configuran en la interfaz se guardan en `localStorage` de ese navegador. No se sincronizan con otros equipos ni modifican la configuración del backend.
