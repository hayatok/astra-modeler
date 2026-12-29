// SPDX-License-Identifier: GPL-3.0-or-later
// A skinned back-face pass with a cap on its projected thickness.
shader_type spatial;
render_mode unshaded, cull_front, shadows_disabled;

uniform float width_mm : hint_range(0.0, 2.0, 0.02) = 0.56;
uniform float max_pixels : hint_range(0.0, 5.0, 0.1) = 1.42;

void vertex() {
	vec4 p = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	vec3 n = normalize(MODELVIEW_NORMAL_MATRIX * NORMAL);
	vec4 a = PROJECTION_MATRIX * p;
	vec4 b = PROJECTION_MATRIX * (p + vec4(n.xy, 0.0, 0.0) * (width_mm * 0.001));
	vec2 dp = (b.xy - a.xy) / max(a.w, 0.00001) * VIEWPORT_SIZE * 0.5;
	float amount = min(1.0, max_pixels / max(length(dp), 0.0001));
	p.xy += n.xy * amount * (width_mm * 0.001);
	// Put outlines of fine detail behind the underlying cheek and eyelids.
	p.z -= 0.00125;
	POSITION = PROJECTION_MATRIX * p;
}

void fragment() {
	vec3 c = vec3(0.032, 0.009, 0.023) + COLOR.rgb * vec3(0.145, 0.063, 0.066);
	ALBEDO = OUTPUT_IS_SRGB ? 1.055 * pow(c, vec3(1.0/2.4)) - 0.055 : c;
}
