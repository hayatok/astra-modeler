// SPDX-License-Identifier: GPL-3.0-or-later
// Astra exports cel colour in linear COLOR_0. The brush is a conventional sRGB texture.
shader_type spatial;
render_mode unshaded, cull_back;

uniform sampler2D brush : source_color, filter_linear_mipmap, repeat_disable, hint_default_white;
uniform float rim_strength : hint_range(0.0, 0.25, 0.005) = 0.0;

vec3 to_linear(vec3 c) {
	return mix(pow((c + 0.055) / 1.055, vec3(2.4)), c / 12.92, lessThanEqual(c, vec3(0.04045)));
}

vec3 to_srgb(vec3 c) {
	return mix(1.055 * pow(max(c, vec3(0.0)), vec3(1.0/2.4)) - 0.055, 12.92 * c,
		lessThanEqual(c, vec3(0.0031308)));
}

void fragment() {
	vec3 tint = texture(brush, UV).rgb;
	vec3 c = COLOR.rgb * (OUTPUT_IS_SRGB ? to_linear(tint) : tint);
	float edge = pow(1.0 - max(0.0, dot(NORMAL, VIEW)), 4.0);
	c += rim_strength * edge * smoothstep(-0.12, 0.9, dot(NORMAL, vec3(-0.78, 0.56, -0.28)))
		* vec3(1.0, 0.84, 0.65);
	ALBEDO = OUTPUT_IS_SRGB ? to_srgb(c) : c;
}
