# Optional Recipe: Transparent Manim Clips

Use only when causal motion itself explains the concept. Static labels stay in crisp HTML/SVG overlays.

- **Authoring helpers (`engine/brand-v2.py`):** Lock final-step coordinates first so `s0 -> sN` has `<= 2px` centroid drift. Import tokenized SVGs with `load_cast_svg()` and dim with `dim_context_whiteblend()`.
- **Serial CPU render & encode:** Syntax-check with `python3 -m py_compile <scene.py>`, render serially with `CUDA_VISIBLE_DEVICES="" manim render -qh --transparent --format=png <scene.py> <SceneClass>`, then encode RGBA stills + `ALPHA_MODE=1` VP9 WebM via `python3 <deck>/scenes/encode_v2.py`.
