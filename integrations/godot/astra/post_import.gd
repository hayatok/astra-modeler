# SPDX-License-Identifier: GPL-3.0-or-later
## Select as the Import Script of the exported GLB and reimport.
@tool
extends EditorScenePostImport

const Atelier := preload("atelier.gd")


func _post_import(scene: Node) -> Object:
	var changed := Atelier.apply_to(scene)
	if not changed:
		push_warning("No matching Astra Atelier / cel material in " + get_source_file())
	return scene
