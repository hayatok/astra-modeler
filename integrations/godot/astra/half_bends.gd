# SPDX-License-Identifier: GPL-3.0-or-later
## Optional modifier for new motions. The Wave clip already includes these tracks.
## Attach as the last modifier under the original Skeleton3D, after any IK.
@tool
extends SkeletonModifier3D


func _process_modification() -> void:
	var skel := get_skeleton()
	if skel == null:
		return
	for side in [".L", ".R"]:
		_follow(skel, "UpperArm" + side, "ShoulderArc" + side)
		_follow(skel, "Forearm" + side, "ElbowArc" + side)
		_follow(skel, "Shin" + side, "KneeArc" + side)


static func _follow(skel: Skeleton3D, source: String, target: String) -> void:
	var driver := skel.find_bone(source)
	var helper := skel.find_bone(target)
	if driver < 0 or helper < 0:
		return
	# The two bones in an unmodified Astra rig are siblings in the same bind frame.
	if skel.get_bone_parent(driver) != skel.get_bone_parent(helper):
		return
	var rest := skel.get_bone_rest(driver)
	if not rest.is_equal_approx(skel.get_bone_rest(helper)):
		return
	var start := rest.basis.orthonormalized().get_rotation_quaternion()
	var end := skel.get_bone_pose_rotation(driver).normalized()
	skel.set_bone_pose_rotation(helper, start.slerp(end, 0.5).normalized())
