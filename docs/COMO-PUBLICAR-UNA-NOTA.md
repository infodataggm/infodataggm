# Cómo publicar una nota en InfoDataGGM (sin asistente y sin tocar código)

Esto sirve cuando querés subir una nota vos solo, desde la compu o desde el celular.

## 1. Entrá al formulario

Abrí este link en el navegador (Chrome o Safari; **no** en la app de GitHub):

**https://github.com/infodataggm/infodataggm/issues/new?template=nueva-nota.yml**

Si GitHub te pide iniciar sesión, entrá con la cuenta **infodataggm** (la del diario, la dueña del repositorio). Con otra cuenta no se publica nada: el sistema ignora a cualquiera que no tenga permiso.

Tip: en el celular, guardá ese link como acceso directo en la pantalla de inicio.

## 2. Completá los campos

Los que tienen asterisco (*) son obligatorios.

- **Título** y **Bajada (copete)**: el titular y una o dos frases de resumen.
- **Sección**: elegí de la lista. La nota queda como la **principal** de esa sección, y la anterior pasa a ser una nota chica.
- **Kicker / volanta** (opcional): la etiqueta corta arriba del título. Si no ponés nada, usa el nombre de la sección.
- **Texto de la nota**: separá los párrafos con **una línea en blanco**. Para un subtítulo, empezá la línea con `## `. Para una lista, empezá cada línea con `- `. Para negrita, poné el texto entre `**dobles asteriscos**`.
- **Fuente**: nombre de la fuente y fecha, una por línea. **Sin links.**
- **Foto**: ver el punto siguiente.
- **Epígrafe de la foto**: qué muestra la foto, en una frase.
- **Crédito de la foto**: autor y de dónde sale, con la licencia si la tiene (por ejemplo: `Fernando Martello / Wikimedia Commons (CC BY-SA 4.0)`). Solo usá fotos propias, con permiso, de dominio público o con licencia libre.
- **Publicar en X**: viene en «Sí». Si lo dejás así, la nota se suma a la cola de @infodataggm y sale sola en X. Si no querés que salga en X, elegí «No».

**Links:** en el texto solo se aceptan ggmdata.ar, x.com/GGMDataAR y x.com/infodataggm. Cualquier otro link se borra solo (se avisa en el comentario).

## 3. Cómo subir la foto desde el celular

1. En el cuadro **Foto**, tocá abajo donde dice «Paste, drop, or click to add files» (pegar, soltar o tocar para agregar archivos).
2. Elegí **Fototeca / Galería** (o Sacar foto) y seleccioná la imagen.
3. Cuando termine de subir, aparece un texto largo que empieza con `![`. **No lo borres**: es la foto.

Desde la compu es igual: arrastrá la foto adentro del cuadro.

**Otra opción:** en vez de subir una foto, escribí en ese cuadro el nombre de una que ya está en la [biblioteca de imágenes](https://github.com/infodataggm/infodataggm/blob/main/img/biblioteca.md), por ejemplo `senado.jpg`.

## 4. Enviar

Bajá hasta el final y tocá el botón verde **Submit new issue** (Enviar).

## 5. Qué pasa después

- En 1 o 2 minutos el sistema arma la nota con el mismo diseño de siempre, achica la foto, la pone como principal de su sección y en «Últimos titulares», y la suma al mapa del sitio.
- Cuando termina, **responde en el mismo issue con el link de la nota** y lo cierra. Después el sitio tarda 1 o 2 minutos más en mostrarla (Render la publica solo). La nota ya abre con su link; la portada puede tardar hasta 5 minutos en mostrar el cambio.
- Si pediste X, la nota queda en la cola y sale en el próximo turno libre (hay unos 20 minutos entre publicaciones, y si hay otras notas esperando, sale después de ellas).
- **No toca la tapa** (los destacados y la tapa en imagen).
- Si algo está mal (falta un campo, la foto no se pudo leer), el sistema comenta qué pasó, en castellano, y el issue queda **abierto**. Corregí con **Edit** (los tres puntitos del primer mensaje), guardá, y agregá la etiqueta **publicar** (columna «Labels»). Se intenta de nuevo.

## 6. Cómo corregir una nota ya publicada

La forma más simple: hacé lo de abajo desde la compu, en GitHub.

1. Entrá a https://github.com/infodataggm/infodataggm/tree/main/notas y abrí el archivo de la nota (el nombre es parecido al título; el link está en el comentario del issue).
2. Tocá el lápiz (**Edit this file**), cambiá el texto que haga falta (está entre las etiquetas `<p>` … `</p>`; no borres las etiquetas) y tocá **Commit changes**.
3. En 1 o 2 minutos el cambio está online.

Si el cambio es del título o de la portada, también está en `index.html`; mejor pedírselo al asistente.

## 7. Cómo borrar una nota

Pedíselo al asistente, porque la nota queda en varios lugares a la vez (el archivo de la nota, la portada, «Últimos titulares», el mapa del sitio, la foto y la cola de X) y hay que sacarla de todos. Decile el título; él deshace el commit **«Nota manual: …»** que la publicó y todo vuelve a como estaba.

Si ya salió en X, el post hay que borrarlo a mano desde X.

**Si todavía no se publicó** (el issue sigue abierto con un ❌), no hay nada que borrar: cerrá el issue con **Close issue** y listo.

Ojo: si borrás solo el archivo de la nota desde GitHub, la portada queda con un link roto. No lo hagas así.

## Si algo no anda

- El issue sigue abierto con un comentario rojo ❌: leé el motivo, corregí y agregá la etiqueta **publicar**.
- No pasó nada en 5 minutos: entrá a la pestaña **Actions** del repositorio y mirá si la corrida «Publicar nota» falló.
- Las notas que se cargan así no tienen links externos ni imágenes de agencias: respetan las reglas de siempre de InfoDataGGM.
