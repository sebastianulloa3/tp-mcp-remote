# Pendientes de animación del visor 3D · PENDING_REVIEW

Reportados por el CEO el 2026-12-09 con capturas. Encargo listo para una sesión dedicada (por ejemplo, Wolfie Studio).

## Errores reportados
1. **Bicho muerto (`WP-CORE-005`)**, boca arriba: la cola aparece como un bulto grande entre las piernas y delante de la cadera; la mano del brazo estirado queda con los dedos en garra; la cabeza se va muy hacia atrás. Corregir: cola apoyada atrás o entre las piernas sin bulto, mano abierta y relajada, nuca neutra mirando al techo.
2. **Press Pallof (`WP-CORE-008`)**, vista de frente: los antebrazos se cruzan en X delante del pecho y se atraviesan; no se lee que las manos sostienen juntas la banda. Corregir: manos juntas en la manija a la altura del esternón, codos naturales, sin interpenetración; al empujar, brazos estirados con las manos juntas y la banda saliendo de ellas hacia el anclaje.
3. **Flexor de cadera en media rodilla (`WP-MOB-003`)**: el pie de atrás queda torcido (se ve la suela de lado) y metido en el borde de la colchoneta. Corregir: rodilla de atrás sobre la colchoneta con el empeine o los dedos apoyados de forma natural; la mano de abajo no debe meterse en el muslo.

## Auditoría completa (después de los 3)
- Revisar los 39 ejercicios de `EX` en varios momentos de la animación y en todas sus vistas: manos en muslos, brazos en el torso, pies en el piso o la colchoneta, dedos en garra, cuellos forzados, rodillas o codos al revés, pies girados, bandas o cauchos atravesando el cuerpo.
- Cola: evaluar 2–3 huesos propios, pesados con la región que ya detecta `buildRig` (`isTail`), para que caiga con la gravedad.
- Peso muerto rumano (`WP-LEG-002`): bisagra de cadera más clara.

## Cómo probar
- `python strength/viewer/build.py --out <ruta temporal>/index.html` y un servidor local; en la copia de prueba se pueden exponer `__seek`, `__open`, las articulaciones resueltas (`__J`) y `window.__lift` / `window.__lowBone` para ver qué parte toca el piso.
- Verificar cada corrección con capturas de cerca y en varios cuadros; correr `python -m pytest -q tests/test_strength.py`.

## Reglas
- Commits en `feature/strength-coach` y push al PR #10. Nada de archivos de Wolfie (están en `~/WOLFPACK-DEV/wolfie-3d-assets/`), claves ni datos de salud en el repo, que es público.
- No tocar Netlify, Supabase ni Intervals; la copia en MANADA (`modulos/fuerza-3d/`) la sincroniza la sesión de MANADA cuando se le avisa.
