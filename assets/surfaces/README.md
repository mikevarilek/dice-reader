# Tabletop textures

Both [mixed dice](../../blender-dice/renderer/dice_materials.py) and [numbered d6](../../blender-dice/renderer/render_d6.py) use this directory. The [manifest](maps.sha256) records the relative paths and SHA-256 hashes of 27 local PNGs. Git tracks this guide and the manifest. Back up the actual maps separately.

Each set has three 2048 × 2048 maps. For example, `Wood051_2K-PNG/` contains `Wood051_2K-PNG_Color.png`, `Wood051_2K-PNG_NormalGL.png` and `Wood051_2K-PNG_Roughness.png`. Use OpenGL tangent-space normals. The shader treats normal and roughness maps as non-color data.

| Scan | Mixed tray | Original d6 tray |
|---|---|---|
| Carpet016 | felt | mat |
| Concrete046 | slate | |
| Fabric066 | linen, denim | felt |
| Leather037 | suede | hide |
| Onyx004 | onyx, granite | |
| Plaster001 | cream | |
| Wood051 | oak | |
| Wood092 | ashwood | wood |
| WoodFloor064 | walnut | |

On another machine copy these nine directories from the local asset backup, preserving the filenames in the manifest. From the repository root, run `python tools/check_workspace.py --git --surfaces` to check the files and the source tree.

The [custom roll generator](../../blender-dice/CUSTOM_ROLLS.md) defaults to procedural flannel. That tray needs no scan files. The Windows reader also works without these maps.
