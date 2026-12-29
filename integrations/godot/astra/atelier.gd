# SPDX-License-Identifier: GPL-3.0-or-later
## Apply the optional game material only on Astra's cel export.
## Runtime example: preload("res://astra/atelier.gd").apply_to(character)
extends RefCounted

const CEL := preload("cel.gdshader")
const INK := preload("ink.gdshader")


static func apply_to(scene: Node, width_mm := 0.56, rim_strength := 0.055) -> int:
	var count := 0
	if scene is MeshInstance3D:
		count += _paint(scene, width_mm, rim_strength)
	for instance in scene.find_children("*", "MeshInstance3D", true, false):
		count += _paint(instance, width_mm, rim_strength)
	return count


static func _paint(instance: MeshInstance3D, width: float, rim: float) -> int:
	var count := 0
	var mesh := instance.mesh
	if mesh == null or instance.material_override:
		return 0
	for i in range(mesh.get_surface_count()):
		var source := instance.get_active_material(i) as BaseMaterial3D
		if source == null or source.resource_name != "Atelier / cel":
			continue
		if mesh is ArrayMesh and not (mesh.surface_get_format(i) & Mesh.ARRAY_FORMAT_COLOR):
			push_warning("Atelier needs COLOR_0 to recover the painted colours.")
			continue
		var paint := ShaderMaterial.new()
		paint.resource_name = "Astra Cel"
		paint.shader = CEL
		if source.albedo_texture:
			paint.set_shader_parameter("brush", source.albedo_texture)
		paint.set_shader_parameter("rim_strength", clampf(rim, 0.0, 0.25))
		if width > 0.0:
			var ink := ShaderMaterial.new()
			ink.resource_name = "Astra Ink"
			ink.shader = INK
			ink.set_shader_parameter("width_mm", clampf(width, 0.0, 2.0))
			paint.next_pass = ink
		# Keep the imported mesh and its shared material unmodified.
		instance.set_surface_override_material(i, paint)
		count += 1
	return count
