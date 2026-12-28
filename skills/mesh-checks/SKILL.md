---
name: mesh-checks
description: Use before handing off any 3D model or scene geometry, and after any import into the engine.
---
# Mesh checks

- **Triangles.** Count after modifiers and triangulation, one figure for each row of the project's budget. Count instances the way the engine draws them. Leave out studio props, cameras and collision shapes.
- **Normals.** Look with a normals or face-orientation view and under a light that moves. Curved openings such as wheel arches and window frames, mirrored halves and bevels are where flipped or unsmoothed normals hide: they show as a dark or faceted patch that moves with the light.
- **Masks.** Check paint and material masks against what the engine itself treats each face as, not against the modelling tool. Interiors are the usual miss: seats and headrests that share a colour with the body get swept into the paint mask.
- **Surfaces that sit close together.** Decals, trim, plates, glass over body, markings over ground. Orbit or drive past at a grazing, moving angle, near and far. Z-fighting does not show in one still.
- **What reaches the engine.** Check the imported model in the engine: materials, weather and damage variants, and anything the engine copies or rescales, which can drop metadata. Loose parts follow their parents.
- **Shape.** Look at full-size renders for gaps, overlapping trim, abrupt panel changes and parts that look detached. A shape that looks unfinished fails even when its numbers pass.

Report each figure and each check in the handoff, with the picture that shows it.
