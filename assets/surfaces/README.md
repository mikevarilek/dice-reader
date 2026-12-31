# Tabletop textures

Restore these nine scans only for textured trays in the [mixed-dice](../../blender-dice/renderer/dice_materials.py) and [numbered d6](../../blender-dice/renderer/render_d6.py) renderers. The [detector scenes](../../blender-dice/README.md#detector-scenes), the [custom roll generator’s default flannel tray](../../blender-dice/CUSTOM_ROLLS.md) and the Windows reader work without these files.

The [manifest](maps.sha256) records the relative paths and SHA-256 hashes of 27 local PNGs. Git tracks this guide and the manifest. Back up the maps separately.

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
