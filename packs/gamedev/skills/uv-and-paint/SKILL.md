---
name: uv-and-paint
description: Use to unwrap a 3D model, paint and join flat views, make wear, set materials, or check a finish and its masks in the viewer and the game. For vehicles and props.
---
# UV maps and paint

Start with the shape released from `model-building`. Keep a clean copy. Save the cameras, flat colours, masks and wear separately so a new stripe does not mean painting a new car.

## Decide what changes colour

Lay out the approved picture beside the part list. Mark what is enamel, what is a fitting, what changes with damage or weather and what a new coat covers. Include insides and loose parts. For a sign, decide whether changing the message also replaces the weathering.

Where the brief calls for **one body colour**, use one swatch for every painted panel, including door edges, returns, handles and the fuel flap where painted. Start with the clean model unlit. Sample each panel against that swatch. Resolve a different door now. Leave the sun and shade to the renderer.

## Measure the drawing's wear and glass

With an approved drawing, match its amount of wear and its glass the first time. Before painting, write down for each view:

- **Wear:** each patch, where, and its size as a share of the visible paint.
- **Glass:** its colour, how dark, and where its soft light lies.

Measure the model the same way, in the same views, and hand both in side by side. No wear where the drawing has none. Another car shows how wear is painted, never how much. Banger Rally cars came back with too much rust or grey glass (`e44236f`, `69b61453`).

## Lay out the UV map

1. **Size it from the view.** Measure a panel in metres and in screen pixels at the closest intended view. Start with that many texture pixels along the same edge. Divide by its length in metres to get texels per metre. Multiply by a mark's width in metres. At 300 texels/m a 10 mm chip gets three texels, a 1 mm scratch less than one. Give important marks room or group them into a shape that reads. Check both axes on a curve.
2. **Cut where there is a break.** Put seams inside returns, under trim or behind a post. Unroll cylinders along the hidden edge. Keep a broad face or a word together. Lay a numbered square grid over it. Check for stretched squares, backwards numbers, collapsed triangles and unwanted overlaps. Measure density across neighbours and give the most visible faces first claim on space.
3. **Share only what should repeat.** Mirror plain panels or repeated fittings. Give lettering, fuel flaps, repairs, stains and handed details separate space or a second layer. Flip the light across mirrored normal maps to check the tangent direction. Compare both flanks side by side. On a row of props look for the same knot or chip in a line.
4. **Pack and pad.** An island is a connected piece of the UV map. Leave space between islands and at the edge of the atlas. Extend each island's edge colours into that space. Measure the narrowest gap in texels. Each smaller mip level halves it. Inspect the smallest level seen in play. A hairline the colour of the next island calls for more space or a different neighbour.

## Paint flat views

- Render square-on side, top and both ends of the assembled model, plus the other side or underside where it differs. Use grey outlines on a plain ground. Save orthographic cameras, pixel sizes, depth and part masks. Hide removable obstructions where you need the surface behind them.
- Try the side first. Paint inside the outline using the approved picture for colours and features. No cast shadow, sky reflection, bright rim or studio highlight in the base colour. Cover the view with a flat swatch first and add only what belongs to the surface. Remove any painted copy of a real handle, seal, plate or lamp.
- Fit the painting to its guide by scale and shift. Overlay the silhouettes. Measure overlap as intersection divided by union, then the miss in pixels at holes, stripe ends and panel corners. A good overall fit can still put a plate across an intake. Fix the painting before projecting it.

## Join the views

Choose how each point on the model finds its colour. Keep the model at rest and all parts in the same coordinates.

**One view owns each face.** Pack strips of the paintings into one atlas. Assign by part and the direction the face looks. Project each corner into its view. Subtract the crop origin, add its new position in the atlas, then divide x by atlas width and y by height. Reverse the vertical coordinate once if the image and UV origins differ. Take a sharp stripe across several doors from one view. At a corner put the change on a fold or carry the same mark across both crops. Leave bare areas in the common base colour.

**Several views see a curve.** Unwrap first. For each atlas texel find the point on the triangle and project it into each guide. Reject background, back faces and anything behind the nearest surface in that view's depth map. Multiply each colour by how squarely the surface faces that camera. Sum these colours and divide by the sum of weights. Keep the part's own colour if none see it. Keep a single source for hard graphics that would double. Pad after baking.

