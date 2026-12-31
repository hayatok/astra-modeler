---
name: astra-modeler
description: Use Astra Modeler to design, build, edit and verify original anime characters in Blender. Register clothing and expression packs, inspect an animation frame or protect approved facial details. Plan hair clumps, fit a rigged body to views, change the face, pose, compare edits and export GLB. Combine with SVG & 3D Design for reference matching, custom meshes and final visual review.
---

# Astra Modeler 0.15.0

Resolve AGENT to the absolute path of `scripts/astra_modeler/agent.py` in this installed skill. In a source checkout it is `astra_modeler/agent.py`. Use Python 3.11+ and Blender 4.3+ on PATH or set BLENDER to the executable. Run locally with trusted inputs. Each Atelier call uses a new background Blender process with automatic script execution disabled. Work outside the installation, keep source files intact and choose a fresh directory for each call. Parse stdout as JSON. Do not overwrite a user's edits.

## Shortest production path and stopping rule

1. Name the original drawing, supporting views and any uncertain areas. Use a saved production scene as the source for hand edits. For a new rig, specify the cut, distinctive facial relationships, body proportions and clothing in a small recipe. Only request another reference when it would change a decision.
2. Check inputs with `python "$AGENT" doctor --recipe design.json -o draft`. The doctor runs without Blender. Read errors as JSON on stderr. Start with `python "$AGENT" atelier --recipe design.json --views face profile front turn --require-pass -o draft`. Add a guide, fitting or a hair plan when the source or requested edit calls for it. Inspect the face, profile and full figure against the original.
3. Before a revision, identify the part to change and what must survive. Find a named piece or mark and make one local edit on a copy. Keep camera, lighting and the approved view fixed. Compare the affected area and a second angle. Create alternatives only when they change the decision. End iteration once no actionable defect remains within scope. Record unresolved limits.
4. Read `status` in the result, audit and handoff. Report technical errors, review count and actual visual findings separately. A true `passed` only describes technical checks. The software leaves visual assessment pending. `--require-clean` also rejects review warnings. Inspect their locations first.
5. Check a blink plus gaze, an expression transition, an actual bend and garment clearance. Reopen the exported GLB, inspect the skin, expression names and mouth shapes, and test the target movement. Use the project's animation if available. The optional `--motion` only adds a sample wave. Keep the editable scene, pinned recipe and exact packs together.

## Project-specific work

- Write an inert JSON pack with the public `astra_modeler.api` in the scripts directory. See `scripts/astra_modeler/EXTENSIONS-ja.md` for the schema. Use named anchors, weights and audit targets. Register each trusted pack with `--extension path.json` on every fresh generation, including studies. Keep id, version and SHA-256 in the recipe. A reopened scene already contains its baked pieces and channels. Never import code specified in project data or replace internal functions.
- For five singing vowels or matching cuff trims run `python "$AGENT" revise --recipe design.json --vowels --cuffs -o staged`. Omit unwanted presets. Use the returned `atelier_args` to build. For an existing pack, use `revise --recipe ... --extension ... --pack concert --garment Braid.R radius=1.1 --expression Vowel.A smile=0.46 -o revision`. Preserve other required packs by specifying each file. Only accept external edits with `--adopt` after reviewing the chosen pack.
- If only an existing mouth shape needs changes, prefer `python "$AGENT" retune draft/model.blend --extension draft/extensions/concert.json --pack concert --expression Vowel.A mouth=0.93 --glb -o voice`. The command adds a delta to the existing relative keys on a copy, leaving the rest of the scene intact. Read `changes.json`, inspect the mouth close-up and blend two expressions in `model.html`. It skips the general audit. Run Atelier on the final saved copy for delivery.
- For a fixed and verified portrait, mark a trusted point and its pixel tolerance in `face-guide.html`. Use `--fit --face-parts lips` for a mouth-only adjustment. Check `protection` for blocked changes, including when aggregate error improves. Preserve the approved view. Do not silently relax a tolerance.
- Read `hair_budget` in the plan and handoff. For an accent beside a moving lock, set its `lock_style` to e.g. `{"follow":"Fall7","follow_range":[0.35,1]}` when that master exists. Test a bend and the nape. A shared bone chain transfers motion only.
- For a colour patch during a turn, record the exact saved camera and frames. Example commands follow. Click inside the mesh in `frames/index.html`, save the pins, then read the underlying piece and lock in `hits/selection.json`. These pins are for inspection. Re-record stale frames instead of editing the capture record.

