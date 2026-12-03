# Luz.

PVPC de un vistazo: fondo blanco, 24 horas en una cuadrícula, hoy y mañana. Sin anuncios, cookies, analítica ni dependencias JavaScript. Fuente DM Sans incluida con su licencia OFL.

Precios oficiales de Red Eléctrica, serie PCB para Península, en céntimos/kWh y **sin impuestos**. Los colores comparan el mínimo y el máximo del día, no los periodos punta/llano/valle. Las horas usan Europe/Madrid. Contempla días de 23 y 25 horas; la hora repetida se distingue con A/B.

El punto de la cabecera comparte el color del precio mostrado. Una moneda marca las tres horas más baratas (en empates, primero las anteriores); añade un destello al mínimo si está al menos 2 cts/kWh y un 20 % por debajo de la siguiente hora más barata. «Mañana» se muestra con borde discontinuo y sin activación hasta que haya datos. La pestaña visible consulta los JSON cada cinco minutos y al volver a ella, sin recargar la página; esto detecta publicaciones de Pages, no consulta directamente ESIOS.

## Desarrollo

```sh
python3 scripts/update.py
python3 -m unittest discover -s tests
python3 -m http.server 8000 --directory web
```

## GitHub Pages

Publicar este directorio como repositorio público con rama `main` y seleccionar **Settings → Pages → Source → GitHub Actions**. Ejecutar el workflow «Actualizar PVPC y publicar» si no arranca con el primer push.

Actions consulta ESIOS cada media hora, en los minutos 13 y 43, guarda los JSON modificados en `web/datos/` mediante commits y publica `web/`. Sin secretos ni token de ESIOS. `GITHUB_TOKEN` usa los permisos del workflow. La publicación ocurre en el mismo workflow para que los commits automáticos no necesiten disparar otro.

La descarga reintenta tres veces los fallos transitorios. Conserva los datos anteriores ante errores y marca la ejecución como fallida después de publicar. A partir de las 22:00 de Madrid, la ausencia de precios de mañana también se considera un fallo; antes de esa hora, no publicados aún es un estado normal. Los datos mal formados nunca se confunden con datos aún no publicados.

Los horarios de Actions pueden retrasarse o no ejecutarse. Si falta el JSON de una fecha en Pages, el navegador consulta directamente el archivo oficial de ESIOS (CORS público, sin claves) y valida fecha, orden, número de horas y precios antes de mostrarlo. Este respaldo permite consultar hoy y mañana incluso sin una nueva publicación de Pages; no escribe al repositorio. Usa un tiempo máximo de espera de 12 segundos por petición y no comparte credenciales. Si también falla la fuente oficial, la web avisa antes de mostrar la última fecha disponible. Vuelve a comprobar al recuperar conexión, volver de la caché del navegador y cada cinco minutos mientras esté visible.

El pie muestra **la fecha a la que corresponden los precios**, no la fecha de descarga (que puede ser el día anterior). El momento de descarga queda en el título del texto.

## Respaldo desde el Mac con OrbStack

Un LaunchAgent del usuario (`com.deigote.luz-pvpc-watchdog`) ejecuta cada 15 minutos un contenedor efímero. Comprueba los JSON públicos de hoy y, desde las 22:00 de Madrid, los de mañana; valida fecha, intervalos y precios. Si faltan datos, dispara `pages.yml` mediante la API de GitHub. Evita disparos mientras hay una ejecución en marcha y limita los nuevos intentos a uno cada 30 minutos. En la siguiente comprobación verifica de nuevo los datos publicados.

La credencial se obtiene de la sesión de GitHub CLI en el llavero del Mac y se transmite por stdin: no se almacena en la imagen, archivos, estado ni variables de entorno de Docker. El estado sin secretos se guarda en el volumen `luz-pvpc-watchdog-state`. El contenedor no publica puertos, termina tras la comprobación y se elimina automáticamente.

Instalar o actualizar en un Mac con OrbStack, `docker` y `gh` autenticado:

```sh
docker --context orbstack build -f docker/watchdog.Dockerfile -t luz-pvpc-watchdog:local .
python3 scripts/install_watchdog_macos.py
```

El agente se carga al iniciar la sesión del usuario y utiliza OrbStack cuando está disponible. Si el Mac está apagado o OrbStack no está arrancado, este respaldo no puede ejecutarse; GitHub Actions y el respaldo del navegador siguen funcionando. No modifica la configuración de reposo ni el arranque de OrbStack.

Estado y registro en este Mac:

```sh
launchctl print gui/$(id -u)/com.deigote.luz-pvpc-watchdog
tail -20 ~/Library/Logs/LuzPVPC/watchdog.log
tail -20 ~/Library/Logs/LuzPVPC/watchdog.err.log
```

Los archivos de instalación están en `~/Library/LaunchAgents/com.deigote.luz-pvpc-watchdog.plist` y `~/Library/Application Support/LuzPVPC/run-watchdog.sh`. Los logs solo registran cambios de estado y errores. Para desactivarlo:

```sh
launchctl bootout gui/$(id -u)/com.deigote.luz-pvpc-watchdog
```

Para quitarlo también del inicio de sesión, eliminar después el plist del agente. No es necesario borrar la imagen ni el volumen para detenerlo.

Fuente y explicación oficial: https://www.ree.es/es/operacion/sistema-electrico/pvpc

Datos: https://www.esios.ree.es/