**Check the join.** Show the source views in different colours on the model. Count uncovered exterior texels. Follow each stripe, moulding and dirt line round the corner. Measure its step and change in width in pixels. Look unlit first, then move the light. A jump present only under light calls for a check of normals and roughness. A split showing daylight calls for a mesh check.

*Two Banger Rally examples.*

- Gorse, `2f0f6ae`, `art/gorse/build_gorse.py` and `gorse_paint.py`. Four flat paintings from Codex ImageGen (`docs/car-design.md`). The bake reads the side and top at 1536 × 1024 and each end at 1024 × 1024. The builder saved positions **before** rounding the body. Both sides sample the same strip at 299 texels/m. On the bumper an absolute fore-and-aft normal component above 0.70 selects the end view, otherwise the side. Selected marks sit on common ivory, with separate lens crops and solid trim swatches in the same 2048 × 2048 atlas. One surface per part avoids a split at the UV change. The views meet without a cross-fade.
- Nettle, `8ef50ae`, `art/nettle/painting.py` and `views/registration.json`. The front needed a scale of 1.005 and a shift of −2 pixels each way. Visible views were weighted by the cube of the facing cosine times a weight per view. Hidden backs kept their own colour. The bake grew edge colours into empty space for up to 12 passes.

## Wear a panel at a time

Start with a clean version at player size. With a drawing, paint only its measured patches, at their size; the table says how each kind looks. Without one, pick where water collects, what strikes the surface and what is sheltered: on a worn car one front arch, the sill behind it and the door above, on a steel gate the wet foot, the hinge and the latch. Leave most sound paint alone.

| Layer | Put it here | Look and measure |
|---|---|---|
| Fade | A broad, uneven loss of colour on exposed upper faces. Leave stronger colour under trim and near protected edges. | Compare unlit samples in the open and under the trim. Turn the light. The fade stays still and the highlight moves. |
| Chips | Small groups along a leading edge, a handle or the path of thrown stones. Break through to primer, then to metal in a few centres. | Check widths in texels and on screen. Follow the direction of impact. Remove the evenly spaced dots. |
| Rust | Start on exposed ferrous metal at a chipped lip, drain, folded seam or fastener. Spread along it, creep out in short lobes and leave islands of intact paint. | Compare the largest connected patch and the share of exposed metal on each side. Follow each patch back to a cause. Check rubber, glass and plastic for leaks. |
| Dirt | Lay a broken low band, then smaller flecks thrown back and up behind wheels. Let water carry fine streaks down from a seam. Keep sheltered faces quieter. | Compare height and coverage ahead of and behind the wheel, then after a wash. Separate permanent staining from dirt the game removes. |

**If the rust reads as an orange sticker**, keep the broad outline as a limit. Cut holes through it at two scales, first ragged bites then pinholes. Let more primer show than bare steel at the fringe. Break the core into deep brown pits and dull red-brown flakes with a few ochre tips. Keep the oxide rough. Reserve shine for fresh scratches. Carry a patch across a UV cut using the same point in model space, then vary the opposite side. Check the same crop and the whole car against the drawing before adding more. If it still reads as one solid stripe at distance, break up the large shape.

The Gorse shows how wear is painted, never how much. Its green line reads across a quiet middle. Rust breaks along the arch edges. Grey-brown splash gathers low and thins into separate flecks above. The top is faintly mottled. The bake mixes the selected roof marks with 45% base colour and the low side marks with 15%. Look at `art/gorse/views/side.png` and `top.png` beside the packed atlas at `2f0f6ae`. These are observations. The record gives no test of which detail the person liked best.

## Materials

Try swatches in the game's renderer under one moving light. Read back the imported shader and its settings. Compare highlight width, tint and surface relief dry and wet. Use colour data for albedo and linear data for masks, roughness and normals. Test a raised mark from both sides before trusting the normal map's green channel.

**Find out which materials the game replaces before you promise a finish.** Banger Rally's new look draws all see-through glass with the one colour and alpha of `shaders/glass.gdshader` (`e44236f`), so a model's darker glass shows in the viewer and pictures, not there. Match the drawing and say so in the handoff.