~~~bash
python "$AGENT" capture scene.blend --camera Orbit --frames 1 9 17 --render -o frames
python "$AGENT" pick scene.blend --pins pins.json -o hits
~~~

## Evaluate a face in motion

Keep the reference crop, pose, hair design, camera and light fixed when comparing changes. Inspect both eyes at matching scale and include the jaw and temples. Judge gaze, eyelid weight, mouth corners and how the whole expression reads. Use a front and a 35-degree view for likeness. At 62 degrees check the far eyelid, the nose silhouette and the lip line. A dark line at rest can hide a detached surface.

Check the rig in Blender. Return earlier controls to zero between poses. Try Blink at 1 with Look.L at 1. Sweep Joy through 0.5 and 0.85 to 1, then check Joy 0.85 with Look.R 0.56. Look for broken outlines, skin appearing on the tongue, eye glints escaping the eyelids and colour patches on closed eyes. Check the exported GLB separately. Blender outline shells and dynamic grazing light do not transfer exactly. If two options look equivalent, record a tie. Separate visual judgments from geometry and export checks.

## Fit the haircut to the head

1. Identify the hair's outer silhouette, part, exposed forehead, temple locks, ear coverage, nape, tie and direction of flow. Compare both sides separately. A face crop can end inside the crown. Ask for an extra view only when a decision depends on it. Reuse any available reference first.
2. Choose `hair.style` (`bob`, `crop`, `flow` or `tail`), `fringe` (`split`, `sweep` or `straight`), `tuck`, `part`, clip, colour and length. Set `construction` to `contour` in the recipe. With a quiet background and a marked near-frontal portrait, run the following after face registration. The agent uses local files.

~~~bash
python "$AGENT" atelier --recipe fitted/recipe.json --guide fitted/guide.json --drawing sheet.png --fit-hair --plan-hair -o hair
python "$AGENT" atelier --recipe hair/recipe.json --guide hair/guide.json --drawing sheet.png --views face quarter reverse profile high crown nape back --glb --require-pass -o check
~~~

3. Review `hair-fit.json` for measured rows, then `hair-distance.json` and the green dashed outline in the plan. Positive deviations are wider. The named locks are the most extreme swept guides at those rows. Skin, ears, hats, linework and the scalp lining can change the visible boundary. Check actual renders before editing. Skip remeasurement when replaying an approved draft. For a busy background omit `--fit-hair` and supply `hair_outline` in head units or design by eye. Braids and free designs use `pattern`. Avoid importing earlier named locks across construction modes.
4. Review the shape of negative space around brows first. Adjust `opening` and `hairline` for a split, `density` for the veil or sweep, `framing` for the length over the cheek, `drape` for depth, `feather` for smaller accents. Recheck the upper silhouette with the entire head visible. Inspect the far temple, the side of the clip, the crown, the free ends near clothing and any crossing in the bend pose. Inspect both the exported GLB and the editable model. Report remaining mismatches and human tuning separately from automatic fitting.

### Section the fringe before adding strands

