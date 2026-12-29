# SPDX-License-Identifier: GPL-3.0-or-later
## Test the delivered scene in Godot. The same script also checks an imported PackedScene.
## Pass an output folder followed by GLB paths. Use res:// paths to test a post-import.
extends SceneTree

const Atelier := preload("res://astra/atelier.gd")
const HalfBends := preload("res://astra/half_bends.gd")
const CHANNELS := ["Joy", "Blink", "Resolve", "Concern", "Look.L", "Look.R", "Rest"]
const BENDS := {
	"Forearm.L": "ElbowArc.L", "Forearm.R": "ElbowArc.R",
	"Shin.L": "KneeArc.L", "Shin.R": "KneeArc.R"
}

var failures: Array[String] = []
var camera: Camera3D
var output: String
var renderer: String


func _initialize() -> void:
	run.call_deferred()


func check(condition: bool, label: String) -> void:
	if not condition:
		failures.append(label)
		printerr("FAILED ", label)


func capture(prefix: String, label: String, height: float, yaw: float, distance: float) -> void:
	if renderer == "headless":
		return
	var at := Vector3(0.0, height, 0.0)
	camera.position = at + Vector3(2 * sin(yaw), 0.02, 2 * cos(yaw))
	camera.look_at(at, Vector3.UP)
	camera.size = distance
	await process_frame
	await RenderingServer.frame_post_draw
	var shot := root.get_texture().get_image()
	check(shot.save_png(prefix + "-" + label + ".png") == OK, "save viewport")


func load_character(path: String) -> Node:
	if path.begins_with("res://"):
		var scene := load(path) as PackedScene
		return scene.instantiate() if scene else null
	var reader := GLTFDocument.new()
	var data := GLTFState.new()
	if reader.append_from_file(path, data) != OK:
		return null
	return reader.generate_scene(data, 60)


