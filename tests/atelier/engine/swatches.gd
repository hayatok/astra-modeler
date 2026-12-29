# SPDX-License-Identifier: GPL-3.0-or-later
## Check linear COLOR_0 multiplied by an sRGB atlas via a real rendered frame.
extends SceneTree

const Atelier = preload("res://astra/atelier.gd")
const STREAM := [
	[Color8(153, 51, 11), Color8(115, 245, 235)],
	[Color8(223, 162, 100), Color8(247, 196, 157)],
	[Color8(27, 83, 163), Color8(240, 207, 251)],
	[Color8(9, 32, 5), Color8(255, 255, 255)],
	[Color8(15, 36, 42), Color8(231, 90, 252)]
]


func _initialize() -> void:
	test.call_deferred()


func sample(which: int) -> MeshInstance3D:
	var obj := MeshInstance3D.new()
	var quad := ArrayMesh.new()
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = PackedVector3Array([
		Vector3(-0.48, 1, 0), Vector3(0.48, 1, 0), Vector3(0.48, -1, 0), Vector3(-0.48, -1, 0)
	])
	arrays[Mesh.ARRAY_INDEX] = PackedInt32Array([0, 1, 2, 2, 3, 0])
	var colours := PackedColorArray()
	colours.resize(4)
	colours.fill(STREAM[which][0])
	arrays[Mesh.ARRAY_COLOR] = colours
	var uv := PackedVector2Array()
	uv.resize(4)
	uv.fill(Vector2(0.5, 0.5))
	arrays[Mesh.ARRAY_TEX_UV] = uv
	quad.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	var unlit := StandardMaterial3D.new()
	unlit.resource_name = "Atelier / cel"
	unlit.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	if which != 3:
		var brush := Image.create(8, 8, true, Image.FORMAT_RGB8)
		brush.fill(STREAM[which][1])
		brush.generate_mipmaps()
		unlit.albedo_texture = ImageTexture.create_from_image(brush)
	quad.surface_set_material(0, unlit)
	obj.mesh = quad
	obj.position.x = which - 2
	root.add_child(obj)
	return obj


func test() -> void:
	var camera := Camera3D.new()
	camera.keep_aspect = Camera3D.KEEP_WIDTH
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = 5.0
	camera.position.z = 2.0
	root.add_child(camera)
	camera.current = true
	for i in range(5):
		var plate := sample(i)
		if Atelier.apply_to(plate, 0.0, 0.0) != 1 or Atelier.apply_to(plate) != 0:
			printerr("Unexpected material count")
			quit(1)
			return
	await process_frame
	await RenderingServer.frame_post_draw
	var pic := root.get_texture().get_image()
	var values := []
	var biggest := 0
	for i in range(5):
		var x := roundi((i + 0.5) * pic.get_width() / 5.0)
		var actual := pic.get_pixel(x, floori(pic.get_height() / 2.0))
		var goal: Color = (STREAM[i][0] * STREAM[i][1].srgb_to_linear()).linear_to_srgb()
		var err := maxi(absi(actual.r8 - goal.r8), maxi(absi(actual.g8 - goal.g8), absi(actual.b8 - goal.b8)))
		biggest = maxi(biggest, err)
		values.append([actual.to_html(false), goal.to_html(false), err])
	print("COLOR ", RenderingServer.get_current_rendering_method(), " ", JSON.stringify(values))
	print("MAX ERROR ", biggest, " of 255")
	quit(0 if biggest <= 3 else 1)
