"""Arma la página del visor 3D de MANADA (Fuerza WOLFPACK Donde Sea) en un solo HTML.

Uso:  python strength/viewer/build.py [--assets RUTA] [--out RUTA]

Los archivos de Wolfie (modelo con esqueleto de Mixamo, textura, relieve y clips de
movimiento) NO viven en este repo, que es público: se leen de --assets
(por defecto ~/WOLFPACK-DEV/wolfie-3d-assets). Ver README.md.
"""
import argparse, base64, io, os
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLIPS_USADOS = ["push_up"]  # clips de Mixamo que usa hoy el visor


def b64(p: Path) -> str:
    return base64.b64encode(p.read_bytes()).decode()


def jpeg_b64(p: Path) -> str:
    try:
        from PIL import Image
        buf = io.BytesIO(); Image.open(p).convert("RGB").save(buf, "JPEG", quality=88)
        return base64.b64encode(buf.getvalue()).decode()
    except ImportError:
        return b64(p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default=os.path.expanduser("~/WOLFPACK-DEV/wolfie-3d-assets"))
    ap.add_argument("--out", default=str(HERE / "dist" / "index.html"))
    ap.add_argument("--data", default=str(HERE / "src" / "data.json"), help="datos alternos (p. ej. una semana de prueba)")
    a = ap.parse_args()
    A = Path(a.assets)
    falta = [p for p in [A / "wolfie_mixamo_skin.fbx", A / "wolfie_tex.jpg", A / "wolfie_normal.jpg"] + [A / "clips" / f"{c}.fbx" for c in CLIPS_USADOS] if not p.exists()]
    if falta:
        raise SystemExit("Faltan archivos de Wolfie: " + ", ".join(map(str, falta)))
    clips = ",".join(f'{c}:"{b64(A / "clips" / f"{c}.fbx")}"' for c in CLIPS_USADOS)
    assets_js = (f'window.WOLFIE_FBX_B64="{b64(A / "wolfie_mixamo_skin.fbx")}";\n'
                 f'window.WOLFIE_TEX="data:image/jpeg;base64,{jpeg_b64(A / "wolfie_tex.jpg")}";\n'
                 f'window.WOLFIE_NRM="data:image/jpeg;base64,{b64(A / "wolfie_normal.jpg")}";\n'
                 f'window.WOLFIE_CLIPS={{{clips}}};\n')
    t = (HERE / "src" / "template.html").read_text()
    for k, v in [("__DATA__", Path(a.data).read_text()), ("__ANIM3D__", (HERE / "src" / "anim3d.js").read_text()), ("__GLB__", assets_js)]:
        assert t.count(k) == 1, k
        t = t.replace(k, v)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(t)
    print(f"OK: {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
