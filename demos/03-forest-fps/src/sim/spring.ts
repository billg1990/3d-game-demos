/** A critically damped spring that returns to zero, integrated exactly (stable for any step). */
export interface Spring {
  value: number;
  velocity: number;
}

/** Advances the spring by `dt` seconds. `omega` is its stiffness in rad/s: bigger is quicker. */
export function stepSpring(spring: Spring, omega: number, dt: number): void {
  const decay = Math.exp(-omega * dt);
  const drive = (spring.velocity + omega * spring.value) * dt;
  spring.value = (spring.value + drive) * decay;
  spring.velocity = (spring.velocity - omega * drive) * decay;
  if (Math.abs(spring.value) < 1e-7 && Math.abs(spring.velocity) < 1e-6) {
    spring.value = 0;
    spring.velocity = 0;
  }
}
