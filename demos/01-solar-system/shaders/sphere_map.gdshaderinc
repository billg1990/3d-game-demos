// Equirectangular lookup computed per pixel from the direction on the unit sphere. Compared with
// the mesh UVs this has no zigzag at the poles, where a UV sphere's triangles collapse.

// Same layout as SphereMesh: u = 0 at +Z, 0.25 at +X; v = 0 at the north pole.
vec2 sphere_uv(vec3 n) {
	return vec2(fract(atan(n.x, n.z) / TAU), acos(clamp(n.y, -1.0, 1.0)) / PI);
}

// Derivative of the longitude without the jump at the seam, which would pick the smallest mip.
vec2 unwrap(vec2 d) {
	return vec2(d.x - round(d.x), d.y);
}

vec4 sample_sphere(sampler2D map, vec2 uv, vec2 dx, vec2 dy) {
	// The textures repeat for the seam; keep the pole rows from blending with the opposite pole.
	float edge = 0.5 / float(textureSize(map, 0).y);
	return textureGrad(map, vec2(uv.x, clamp(uv.y, edge, 1.0 - edge)), dx, dy);
}
