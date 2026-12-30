---
name: model-building
description: Use to build or revise a 3D model from an approved picture, from the first measurements through a working blockout to the shape ready for paint. For vehicles and props.
---
# Build a model

A blockout is the simplest solid shape on which the person can judge the outline, the openings and the way the parts fit and move. Keep it plain until those work.

## Read the picture and the project

1. **Check the release.** Record the exact picture, which view settles each disputed feature and what is held. For a vehicle follow `identification-check` before even a blockout. If approval is missing, send the question to the root. You can still read the importer, budgets and measurements.
2. **Use `reference-match` for the look, scale and cameras.** Mark the ground, centre line, axle centres or mounting holes. On one scale sheet mark the ends, widest section, heights, overhangs, slopes and changes of section. Measure the width of lights, glass or a sign as a share of the face they sit on. Keep each view's scale. A side view tells little about how fast a wing narrows above the tyre.
3. **Read one working asset through to the game.** Record units, up and forward, origin, scale on import and at draw time, solid shape, ground contact, sockets and what the game supplies. Draw the fixed points on the sheet. Mark any dimension inferred from perspective. If the fixed points disagree with the drawing, show both measurements and hold that choice.

## The gate: the approved picture wins

Do it at the first blockout, and again on the exact export before the handoff.

1. **Lay the model over the approved picture** from every view it has, at one scale, through the cameras of `reference-match`. Open the overlays.
2. **List every difference you can see,** whatever the numbers say. At the blockout, name what is not built yet. Once painted, include the amount of wear and the glass (`uv-and-paint`).
3. **Put each one right, or stop and ask.** Send the root the overlay with the place marked, and what each choice would look like. Only the person's yes to that difference lets it stay. Write their yes and its date beside it.

Saying plainly in the handoff what leaves the picture is not a pass. Nor is a reason: a blind reader, the brief, an older model, a budget. Room that must be found is found out of sight.

*Two Banger Rally cars that got past.*

- Piranha, `842aa18`, seen in `docs/pictures/kestrel/j157/d2_old_p8.png` at `b550426`. The pipes left the middle because blind readers named real cars. The front grew 100 mm wider for wheel room and passed as "within, front +4.9%". Both stood in the handoff. Nobody had asked.
- Orca, `117642a`, `docs/pictures/j154-orca/three-side-by-side.png`. The brief mixed the approved sheet with parts of older models. The worker's own picture shows roof, tail, rear window, tyres and plate plainly wrong, and it was handed in.

## Budgets

Make a row for each limit the project sets. For each part mark its largest allowed box between neighbours and its share of the triangle budget. Record its dimensions, triangles, materials, texture space, number in view and what is left. Mark your allocations as estimates. Include the parts seen when a door opens or a panel falls off. Count again with `mesh-checks` at blockout, export and handoff.

- **Spend first on the outline, openings and moving edges.** Look at player size. Remove a bevel, then a row of segments. Keep what changes the outline or a moving highlight. Bake shallow marks with `uv-and-paint`. Check the triangle saving on the exported part.
- **Distance versions (LODs).** Keep the same mounts, ground, silhouette and large colour breaks. Lose hidden faces, small fittings and narrow bevels first. Check the imported versions, including automatic ones. Approach and retreat. Record the switch distance, screen width in pixels, largest jump at an edge, triangles and calls on either side. Check shadows too.
- **Measure the busy view.** Use the same route and settings before and after, with every opponent or a full group of props. Record texture sizes and resident memory, material and surface counts, actual draw calls including shadow passes, CPU and GPU frame times and slow frames. If over, change one thing and repeat. A shared mesh still costs each time it is drawn.

*Worked example, Banger Rally only.* `7d88162`, `docs/car-remodel-workflow.md`. Counts at right are from the Gorse at `8ef50ae`, `game/car/models/gorse.glb` and `art/gorse/build_gorse.py`.

| Triangles | Limit | Used |
|---|---:|---:|
| Body including cabin, underside and loose fittings | 30,000 | 28,938 |
| Of that, dash, steering wheel, levers, front seats and bench | No separate limit found | 1,092 |
| Rim including any cap, each | 1,000 | 856 |
| Tyre, each | 128 | 128 |
| Fitted car | 34,512 | 28,938 + 4 × 984 = 32,874 |

One 2048 × 2048 atlas, four materials, 69 mesh primitives before copies. The stored wheel has 352 triangles. Add its 632-triangle cap, then charge all four corners. `gorse.glb.import` requests automatic LODs. I found no measured switch distances. No per-car limits found for textures, materials, calls or distance versions, or timing for crossing a car limit. The builder stops an over-budget export.

In that game's `docs/performance-0.13.md` at `8ef50ae` (§§5.9, 5.13), five rivals added 0.5–0.8 ms of median GPU time. On Corkscrew shadow calls rose from 363 to 1,270. Grouping scenery there in 440 m blocks instead of 110 m cut visible calls from 395 to 120 but drew more triangles and raised median GPU time from 8.2 to 10.5 ms.

## Wheel limits and room to move

Before drawing a wing, agree how far each wheel must go up and down from loaded rest and how far it turns both ways. For a prop do this with the sweep of a gate, a loose lid or a branch in the wind.

