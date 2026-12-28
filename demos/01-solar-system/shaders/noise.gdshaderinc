// Cheap 3D value noise for the procedural fallbacks and the Sun's corona.

float hash13(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.zyx + 31.32);
	return fract((p.x + p.y) * p.z);
}

float value_noise(vec3 p) {
	vec3 cell = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(mix(hash13(cell), hash13(cell + vec3(1.0, 0.0, 0.0)), f.x),
			mix(hash13(cell + vec3(0.0, 1.0, 0.0)), hash13(cell + vec3(1.0, 1.0, 0.0)), f.x), f.y),
		mix(mix(hash13(cell + vec3(0.0, 0.0, 1.0)), hash13(cell + vec3(1.0, 0.0, 1.0)), f.x),
			mix(hash13(cell + vec3(0.0, 1.0, 1.0)), hash13(cell + vec3(1.0, 1.0, 1.0)), f.x), f.y),
		f.z);
}

// Fractal noise, roughly 0..1 with a mean of 0.5.
float fbm(vec3 p, int octaves) {
	float sum = 0.0;
	float weight = 0.5;
	for (int i = 0; i < octaves; i++) {
		sum += weight * value_noise(p);
		p = p * 2.03 + 17.1;
		weight *= 0.5;
	}
	return sum / (1.0 - weight * 2.0 + 0.0001);
}
