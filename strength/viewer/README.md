# Visor 3D de ejercicios (MANADA · Fuerza WOLFPACK Donde Sea)

Página única con el programa del mes y un visor 3D por ejercicio: Wolfie (avatar de WOLFPACK)
ejecuta cada movimiento en un parque, con vistas (frente, lado, atrás, 3/4, agarre), mapa de
músculos sobre el propio modelo y ficha del material (bandas, mini banda, cauchos, colchoneta).

## Cómo está hecho
- **Modelo:** Wolfie generado en Artlist (Tripo H3.1, imagen en pose T hecha con la hoja oficial del
  personaje) y con esqueleto profesional de Mixamo (auto-rigger, 65 huesos).
- **Motor de poses** (`src/anim3d.js`): cada ejercicio se define con poses clave (ángulos e IK de pies y
  manos). El motor orienta los huesos de Mixamo con:
  - planos de flexión para rodillas y codos, y palma para muñecas;
  - límites anatómicos de tobillo y muñeca; pie plano si apoya; dedos doblados hacia el empeine si el
    talón está arriba;
  - manos planas cuando apoyan en el piso; cuello que se extiende si la cara va a tocar el piso;
  - regla de piso: se mide la piel real y nada queda por debajo del suelo (sube el pie que se hunde o la cadera).
- **Captura de movimiento real:** la flexión de brazos usa el clip "Push Up" de Mixamo.
- **Datos** (`src/data.json`): programa, sesiones y biblioteca generados desde `strength/library`.

## Armar la página
```
python strength/viewer/build.py            # usa ~/WOLFPACK-DEV/wolfie-3d-assets
python strength/viewer/build.py --assets /ruta/a/wolfie-3d-assets
```
Sale `strength/viewer/dist/index.html` (no se versiona).

## Archivos de Wolfie (fuera del repo)
Este repo es público, así que el modelo y los clips **no se suben aquí** (licencia de Mixamo y activo de marca).
Viven en `~/WOLFPACK-DEV/wolfie-3d-assets/`:
- `wolfie_mixamo_skin.fbx` — Wolfie con esqueleto (descargado de la cuenta de Mixamo, FBX 7.4).
- `wolfie_tex.jpg`, `wolfie_normal.jpg` — textura y relieve.
- `clips/*.fbx` — movimientos de Mixamo sin piel (push_up se usa hoy; el resto queda disponible).
- `fuente/` — imagen en pose T y modelo original de Artlist, y el zip subido a Mixamo.
Si se pierden, el personaje sigue guardado en la cuenta de Mixamo ("wolfie_T_mixamo").