1. **Stand it on the ground.** Draw the full tyre, shoulder and widest sidewall at the game's radius, width, offset and track. Keep rolling radius and displayed radius separate. Apply the display scale once. Measure the signed gap under every tyre on level ground and across a slope. Check the contact shadow and the collision shape. A prop needs the same check at each foot.
2. **Trace the room it needs.** In the drawn body's frame plot the outermost points at each height, in end and side views. Include steering about the actual pivot, suspension, body lean, pitch and heave together. From runs record common travel, 95th percentile, peak and time past the proposed limit. Name the setup. A spring setting alone gives no arch height.
3. **Fit that space inside the approved outline.** Allow for the thickness of the folded lip, liner, inner wall, bumper ends and door. Check tyre against actual triangles at both locks, straight and in steps between, at each rise and drop, both sides. Try several wheel angles as it spins. Refine near first touch. Record least clearance, first hit, angle, travel, part and deepest overlap. Look from below and across the lip at the worst pose.
4. **When they clash**, find the room out of sight: hidden returns, liner, inner wall. Wheel room never moves the outline of an approved picture. If that is not enough, or running gear or travel must change, stop and ask with a picture. Show how many millimetres each choice buys and what the person would see. Clipping that can be seen stays only with their yes.

*Banger Rally examples, different tests.*

- Mantis, `c0f9d1b`, `docs/review/j140-mantis/notes.md`. First front contact at +42 mm straight, +34 at 32° lock. Rear +162. Clear down to −198. Borrowed setups gave 150–163 mm front rise at the 95th percentile. Closing the wells cut the number of rays finding gaps from 108,900 to 10. The short front travel remained.
- Orca trial, `ab57b5a`, `docs/research/orca-dynamics/README.md` and `figures.md`. With 0.42 m suspension travel, 5° lean was drawn as 13°. Rise exceeded the proposed 124 mm gap 18% of the time on one road. This was a trial size.
- Piranha, `f778452`, `docs/review/j157-piranha/notes.md`. The side suggested 130 mm, the front about 55 mm at the outer tread. Both are estimates from the sheet. One run gave 130 mm at the hub at the 95th percentile. The earlier model cleared +60 mm straight but hit at 4° of lock (`bc75bfc`, `docs/review/j106/handoff.md`).

## Block out the shape

- **Cut sections through the landmarks.** Start with boxes for the main volumes. Join profiles at each change of slope. Carry the same shoulder, crown and lower edge across adjacent panels before splitting them. Inspect the shadow outline first, then a light moving along the surface. Measure steps and changes of slope across each join. A crease ends where the drawing says it does.
- **Cut openings out of their owner.** Use the same boundary for a hole, its turned edge, seal and inset pane. For an arch, fold the lip back and close the well to the floor. Look through from low and high, with the wheel turned and removed. Count sight lines reaching the cabin, daylight or the back of another outer panel. Find the first surface on each bad line.
- **Put something behind glass.** Block in seats, headrests, dash and floor, or a shelf behind a shop window. Check the seated eye line, headroom, steering side and gaps to the walls. Measure visible glass width at several heights after fitting the posts and seals. Compare both edges. Check the view out as well as in.
- **Set the normals after triangulation.** Smooth broad curves, keep folds sharp. On a twisted quad inspect both triangles. Compare each corner normal with its outward face normal. Investigate zero or negative dot products, especially on mirrored returns. Split shading at a real fold. Repeat `mesh-checks` on the export.

## Alloys and tyres

1. Turn a section around the axle. Give the rim a lip, barrel and recessed dish. Build one spoke with thickness, a narrower waist if drawn, and a bevel that catches light. Repeat evenly from hub to lip. For a pressed face cut holes through it. Compare the spoke count, rim to tyre diameter, hub size, depth and gaps in side and grazing views.
2. Look through the openings. Seat the brake disc behind the spokes. Keep the caliper with the upright as the wheel spins. Measure clearance to both at every spoke. Spend on the hub and bolt heads only where they read. If a cap can fall off, check the bare rim too.
3. Round the tread into the sidewall and tuck the bead under the lip. Check the section against the measured width and rolling circle. Smooth the rubber. Put tread in the material where the outline allows. *Banger Rally example* (`7d88162`, workflow above), 16 segments × 4 profile edges × 2 triangles = 128. The Kestrel's ten-spoke alloy used 990 (`e3f8757`, `docs/kestrel-tier2.md`).
4. Fit one wheel four times. Turn the opposite pair to face out. Check winding, normals, writing and direction of tread. Handed designs may need a second version. Remove preview copies if the game fits its own. Count visible copies and check the centre stays on the axle through one turn. Watch slowly and at speed for wobble, flickering spokes, backwards roll and a tyre sliding over the ground. Compare distance per turn without slip with 2π × rolling radius.

## Names, pivots and loose parts

Make a list from the importer. For each piece record exact name, parent, local pivot, axis, limits, rest transform, bounds and what breaks with it. Put the pivot on the hinge or mounting pin. Keep the child's world position when parenting. A mirror follows its door, a latch its gate. Compare the exported names against the list both ways. A missing name can leave a loose part fixed to the shell. Check names and transforms again after export.

Work each joint alone, then with its parent. Measure drift at the pin and closest approach along the arc. Show closed, half open, at the stop, hanging and gone where supported. Check what is exposed, which children remain, where the solid shape is and whether any detached light still shines.

## Look in order, then hold

1. Plain silhouette at player size, then the matched views and overlays in `reference-match`. Fix stance and proportions before details. Then pass the gate.
2. Turn the model under a moving light. Check openings, joins, wheels and the worst measured poses close up. Then use the imported model in the viewer and game with `rendered-review`. Verify the file version, scale, ground and parts in each.
3. Pass the gate again on the exact export. Give the root the overlays, the list with the person's yes beside whatever stays, the counts and the export. At a shape hold stop here, even if the numbers pass. Record who released which version before starting `uv-and-paint`. If a later repair changes the approved shape, return to that decision.
