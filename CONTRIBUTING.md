# Contribuir a AutoVision

Consulta el alcance del Proyecto 4, los roles y las reglas de revisión en [AGENTS.md](AGENTS.md). Las instrucciones para comprobar el proyecto están en el [README](README.md).

## Ramas y revisión

1. Parte de `develop` y crea una rama corta, por ejemplo `feat/recorte-placa`, `fix/validacion-origen` o `docs/contrato-api`.
2. Abre un PR hacia `develop`. Indica el hito, el cambio introducido, las pruebas realizadas y las implicaciones para el contrato entre servicios.
3. Revisa la ejecución de `quality` y `tests` cuando estén disponibles. Adjunta evidencia reproducible con imágenes y datos ficticios. Puedes solicitar una revisión adicional con `@codex review`.
4. Atiende los comentarios del PR. La política de `develop` exige una aprobación humana y la de `main` exige dos. Las conversaciones se resuelven antes de integrar.
5. Usa **Squash and merge** al cerrar el PR. El líder coordina los PR de entrega y mantiene en `main` los cuatro commits hito.

## Publicar un hito

La base de `main` es el commit inicial `feat(setup)`. Para cada hito siguiente, el líder prepara una rama `release/<hito>` desde `main` con los cambios aprobados para esa entrega, abre un PR a `main` y utiliza como título el mensaje del taller.

| Fecha | Mensaje del hito |
| --- | --- |
| 1 de diciembre | `feat(setup): estructura base del proyecto django y fastapi con configuracion de despliegue` |
| 2 de diciembre | `feat(ai-core): integracion de modelo preentrenado y logica de procesamiento de imagen` |
| 3 de diciembre | `feat(api): implementacion de endpoints rest y documentacion detallada en swagger` |
| 4 de diciembre | `feat(ui-cam): interfaz grafica en django con captura de camara web y consumo de api` |