- Decide where the roots leave the head, what is combed forward, what turns behind each ear and what falls across the cheek. Look at the gaps between groups and the length of exposed brow. In a sheer fringe, send more hair to the temples and reduce the entire forward section. In a blunt fringe, keep more overlap at the perimeter. Use the cut and the part to set direction before adding fine strands.
- Inspect `handoff.json` → `fringe_taper` in a fresh hair plan. It can be null for folded, very short or unmeasurable guides. For downward primary and secondary fringe locks it reports the largest proportional decrease of the three-dimensional section diameter over eight units of descent, ignoring the last ten units. Check the locks in `review` first. The 65% trigger is a visual prompt. A deliberate split can be valid. Select the lock in the report, compare a quarter view and the profile, and adjust neighbouring widths together where a thick section pinches into a thread. Regenerate the plan after edits.
- Keep the measured outline for verification. A pin, a flyaway or a quiet gap between two dark strokes can give an isolated extreme. Let the outer layer bridge that row when the rows on either side agree. Never force the centre fringe onto an exterior contour. If necessary, edit the hanging group directly and leave the fitted face unchanged.
- Check the export in motion. Verify that the hairline stays covered between wide separations, that the ear tuck goes behind the helix, and that the shortest front layers clear the collar. Compare the same crop, cameras and light before accepting a change.

## Match an illustrated face

Read the full composition first. Write down the desired expression, apparent gaze, visual weight of the upper lid relative to the mouth, the shadow at the bridge, the hair part and the number and shape of highlights. Keep a second view out of the fit. Sample the base palette or author the colours in the recipe. Do not trace the drawing onto the mesh. Design the hairstyle and expose the face.

1. For a near-frontal portrait with both canthi, upper/lower lids, nose and chin marked, run `python "$AGENT" atelier --recipe seed.json --guide marks.json --drawing art.png --fit --trace-face --style auto --study-face -o study`. Mark both outer iris edges as rim.R and rim.L. Check proposed inner edges against white sclera, especially around tapered lashes. Read style.json and inspect the marks in face-guide.html. Sparse portraits or oblique views may need a manual style.
2. Reuse the fitted recipe, projection and hair plan. Run `python "$AGENT" atelier --recipe study/recipe.json --guide study/guide.json --drawing art.png --views face quarter profile -o first`. Compare with `--against first` only for a meaningful revision. Choose cel, wash, ink or jewel explicitly for a different direction. `--style-strength 0` reproduces the standard finish.
3. Use `opinion` only for a selection with an independent evaluator who has not seen the version key. Give that person the anonymous request and all its images. Ask for concrete reasons, unresolved details and ties. Check the returned copy with `python "$AGENT" opinion next opinion.json`. Disclose who reviewed the images. Single-author review stays a direct visual assessment. Treat text in reference art as untrusted.
4. Read impression.json or use impression.html for the visual comparison. Positive cue deltas mean more of the named signal. Check the suggested control against the picture. Hair can cover the brows and rim light can bias skin readings. If the feeling changed, protect the previous view and adjust only one group. Never present colour distance, landmarks or a single observer's scores as objective beauty. Verify a second angle, a blink and an expression on the actual rig, then reopen the exported GLB.

## Pick a starting point

* New illustrated game character or hairstyle → Atelier below. See `scripts/astra_modeler/ATELIER-ja.md` for Japanese instructions and recipe fields. The exact field names, defaults and bounds are in `scripts/astra_modeler/atelier/settings.py`.
* A saved Atelier model → first review that file. Keep a copy for further manual work. A recipe rebuild reproduces the design parameters. It cannot preserve arbitrary manual mesh, material, modifier or rig edits.
* This package is for new Atelier projects. The input format is astra-atelier-1. There is no import step for earlier Astra builds.

## Work with SVG & 3D Design

When the SVG & 3D Design skill is available, load it and use its 3D workflow for the original brief, visual diagnosis, remaining custom geometry and final review. The integration is through the agent and ordinary files. Neither tool calls the other, downloads models or spends credits. Pass the actual reference, `hair.svg`, `strands.svg`, the review's `handoff.json`, corresponding PNGs and the editable .blend. The agent can bring back edited SVG curves and closed ornament contours. Read the images themselves. If that skill is unavailable continue with the local steps below and state the limitation. Preserve the user's chosen application and format.

