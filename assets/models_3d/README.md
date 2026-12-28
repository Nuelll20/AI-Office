# Prefab Model 3D Low-Poly CC0 (`.glb`)

Taruh 10–15 prefab `.glb` low-poly berlisensi CC0 (dari [Kenney.nl](https://kenney.nl/assets), [Quaternius](https://quaternius.com/), atau [Poly Pizza](https://poly.pizza/)) di folder ini agar otomatis dipakai oleh `renderer_remotion/src/Scene3D.tsx`.

## Konvensi Nama File Default (lihat `manifest.json`)
- `tree_cluster.glb` (`prefab_tree_cluster`)
- `chibi_person.glb` (`prefab_chibi`)
- `sofa_furniture.glb` (`prefab_furniture`)
- `city_car.glb` (`prefab_car`)
- `fluffy_cloud.glb` (`prefab_cloud`)
- `street_lamp.glb` (`prefab_lamp`)
- `bench.glb` (`prefab_bench`)
- `solar_panel.glb` (`prefab_solar_panel`)

> **Fallback Cerdas:** Jika file `.glb` tertentu belum diunduh, `Scene3D.tsx` otomatis menggambar versi low-poly parametrik Three.js-nya sehingga render **tidak pernah gagal**!
