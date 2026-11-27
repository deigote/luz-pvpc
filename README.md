# Luz.

PVPC de un vistazo: fondo blanco, 24 horas en una cuadrícula, hoy y mañana. Sin anuncios, cookies, analítica ni dependencias JavaScript. Fuente DM Sans incluida con su licencia OFL.

Precios oficiales de Red Eléctrica, serie PCB para Península, en céntimos/kWh y **sin impuestos**. Los colores comparan el mínimo y el máximo del día, no los periodos punta/llano/valle. Las horas usan Europe/Madrid. Contempla días de 23 y 25 horas; la hora repetida se distingue con A/B.

## Desarrollo

```sh
python3 scripts/update.py
python3 -m unittest discover -s tests
python3 -m http.server 8000 --directory web
```

## GitHub Pages

Publicar este directorio como repositorio público con rama `main` y seleccionar **Settings → Pages → Source → GitHub Actions**. Ejecutar el workflow «Actualizar PVPC y publicar» si no arranca con el primer push.

Actions consulta ESIOS cada hora, en el minuto 23, guarda los JSON modificados en `web/datos/` mediante commits y publica `web/`. Sin secretos ni token de ESIOS. `GITHUB_TOKEN` usa los permisos del workflow. La publicación ocurre en el mismo workflow para que los commits automáticos no necesiten disparar otro.

Conserva los datos anteriores ante errores y marca la ejecución como fallida después de publicar. La web avisa cuando está mostrando datos de otra fecha. Mañana no se muestra hasta que está disponible. Los horarios de Actions pueden retrasarse; no hay garantía de actualización al minuto.

Fuente y explicación oficial: https://www.ree.es/es/operacion/sistema-electrico/pvpc

Datos: https://www.esios.ree.es/