*Banger Rally's new look, dry, at `8ef50ae`.* `game/look/forest_look.gd`, `pixel_textures.gd` and `shaders/car.gdshader`, `glass.gdshader`. Roughness runs from dark to light in the texture recipe. Normal detail gives the shader multiplier on the two directions of surface tilt. A dash means no separate setting found in that branch. These are settings in use, not measured optima.

| Surface | Roughness | Metallic | Normal detail | Check |
|---|---|---|---|---|
| Body paint | 0.55 to 0.28 mixed 80% towards 0.42 | 0.22 | 0.12 | Broad gloss under a coat of 0.2, coat roughness 0.1 |
| Full factory silver effect | 0.56 | 0.36 | As paint | Coat roughness rises from 0.1 to 0.5. Reflection moves. The same spray colour lacks this finish |
| Rust layer | 1.0 to 0.85 | — | 1.0 | Dull pits beside sound enamel |
| Bare steel | 0.50 to 0.28 | 0.75 | 0.5 | Edge catches light inside the rim |
| Glass, clean to grimy | 0.04 to 0.8 | — | — | Alpha 0.45 to 0.5. Seats stay visible. A model's glass goes by its drawing |
| Lamp | 0.20 to 0.10, ribbed tail 0.24, twin bowls 0.23 | — | 0.1 | Ribs at rest, glow from inside when lit |
| Rubber | 0.95 to 0.80 | — | 0.5 | Sidewall reads darker than rim |
| Plastic trim | 0.75 to 0.55 | — | 0.5 | A softer reflection than polished metal |

No separate chrome recipe found in `game/look/reskin.gd`. For chrome try a smooth metal with little relief. Turn the model and look for a narrow reflection moving across it beside the duller plastic.

**Glass.** Trace a ray through one pane. Two blended faces at alpha 0.5 give 1 − (1 − 0.5)² = 0.75 opacity. Check for a duplicate pane or both sides of a closed slab. Try one sheet or cull the exit face, then check inside and out. Orbit past the far pane, lamp covers and other transparent parts. If their order flips, isolate each layer, remove overlaps and check the renderer's sorting and depth rules. Recheck with rain, a door open and a pane removed.

**Fittings.** Give a lens its own mask. Where the game lights one surface at a time, keep the whole lens on one surface. Check every segment off, lit and broken. Bake small raised badges as colour and a tangent normal map. Keep trim off the body mask. For runtime lettering leave the plate blank, give its face all four UV corners and test a short uneven word from outside at both ends. Look for reversed letters and a second plate behind it.

*Banger Rally example.* The Burdock uses two 1024 × 256 maps for badge colour and relief (`8ef50ae`, `art/burdock/badge_material.py`). The Gorse rain test checks blank plate UVs and the atlas on selected panels and lamps (`2f0f6ae`, `game/tests/test_look.gd`). It cannot show how the paint looks in the rain.

## Respray and final look

*Banger Rally example, `8ef50ae`.* The Gorse's atlas supplies colour. Corner colours tell the game which material to use. In `game/look/shaders/car.gdshader` a respray replaces the tint on paint, including the green stripe. Mud comes later. In `old_paint.gdshader` the old look draws a coat over selected faces. Both use `nettle_paint.gdshaderinc` to spare the Nettle's red trim line.

1. **Trace one face through import.** Find which field supplies colour and which selects the material. Check rounding of vertex colours and the UV channel the game reads. Show the actual paint mask in a loud colour. Count missed and extra faces per part against the list, including seats, glass, lights, wheels and detached copies.
2. **Try the original, a pale coat, a dark one and a loud one.** Check what covers a stripe and what happens to each wear layer. Where wear must survive, apply it after changing the base or protect it with its own mask. A brown mark baked into a replaced colour disappears. Check cancel, save, reload and a second instance.
3. **Compare the same export in the viewer and game.** Verify its version and settings. In the viewer inspect both sides, top, ends and joins at full size. In play repeat the same camera dry, wet, dirty, washed and at night with lamps on and off where supported. Check damage. Move past at player distance and speed. Record the width on screen and which marks disappear, repeat, shimmer or float.
4. **Finish with `mesh-checks`, `reference-match` and `rendered-review`.** Give the root the atlas size, density, seam and mask faults, pictures of the worst joins and the player view. Pass the gate in `model-building` for colour, trim, wear and glass too: put each difference from the approved picture right, or stop and ask. Say which conditions remain unseen. The person judges the finish.