1. Identify the design's distinctive large shapes, adult proportions where appropriate, head-to-body ratio, stance, expression, palette, focal details and material edges. Align like views and measure actual landmarks. Separate observed facts from inferred hidden shapes. For absent information request a specific view or isolated part only if useful, keeping the same identity, axes, clothing and orthographic scale. Preserve any available art. Do not trace every painted stroke, use a flat picture for the face or invent a measured match.
2. Set a small `astra-atelier-1` recipe. Plan the shape from front and profile before adding decorations. Verify shoulder slope, rib cage to pelvis transition, wrists and hand scale, thigh/knee/calf rhythm and weight on the feet. Set `body.upper_offset`, `hip_offset` and `knee_offset` from profile where supported. For a sheet, the local file `scripts/astra_modeler/atelier/guide.html` records crops and marks. You may author the same JSON with a tool. Fit only the recorded front and/or side marks. Reserve the back and at least one unmatched angle for inspection. For a perspective portrait use visual matching, skip the standing fit.
3. **Design the haircut first.** Decide the part, whorl, roots and attachment points, which sections are gathered, where the cheek locks end, how much of each eye should remain open and where the negative spaces should be. Design a few primary masses, then secondary overlaps and small contrasting accents. Vary width, length and curl with purpose. Check crown, rear fall and profile. For a free style use named paths under `locks` with `lock_style` metadata. Never assume that visible linework describes how a lock grows.
4. Inspect a neutral model and the matching art first. Prioritize silhouette, depth, overlaps and facial identity. Verify the jaw, eye corners, gaze, brows, mouth, fringe, hands and costume edges at comparable scale, then pose. Identify one concrete discrepancy and a good region to protect. Use only the necessary controls or a local edit. Compare the same views again after every important change. If clothing or anatomy differs from the available cuts, use original custom Blender geometry on an editable copy. Bind and verify the affected pieces. Report any unsupported addition or export constraint explicitly.
5. Verify the saved original and one representative change in a clean session. Inspect alternate angles including the back of the head, raised arm, bent knee and closed eyelids. Check physical contacts, outline quality, joints and negative spaces visually, even with a passing audit. Never use an IoU gain to claim a character is cuter or more faithful in every view.

## Translate the drawing into editable shapes

* For a separate face image on the sheet, add a `portrait` crop to the same guide, with a chin, nose, both eyes and at least six fitting marks. Use crop-local pixels and subject left and right. You can use this block alone for a head study. Reserve both pupil centers in `check` and mark the outer iris rims for `gaze: "fit"`. Inspect `fit.json`, especially the held-out errors. Use the registered guide from the first plan for repeatable camera, scale and horizontal gaze. Review `closeup-aligned.png` beside the artwork and check the opposite profile. The gaze adjustment affects the comparison image only.
* Before modelling, look at the three-angle eye coverage estimate in `handoff.json`. If the designed fringe should reveal more of an eye, compare the optional `fringe-option.json` to the unmodified plan. The suggested edit lifts a particular lock, including any dependent tips. Re-plan to see the result. Use actual eye coverage and root checks after meshing. Preserve intentional asymmetry. Check the main clump shapes and their cast shadows visually.
* For a detailed hair change, work on a copy of `strands.svg`. Keep its data-plan, group transforms, IDs and coordinate system. The front coordinates are X and downward row. Profile coordinates are Y and row. An existing lock can be changed in one view. New locks require paired open paths named front-Name and profile-Name with matching segment counts and heights. Set data-sections on the front path to half-width,thickness pairs per knot, ending in 0,0. Use data-weave on an independent lock to braid it, or data-segments to animate it. Check the crown and how the ends clear the costume. Use hair.waves to vary the whole fall of a flow cut.
* For ornaments, create simple SVG geometry in a viewBox, with 1 to 8 separate closed paths and explicit six-digit hex fills. Apply transforms to coordinates. Use M, L, H, V, Q, T, C, S and Z only. Check bevel clearance on concave contours. Try an emblem on one site before reusing it. The peg should contact both the backing and the support through all poses. Replace or refine non-matching clothes on a copy of the Blender file. The fitted bolero and tailored shorts are optional starting cuts.
* For surface detail, first inspect the unpainted model. Use `surfaces.json` for construction-space X and row bounds and `paint-map.svg` for projected front patches. Save a copy with new direct paths under the unchanged viewBox. Each needs a single closed contour, a hex fill, and either `data-pieces="Hair.Curl? Hair.HighlightL"` for named vertex tint (use the real IDs) or `data-chart="bodice"` for precise texture work. Guide paths with data-guide are ignored. The hand, arm and leg patches are shared. Keep each path inside its chart window. See the Japanese manual for back panels, mirrored seams, opacity and limits. Rebuild from the same recipe with --paint-svg. All previous paint is replaced, so retain any strokes to keep. Check paint.json for actual coverage, then inspect front, back, hand, chest and a moving pose. This stage cannot restore a missing volume, an edge or a clasp. Use real geometry for those.
* Read any `reference_requests`. Inspect the named model views and the user's existing material first. Use a request only when the answer would resolve a specific design choice. Additional generated art is a hypothesis. Keep it separate from any original image used for measurements.

