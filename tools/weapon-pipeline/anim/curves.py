"""Scalar functions of time (seconds) from which all motion is composed. Pure Python, no Blender."""
import math


# ---- easings: map 0..1 to 0..1 ----------------------------------------------------------------
def smooth(x):
    """Smoothstep: soft start and stop."""
    return x * x * (3 - 2 * x)


def fast_in(x):
    """Accelerates into the end: a spring-driven part that is stopped by a hard wall."""
    return x * x


def fast_out(x):
    """Leaves at full speed and decelerates (cubic)."""
    return 1 - (1 - x) ** 3


def heave(x):
    """Quick build-up, long deceleration: a part pulled against a spring."""
    return smooth(1 - (1 - x) ** 1.8)


def track(*keys):
    """Keyed curve. Each key is (time, value[, easing of the segment that ENDS at this key]); holds outside."""
    times = [k[0] for k in keys]
    if times != sorted(times):
        raise ValueError(f"keys out of order: {times}")

    def curve(t):
        if t <= times[0]:
            return keys[0][1]
        for a, b in zip(keys, keys[1:]):
            if t <= b[0]:
                ease = b[2] if len(b) > 2 else smooth
                return a[1] + (b[1] - a[1]) * ease((t - a[0]) / (b[0] - a[0]))
        return keys[-1][1]
    return curve


def kick(peak, peak_time, damping, start=0.0):
    """Answer of a damped spring to a blow at `start`: 0 at the blow, `peak` after `peak_time`, then it settles.

    damping < 1 swings through zero once or more; 0.5 undershoots by 16 %, 0.7 by 5 %.
    """
    root = math.sqrt(1 - damping ** 2)
    wd = math.acos(damping) / peak_time          # damped angular frequency that puts the maximum at peak_time
    decay = wd * damping / root
    scale = peak / (math.exp(-decay * peak_time) * math.sin(wd * peak_time))

    def curve(t):
        t -= start
        return scale * math.exp(-decay * t) * math.sin(wd * t) if t > 0 else 0.0
    return curve


def follow(target, duration, hz, damping, blows=(), rate=1920):
    """A mass on a spring that chases `target(t)`; blows are (time, velocity change).

    This is what makes a weapon look held instead of keyframed: it lags behind the intended pose, overshoots it,
    and answers every impact with a decaying wobble, with continuous velocity throughout.
    """
    w, dt = 2 * math.pi * hz, 1 / rate
    x, v, values, pending = target(0.0), 0.0, [target(0.0)], sorted(blows)
    for i in range(round(duration * rate) + 1):
        t = i * dt
        while pending and pending[0][0] <= t:
            v += pending.pop(0)[1]
        v += (w * w * (target(t) - x) - 2 * damping * w * v) * dt
        x += v * dt
        values.append(x)

    def curve(t):
        i = min(max(t, 0.0), duration) * rate
        k = int(i)
        return values[k] + (values[k + 1] - values[k]) * (i - k)
    return curve


def fade_out(end, length):
    """1, then a smooth fall to exactly 0 over the last `length` seconds: lets a spring end precisely at rest."""
    return track((end - length, 1.0), (end, 0.0))
