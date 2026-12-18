# Muscle pictures (img/body)

The muscle pictures in the app are made from this 3D model:

- "Practice Muscular Man Anatomy Study" by AaronJOlson
- Source: https://sketchfab.com/3d-models/practice-muscular-man-anatomy-study-90a65453592b40b6b3e90f0685e5ba7d
- Licence: CC BY 4.0, https://creativecommons.org/licenses/by/4.0/

Changed by (løft): the arms are lowered to the sides, the muscle groups are marked
and coloured, and the figure is rendered as pictures from the front and from behind.
The credit is shown next to every muscle picture and under Settings → Sources and licences.

## Rebuild

1. Download the model as GLB from Sketchfab (needs a free account) to `model.glb`.
2. `python3 extract.py` reads the mesh (P.npy, N.npy, I.npy). Edit its path to the GLB first.
3. `python3 pose.py 70 0.22 0.40 8` lowers the arms, smooths away the zigzag stitches in the sculpt
   and writes pos.bin / nrm.bin for the renderer (put them next to render.html).
4. `GAMMA=1.3 python3 assets.py OUT_DIR` renders base.webp (the white figure, front and back) with
   three.js in headless Chrome, and draws m-<group>.webp from the muscle outlines in shapes.py.
   Copy them to img/body/.

render.html needs three.module.js (npm: three) next to it. To change a muscle's outline, edit
its points in shapes.py (metres: x to the side, z up; right side only, it is mirrored).
