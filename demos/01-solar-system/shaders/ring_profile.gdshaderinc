// Ring colour and opacity by distance from the planet centre in planet radii. Shared by the ring
// mesh and by the shadow the rings cast on the planet, so that the two always agree.
// Needs: ring_texture, has_ring, ring_inner, ring_outer, noise.gdshaderinc.

vec4 ring_profile(float r) {
	float u = (r - ring_inner) / (ring_outer - ring_inner);
	float inside = step(0.0, u) * step(u, 1.0);
	if (has_ring) {
		vec4 strip = textureLod(ring_texture, vec2(clamp(u, 0.0, 1.0), 0.5), 0.0);
		return vec4(strip.rgb, strip.a * inside);
	}
	// Fallback: thin C ring, dense B ring, Cassini division, A ring with the Encke gap.
	float c_ring = 0.18 * smoothstep(0.0, 0.03, u) * (1.0 - smoothstep(0.24, 0.27, u));
	float b_ring = 0.92 * smoothstep(0.25, 0.29, u) * (1.0 - smoothstep(0.635, 0.645, u));
	float a_ring = 0.7 * smoothstep(0.705, 0.715, u) * (1.0 - smoothstep(0.97, 0.99, u));
	a_ring *= 1.0 - 0.85 * (smoothstep(0.885, 0.89, u) - smoothstep(0.9, 0.905, u));
	float grooves = fbm(vec3(u * 70.0, 2.0, 5.0), 3);
	float alpha = (c_ring + b_ring + a_ring) * (0.6 + 0.6 * grooves) * inside;
	return vec4(vec3(0.75 + 0.4 * grooves), clamp(alpha, 0.0, 1.0));
}