func inspect(path: String) -> Dictionary:
	var avatar := load_character(path)
	if avatar == null:
		check(false, path)
		return {}
	root.add_child(avatar)
	var children := avatar.find_children("*", "MeshInstance3D", true, false)
	check(children.size() == 1, "one mesh")
	var obj: MeshInstance3D = children[0]
	var arm: Skeleton3D = avatar.find_children("*", "Skeleton3D", true, false)[0]
	var ap: AnimationPlayer = avatar.find_children("*", "AnimationPlayer", true, false)[0]
	var direct := not path.begins_with("res://")
	var paint_before := obj.get_active_material(0)
	var first_colour: bool = paint_before.vertex_color_use_as_albedo if paint_before is BaseMaterial3D else true
	var changed := Atelier.apply_to(avatar)
	check(changed == (1 if direct else 0), "material application")
	check(Atelier.apply_to(avatar) == 0, "apply once")
	check(obj.get_active_material(0) is ShaderMaterial, "imported material")
	var paint := obj.get_active_material(0) as ShaderMaterial
	if not paint:
		avatar.free()
		return {}
	check(paint.shader == Atelier.CEL, "colour shader")
	check(paint.next_pass is ShaderMaterial and paint.next_pass.shader == Atelier.INK, "outlines")
	var brush: Texture2D = paint.get_shader_parameter("brush")
	check(brush != null and brush.get_size() == Vector2(1024, 1024), "paint chart")
	var subject: String = obj.name
	var filename := output.path_join(subject)
	var joints := arm.get_bone_count()
	var raw := obj.mesh as ArrayMesh
	var vertices := raw.surface_get_array_len(0)
	var triangles := raw.surface_get_array_index_len(0) / 3
	check(obj.mesh.get_surface_count() == 1, "one draw surface")
	check(arm.get_bone_count() == obj.skin.get_bind_count() and joints >= 60, "skin")
	check(obj.get_blend_shape_count() == 7, "target count")
	for key in CHANNELS:
		check(obj.find_blend_shape_by_name(key) >= 0, "shape " + key)
	check(ap.has_animation("Wave") and abs(ap.get_animation("Wave").length - 3.2) < 1e-5, "animation")
	ap.play("Wave")
	var wrist := arm.find_bone("Hand.R")
	var neutral := arm.get_bone_global_pose(wrist).origin
	var response := {}
	var head := arm.get_bone_global_rest(arm.find_bone("Head")).origin.y
	var height := obj.mesh.get_aabb().end.y
	for tick in [0, 105, 129, 246, 271, 320]:
		ap.seek(tick / 100.0, true)
		var hand := arm.get_bone_global_pose(wrist).origin
		var joy := obj.get_blend_shape_value(obj.find_blend_shape_by_name("Joy"))
		var blink := obj.get_blend_shape_value(obj.find_blend_shape_by_name("Blink"))
		var lift := hand.y - neutral.y
		response[str(tick)] = [lift, joy, blink]
		if tick in [0, 320]:
			check(hand.distance_to(neutral) < 0.0002, "neutral wrist")
			check(abs(joy) + abs(blink) < 0.0005, "face reset")
		elif tick in [105, 129, 246]:
			check(lift > 0.21 and joy > 0.77, "wave")
		elif tick == 271:
			check(blink > 0.98, "blink")
		if renderer != "headless":
			ap.pause()
			if tick == 105:
				await capture(filename, "wave", height * 0.5, 0.16, height * 1.13)
				await capture(filename, "face", head + 0.04, 0.52, 0.448)
			elif tick == 271:
				await capture(filename, "blink", head + 0.04, -0.32, 0.448)
			ap.play("Wave")
	ap.stop()
	# Exercise a new, unbaked action, starting with the four helpers at rest.
	arm.reset_bone_poses()
	var modifier := HalfBends.new()
	arm.add_child(modifier)
	for key in BENDS:
		var id := arm.find_bone(key)
		var bent := arm.get_bone_pose_rotation(id) * Quaternion(Vector3.RIGHT, 1.4)
		arm.set_bone_pose_rotation(id, bent.normalized())
	modifier._process_modification()
	for key in BENDS:
		var i := arm.find_bone(BENDS[key])
		var rest := arm.get_bone_rest(i).basis.orthonormalized().get_rotation_quaternion()
		var error := rest.angle_to(arm.get_bone_pose_rotation(i))
		check(abs(error - 0.7) < 0.0003, key + " half bend")
	avatar.free()
	print("ENGINE ", subject, " ", joints, " bones ", triangles, " triangles")
	return {"name":subject, "imported_by_editor":not direct, "vertex_flag_initial": first_colour,
		"triangles":triangles, "vertices":vertices, "joints":joints, "wave":response,
		"glb_sha256":FileAccess.get_sha256(path)}


func run() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() < 2 or not DirAccess.dir_exists_absolute(args[0]):
		printerr("Provide an existing output directory, then at least one .glb file")
		quit(1)
		return
	output = args[0]
	renderer = "headless" if DisplayServer.get_name() == "headless" else RenderingServer.get_current_rendering_method()
	var results := []
	if renderer != "headless":
		camera = Camera3D.new()
		camera.projection = Camera3D.PROJECTION_ORTHOGONAL
		root.add_child(camera)
		camera.current = true
		var world := WorldEnvironment.new()
		world.environment = Environment.new()
		world.environment.background_mode = Environment.BG_COLOR
		world.environment.background_color = Color("#f9f7f2")
		root.add_child(world)
		root.msaa_3d = Viewport.MSAA_4X
	for path in args.slice(1):
		results.append(await inspect(path))
	var report := {"godot":Engine.get_version_info().string, "renderer":renderer, "checks":results, "failures":failures}
	var file := FileAccess.open(output.path_join("checks.json"), FileAccess.WRITE)
	file.store_string(JSON.stringify(report, "  ") + "\n")
	file.close()
	if failures.is_empty():
		print("ATELIER GODOT PASS ", renderer)
	quit(0 if failures.is_empty() else 1)
