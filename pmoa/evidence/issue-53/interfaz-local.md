# JARVIS v0.2 · Evidencia de interfaz local

La portada estática sirve cuatro secciones para redactar instrucciones, consultar dónde tomar decisiones, abrir los avances y conocer el bloqueo del backend privado. La copia al portapapeles requiere una acción explícita. ChatGPT y GitHub se abren desde enlaces normales, sin texto de la instrucción en la URL. El navegador descarta el borrador al recargar.

## Comprobaciones

- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s pmoa/tests -p test_jarvis_static.py -v` pasó las tres pruebas.
- `node --check jarvis/app.js` pasó.
- Chromium bajo Playwright sirvió la subruta `/jarvis/` localmente. En escritorio de 1440 px, Android Pixel 7 emulado y Android compacto de 320 px, confirmó las cuatro secciones, ausencia de desbordamiento horizontal, botón de copia de 48 px, escritura al portapapeles, selección manual al denegar la copia y reinicio del campo tras recargar.
- La edición y la copia solo generaron solicitudes para los tres archivos locales de la portada. La consola quedó libre de errores.
- Con JavaScript desactivado, el enlace a ChatGPT siguió visible y el campo permaneció desactivado.
- Este registro cubre la interfaz local. La comprobación de producción requiere evidencia posterior de la publicación aislada.

## SHA-256 del contenido comprobado

```text
134f4396c4d0bb75f7bc0453c65e9771dd92db90ce78efd24ab1f0d0afebe5eb  jarvis/index.html
a7f9165fbbdaffeae4cfa9ea379b1134b02be8dfdfe77b8947cd1e4b676d7a1f  jarvis/styles.css
be569608ab56125697daa061548e8c63f8031126cae81343fd6cb57d27c1e695  jarvis/app.js
```