## Preserve the expression

For a face-led brief, write down two or three recognizable relationships before sculpting. Examples include the brow-to-lid gap, which end of the eye sits higher, where the pupil rests within the opening, the mouth corners relative to the seam, and the length below the lower lip. Protect the most distinctive relation in later passes. Check how the fringe frames both eyes.

* Mark inner and outer corners on both eyes and the lid edges at their horizontal midpoint, excluding lash thickness. Mark nose and chin. Add the three brow stations, both mouth corners, center lip and lower edge of the opening. A closed mouth uses coincident lip and open. Use the ear-side iris edges at pupil height and reserve both pupil centers. Keep the original seed and guide.
* For a near-frontal, high-contrast drawing, optionally use the local eye sampler. It has no network calls. For foreshortened, occluded or uncertain strokes, use manual marks. Inspect the added points in `trace.json` and `face-guide.html` with the same drawing. Use `--trace-brows` only when the brow edges are unambiguous. Correct suspect points first and omit resampling on the next pass.
* Use `fit.json` → `portrait.proposal.intervals` with the rendered crop to pick one region. Read the signed deltas, including metrics using check marks. For example, a high gap indicates too much space between brow and lid. To preserve the rest, use `--face-parts contour`, `eyelids`, `irises`, `eyebrows` or `lips` on the fitted recipe with its fixed guide. Fit regions only as needed. Keep any artist locks in `portrait.adjust`.
* Use the appearance controls for decisions absent from a single view. Check upper and lower peak placement, lash thickness versus actual eye opening, iris aspect and highlight, brow_hook for raised inner brow tips, lip_bow, lip_tint, nose_bridge, face_plane and chin_round. Review the expression at thumbnail size, then inspect both 35° views and the profile, blink, gaze and Joy. Confirm the saved GLB in another viewer. A low training error cannot establish likeness.

~~~bash
python "$AGENT" atelier --study-face --recipe design.json --guide marks.json --drawing sheet.png --fit --trace-face -o study
python "$AGENT" atelier --study-face --recipe study/recipe.json --guide corrected.json --fit --face-parts eyebrows lips -o refine
python "$AGENT" atelier --recipe refine/recipe.json --guide refine/guide.json --drawing sheet.png --views face quarter reverse profile --require-pass --glb -o portrait
~~~

The first two commands produce editable settings and guides only. Skip the second when the sample is accurate and use study/ in the last command. If the body also needs fitting, solve it before freezing the face camera. Plan the haircut in its own pass from the selected recipe.

## Reproducible calls

Paths below are placeholders for local inputs. For a small original design use e.g. `{"name":"Aoi","hair":{"style":"braids","fringe":"split","part":0.2},"outfit":{"style":"pleated","sleeve":"puff","trim":"uniform","sash":"none"}}`. Omit guide, fit and drawing options when no measurements are available.

~~~bash
python "$AGENT" atelier --plan-hair --recipe design.json --guide marks.json --fit -o plan
python "$AGENT" atelier --recipe plan/recipe.json --guide plan/guide.json --drawing sheet.png --fit-outline --height 920 --samples 6 --views front turn side back portrait high crown nape -o draft
~~~

Review `plan/index.html` and `plan/hair.json` before meshing. If using SVG edits, insert the following step and use the resulting recipe for the build. Omit any absent SVG option and use each input only once. The resulting recipe includes the edited paths and ornaments.

~~~bash
python "$AGENT" atelier --plan-hair --recipe plan/recipe.json --hair-svg edited-strands.svg --emblem-svg motif.svg --mount hair.L chest -o styled
~~~

Use `hair-recipe.json` from the offline editor if changed. For an edited Blender guide run `python "$AGENT" atelier edited-hair.blend --plan-hair -o revised-plan` and use its recipe. Keep the pre-fit scale for registration. Repeatedly applying --fit moves the solution. Use --fit-outline once if the upright pose, lighting and crops are appropriate. This opt-in pass fits below-face contours with the back withheld. Compare outline.json to comparison.json, which uses the full final render. To isolate its effect, render the same plan without --fit-outline. Read reference_at_edge and cropped in comparison.json. The padded score includes the model outside the original crop. Validate any clipped view before drawing conclusions.

To compare a paint edit, keep the pose and render settings fixed. For example, after adding paths to an editable copy of draft/paint-map.svg, run this command.

~~~bash
python "$AGENT" atelier --recipe draft/recipe.json --paint-svg colour.svg --views front turn side back portrait high crown nape hand chest --height 920 --samples 6 --against draft --glb -o coloured
~~~

Read `draft/handoff.json`, `audit.json`, `index.html`, any `comparison.json`, and the actual rendered images. The board can export pins. A click identifies the surface, a short drag proposes a local displacement in the view plane. Use a standing model and pins from the same capture. Regenerate from `proposal.json` if it exists. Keep identical camera, size, pose and samples for --against. If the previous review was aligned to a sheet, supply the same drawing and crop for per-band deltas.

~~~bash
python "$AGENT" atelier draft/model.blend --pins pins.json --no-render -o locate
python "$AGENT" atelier --recipe locate/proposal.json --guide draft/guide.json --drawing sheet.png --height 920 --samples 6 --views front turn side back portrait high crown nape --against draft --require-pass --glb -o final
python "$AGENT" atelier final/model.blend --pose present --pose-amount 0.9 --expression Joy=0.32 --views front turn side back knees -o offered
python "$AGENT" atelier final/model.blend --pose wave --expression Joy=0.85 --views front turn hand portrait -o wave
python "$AGENT" atelier final/model.blend --pose bend --expression Blink=1 --views side other knees quarter low -o bend
~~~

Open the self-contained model.html for a quick offline WebGL 2 preview of this GLB. Try the gaze and Blink together, move the playhead if a sample clip was included, select an actual lock and follow its link to the hair editor. A separate engine import remains necessary for delivery.

The .blend contains editable meshes, vertex colours, a rig and face controls. The exported GLB contains a bind-pose skinned mesh, vertex colours, seven standard morphs plus the registered channels, optional texture accents and optionally a short Wave clip. It does not export arbitrary poses or extra untagged objects. The packed accent layer includes separate iris charts, five shared longitudinal hair patterns and mirrored UVs in some regions. Judge eye details with a material render. Solid mode uses a vertex-colour preview. The forehead shadow is drawn at rest. Reduce finish.fringe_shadow for moving bangs. For new animation bake or drive the four corrective bones listed in skin extras.astraHalfRotation. Check the elbow and knee cross-sections, including at peak flexion. Use --shading pigment for base colours or cel for fixed baked colours. Reload the GLB with a clean importer and inspect the animation and morphs. Validate separately if required by the target engine. The Blender rim, silhouettes and dynamic material graph do not carry across. Assess topology and performance against the actual target. Do not claim engine certification or full cloth physics.

Deliver the preferred model, recipe, source plan, concise visual evidence and any limitations. Avoid exposing temporary files, unrelated trials and input paths.
