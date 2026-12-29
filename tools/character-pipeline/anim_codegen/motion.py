"""The clips, written as code. Every clip is a function time -> dict of channel values that rigpose.Rig.solve understands.

Loops (idle, walk, run, fall) are functions of phase and therefore periodic by construction.
One-shots (jump_start, land, attack_1, attack_2) are per-channel key lists with monotone cubic easing (PCHIP), which
gives slow-in/slow-out at every extreme without overshoot. Overlap comes from staggering keys per channel.

Channels (angles in degrees, metres; +yaw left, +pitch forward lean, +roll left side up)
  p_*  pelvis offset f/l/u and yaw/pitch/roll      c_*  chest aim          h_*  head aim   (all in world axes)
  lf_*, rf_*  foot: f/l = where the flat foot's ankle is on the ground, u = lift, yaw,
              pitch (+ heel up about the ball, - toes up about the heel), toe = pitch of the toe joint, knee = knee-out yaw
  la_*, ra_*  arm FK: swing (forward +), abd, twist (inward +), flex, pron, wflex, wdev; shrug, prot = collar bone
              arm IK (ik=1): az/el/reach = wrist position seen from the shoulder in chest space,
              pole = elbow direction, degrees from straight back towards the character's right
  b_az, b_el, b_roll  sword direction in world axes; roll 0 = cutting edge down, 90 = edge to the left, -90 = to the right
"""
import numpy as np
from scipy.interpolate import PchipInterpolator, CubicSpline

FPS = 30
F = 1 / FPS     # one frame
TAU = 2 * np.pi

BASE = dict(
    p_f=0, p_l=0, p_u=0, p_yaw=0, p_pitch=0, p_roll=0, c_yaw=0, c_pitch=0, c_roll=0, h_yaw=0, h_pitch=0, h_roll=0,
    lf_f=0, lf_l=.09, lf_u=0, lf_yaw=0, lf_pitch=0, lf_roll=0, lf_toe=0, lf_knee=0,
    rf_f=0, rf_l=-.09, rf_u=0, rf_yaw=0, rf_pitch=0, rf_roll=0, rf_toe=0, rf_knee=0,
    la_ik=0, la_shrug=-4, la_prot=0, la_swing=0, la_abd=10, la_twist=10, la_flex=20, la_pron=15, la_wflex=5, la_wdev=0,
    ra_ik=0, ra_shrug=-4, ra_prot=0, ra_swing=0, ra_abd=10, ra_twist=10, ra_flex=20, ra_pron=15, ra_wflex=0, ra_wdev=0,
    ra_az=-10, ra_el=-70, ra_reach=.9, ra_pole=0, b_az=0, b_el=0, b_roll=0,
    grip_L=0, grip_R=1, fing_L=0)


def cyc(t, amp, peak, harm=1):
    """Cosine of phase t (0..1) with its maximum at phase `peak`."""
    return amp * np.cos(TAU * harm * (t - peak))


def periodic(knots):
    """Smooth periodic curve through (phase, value) knots."""
    k = np.array(sorted(knots), float)
    x, y = np.append(k[:, 0], k[0, 0] + 1), np.append(k[:, 1], k[0, 1])
    s = CubicSpline(x, y, bc_type="periodic")
    return lambda p: float(s((p - x[0]) % 1 + x[0]))


def smooth(a, b, x):
    x = np.clip((x - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


class Clip:
    def __init__(self, name, length, fn, loop=False, speed=None, markers=None, notes=""):
        self.name, self.length, self.fn, self.loop = name, length, fn, loop
        self.speed, self.markers, self.notes = speed, markers or {}, notes

    @property
    def frames(self):
        n = self.length * FPS
        assert abs(n - round(n)) < 1e-6, self.name
        return int(round(n))

    def at(self, t):
        c = dict(BASE)
        c.update(self.fn(t))
        return c


# ------------------------------------------------------------------------------------------------------ sword carriage
def carry(b_az, b_el, b_roll, az, el, reach, pole, shrug=-5, prot=0):
    """Low trailing guard: the arm hangs beside the hip, palm forward, and the blade points down, out and back.  That way
    its flat faces a camera behind the character and the whole blade stays outside the body's outline.
    pole = direction of the elbow, degrees from straight back (0) towards the character's right (90)."""
    return dict(ra_ik=1, ra_shrug=shrug, ra_prot=prot, ra_az=az, ra_el=el, ra_reach=reach, ra_pole=pole, b_az=b_az, b_el=b_el, b_roll=b_roll)


# ---------------------------------------------------------------------------------------------------------------- idle
IDLE_T = 3.6


def idle(t):
    p = t / IDLE_T
    br = cyc(p, 1, .30) + .18 * cyc(p, 1, .62, 2)          # breathing, slightly uneven
    sway = cyc(p, 1, .55) + .25 * cyc(p, 1, .1, 2)         # weight shift, out of step with the breath
    c = dict(
        p_f=-.035 + .007 * cyc(p, 1, .8), p_l=.010 + .024 * sway, p_u=-.054 + .007 * br - .004 * sway,
        p_yaw=-16 + 2.2 * sway, p_pitch=3, p_roll=-1.0 + 2.2 * sway,
        c_yaw=-12 + 2.0 * cyc(p, 1, .63), c_pitch=5 - 2.8 * br, c_roll=.5 - 1.6 * cyc(p, 1, .60),
        h_yaw=-1 + 3.0 * cyc(p, 1, .75) + 1.5 * cyc(p, 1, .2, 2), h_pitch=2 - 1.3 * cyc(p, 1, .42), h_roll=1.0 * cyc(p, 1, .7),
        lf_f=.14, lf_l=.150, lf_yaw=8, rf_f=-.16, rf_l=-.150, rf_yaw=-40,
        la_shrug=-5 + 3 * cyc(p, 1, .34), la_prot=2, la_swing=2 + 2.4 * cyc(p, 1, .5), la_abd=25 + 2.0 * cyc(p, 1, .38),
        la_twist=8, la_flex=28 + 4.5 * cyc(p, 1, .48), la_pron=22, la_wflex=8 + 4 * cyc(p, 1, .58), fing_L=6 * cyc(p, 1, .66),
        **carry(-118 + 2.0 * cyc(p, 1, .7), -28 + 2.2 * cyc(p, 1, .60), 9, -68.5, -60.6 + 1.0 * cyc(p, 1, .42),
                .958 - .006 * cyc(p, 1, .4), -11, shrug=-5 + 2.6 * cyc(p, 1, .34), prot=-2))
    return c


# --------------------------------------------------------------------------------------------------------------- gaits
def gait_foot(p, T, v, duty, f0, lat, yaw, pitch_knots, toe_knots, lift_knots, fwd_knots):
    """One foot over a cycle; p = 0 at contact. In stance the anchor moves back at exactly the ground speed."""
    st = v * T * duty
    if p <= duty:
        f = f0 - v * T * p
        u = 0.0
    else:
        q = (p - duty) / (1 - duty)
        # C1 hand-over at both ends: the curve starts and ends with the ground's own velocity
        w = 1 - duty
        xs = [0] + [k[0] for k in fwd_knots] + [1]
        ys = [f0 - st] + [f0 + k[1] for k in fwd_knots] + [f0]
        f = float(CubicSpline(xs, ys, bc_type=((1, -v * T * w), (1, -v * T * w)))(q))
        xs = [0] + [k[0] for k in lift_knots] + [1]
        ys = [0] + [k[1] for k in lift_knots] + [0]
        u = float(PchipInterpolator(xs, ys)(q))
    return dict(f=f, u=u, l=lat, yaw=yaw, pitch=pitch_knots(p), toe=toe_knots(p))


def feet(p, T, v, duty, f0, lateral, yaws, pk, tk, lift, fwd, right_lift=.93):
    """Both feet.  The right leg is not a copy of the left: it steps a little lower, wider and more turned out."""
    c = {}
    for s, off, lat, yw, k in (("l", 0, lateral[0], yaws[0], 1.0), ("r", .5, -lateral[1], -yaws[1], right_lift)):
        ft = gait_foot((p - off) % 1, T, v, duty, f0, lat, yw, pk, tk, [(a, b * k) for a, b in lift], fwd)
        for key, val in ft.items():
            c[f"{s}f_{key}"] = float(val)
    return c


WALK_T, WALK_V, WALK_DUTY = 1.0, 1.40, 19 / 30     # stances last whole frames
_walk_pitch = PchipInterpolator([-.1, 0, .07, .30, .42, .55, .62, .70, .80, .90, 1.0, 1.07],
                                [-16, -21, 0, 0, 7, 34, 54, 50, 20, -12, -21, 0])
_walk_toe = PchipInterpolator([-.1, 0, .07, .30, .52, .62, .70, .80, .90, 1.0, 1.07],
                              [-20, -22, 0, 0, 0, 12, 20, 6, -14, -22, 0])


def walk(t):
    p = t / WALK_T
    c = feet(p, WALK_T, WALK_V, WALK_DUTY, .330, (.075, .080), (5, 8), _walk_pitch, _walk_toe,
             [(.22, .022), (.5, .040), (.78, .030)], [(.25, -.700), (.5, -.300), (.75, -.030), (.90, .032)])
    c.update(
        p_f=.004 * np.cos(2 * TAU * (p - .45)), p_l=cyc(p, .026, .31), p_u=-.037 + cyc(p, .018, .32, 2),
        p_yaw=-1 - cyc(p, 7.5, .02), p_roll=cyc(p, 3.8, .20) + cyc(p, .6, .1, 2), p_pitch=4 + cyc(p, 1.0, .05, 2),
        # the chest answers the pelvis a little later than the feet, rolls towards the loaded leg and nods at each step
        c_yaw=-4 + cyc(p, 8.0, .08) + cyc(p, 1.0, .33, 2), c_roll=-.8 - cyc(p, 2.8, .27), c_pitch=5 + cyc(p, 2.0, .16, 2),
        h_yaw=cyc(p, 1.4, .12), h_pitch=2.5 - cyc(p, 1.0, .18, 2), h_roll=-cyc(p, 1.0, .29),
        la_shrug=-4 + cyc(p, 1.6, .1, 2), la_prot=cyc(p, 5, .55), la_swing=2 + cyc(p, 24, .55), la_abd=20 + cyc(p, 1.5, .3, 2),
        la_twist=0, la_flex=25 + cyc(p, 14, .62), la_pron=20, la_wflex=6 + cyc(p, 7, .74), fing_L=cyc(p, 5, .70),
        **carry(-120.7 + cyc(p, 1.5, .10), -28 + cyc(p, 2.8, .44) + cyc(p, 1.8, .20, 2), 5.5 + cyc(p, 1.3, .38, 2),
                -83 + cyc(p, 2.2, .72) + cyc(p, 4.2, .14, 2), -66.3 + cyc(p, 2.5, .60), .955 + cyc(p, .006, .20, 2),
                -17 + cyc(p, 8.7, .59), shrug=-4 + cyc(p, 1.8, .17, 2), prot=-2 + cyc(p, 2.0, .08)))
    return c


# jog: the default pace of the game
RUN_T, RUN_V, RUN_DUTY = 22 / 30, 3.5, 8 / 22
_run_pitch = PchipInterpolator([-.08, 0, .045, .14, .25, .36, .44, .55, .68, .81, .92, 1.0, 1.045],
                               [-7, -10, 0, 2, 20, 52, 68, 62, 32, 5, -7, -10, 0])
_run_toe = PchipInterpolator([-.08, 0, .045, .19, .28, .36, .44, .55, .68, .81, .92, 1.0, 1.045],
                             [-11, -12, 0, 0, 0, 16, 26, 24, 12, -2, -10, -12, 0])


def run(t):
    p = t / RUN_T
    c = feet(p, RUN_T, RUN_V, RUN_DUTY, .315, (.060, .064), (4, 7), _run_pitch, _run_toe,
             [(.16, .085), (.36, .150), (.55, .118), (.75, .066), (.90, .034)],
             [(.16, -.940), (.36, -.760), (.55, -.350), (.75, -.030), (.90, .028)])
    c.update(
        p_f=cyc(p, .006, .30, 2), p_l=cyc(p, .016, .18), p_u=-.070 + cyc(p, .037, .42, 2) + cyc(p, .003, .03),
        p_yaw=-1 - cyc(p, 8, .02), p_roll=cyc(p, 3.8, .13) + cyc(p, .8, .1, 2), p_pitch=9 + cyc(p, 2.2, .22, 2),
        c_yaw=-4 + cyc(p, 10.5, .06) + cyc(p, 1.2, .3, 2), c_roll=-.8 - cyc(p, 2.6, .19), c_pitch=14 + cyc(p, 2.8, .23, 2),
        h_yaw=cyc(p, 1.6, .10), h_pitch=6 - cyc(p, 1.6, .24, 2), h_roll=-cyc(p, 1.0, .22),
        la_shrug=-1 + cyc(p, 2.6, .21, 2), la_prot=cyc(p, 7, .54), la_swing=-4 + cyc(p, 34, .53), la_abd=25 + cyc(p, 3, .03),
        la_twist=-8 + cyc(p, 8, .56), la_flex=74 + cyc(p, 15, .60), la_pron=8, la_wflex=6 + cyc(p, 8, .73), fing_L=20,
        # the sword arm hangs low and heavy: little swing, and it sinks a moment after the body at every landing
        **carry(-123 + cyc(p, 2.0, .10), -23 + cyc(p, 1.9, .47) + cyc(p, 3.0, .27, 2), -1 + cyc(p, 2.8, .45, 2),
                -92 + cyc(p, 4.9, .62) + cyc(p, 3.3, .06, 2), -65.6 + cyc(p, 4.3, .59), .950 + cyc(p, .010, .25, 2),
                -14 + cyc(p, 12.5, .57), shrug=-1 + cyc(p, 2.8, .24, 2), prot=-4 + cyc(p, 3.5, .07)))
    return c


SPRINT_T, SPRINT_V, SPRINT_DUTY = 20 / 30, 5.5, 5 / 20
_sprint_pitch = PchipInterpolator([-.08, 0, .035, .10, .18, .255, .34, .48, .63, .78, .91, 1.0, 1.035],
                                  [-5, -7, 0, 5, 27, 60, 80, 80, 44, 10, -3, -7, 0])
_sprint_toe = PchipInterpolator([-.08, 0, .035, .13, .19, .255, .34, .48, .63, .78, .91, 1.0, 1.035],
                                [-9, -9, 0, 0, 0, 18, 30, 30, 18, 0, -7, -9, 0])


def sprint(t):
    p = t / SPRINT_T
    c = feet(p, SPRINT_T, SPRINT_V, SPRINT_DUTY, .335, (.050, .053), (3, 5), _sprint_pitch, _sprint_toe,
             [(.15, .120), (.34, .232), (.53, .190), (.74, .110), (.90, .060)],
             [(.15, -.930), (.34, -.78), (.53, -.360), (.74, .000), (.90, .050)], right_lift=.95)
    c.update(
        p_f=.0, p_l=cyc(p, .012, .13), p_u=-.074 + cyc(p, .040, .375, 2) + cyc(p, .003, .0),
        p_yaw=-1 - cyc(p, 10, .0), p_roll=cyc(p, 4, .09) + cyc(p, .8, .08, 2), p_pitch=15 + cyc(p, 3, .20, 2),
        c_yaw=-3 + cyc(p, 13, .04) + cyc(p, 1.2, .3, 2), c_roll=-.8 - cyc(p, 2.8, .15), c_pitch=24 + cyc(p, 3, .19, 2),
        h_yaw=cyc(p, 1.6, .08), h_pitch=9 - cyc(p, 1.6, .2, 2), h_roll=-cyc(p, 1.0, .2),
        la_shrug=1 + cyc(p, 2.8, .19, 2), la_prot=cyc(p, 9, .53), la_swing=-6 + cyc(p, 50, .52), la_abd=26 + cyc(p, 3, .02),
        la_twist=-12 + cyc(p, 10, .55), la_flex=88 + cyc(p, 16, .58), la_pron=6, la_wflex=6 + cyc(p, 7, .72), fing_L=22,
        **carry(-124 + cyc(p, 2.5, .10), -15 + cyc(p, 2.0, .47) + cyc(p, 3.5, .24, 2), -4 + cyc(p, 3.0, .45, 2),
                -104 + cyc(p, 9.0, .60) + cyc(p, 3.0, .06, 2), -64.0 + cyc(p, 5.0, .58), .950 + cyc(p, .010, .22, 2),
                -15 + cyc(p, 12.5, .57), shrug=1 + cyc(p, 2.8, .21, 2), prot=-6 + cyc(p, 4.5, .06)))
    return c


# --------------------------------------------------------------------------------------------------- keyed one-shots
def keyed(start, tracks, lag=0.0):
    """start: channel dict (every channel's value at t=0). tracks: {channels: [(t, value), ...]}."""
    curves = {}
    for name, keys in tracks.items():
        keys = sorted(keys)
        if keys[0][0] > 0:
            keys = [(0.0, start[name])] + keys
        if len(keys) == 1:
            keys = keys + [(keys[0][0] + 1, keys[0][1])]
        ts, vs = zip(*keys)
        curves[name] = (PchipInterpolator(ts, vs), ts[0], ts[-1])

    def fn(t):
        c = dict(start)
        for n, (f, a, b) in curves.items():
            c[n] = float(f(np.clip(t, a, b)))
        return c
    return fn


def chan(times, **rows):
    """Table helper: chan([t0, t1], p_f=[a, b]) -> {'p_f': [(t0, a), (t1, b)]}; None skips a key."""
    return {k: [(t, v) for t, v in zip(times, vs) if v is not None] for k, vs in rows.items()}


def full(d):
    c = dict(BASE)
    c.update(d)
    return c


IDLE0 = full(idle(0.0))

# --------------------------------------------------------------------------------------------------------- fall (loop)
FALL_T = 1.0


def fall(t):
    p = t / FALL_T
    return dict(
        p_f=-.02, p_l=.0, p_u=.0 + cyc(p, .006, .2), p_yaw=-10 + cyc(p, 1.5, .4), p_pitch=8 + cyc(p, 1.5, .1), p_roll=cyc(p, 1.2, .6),
        c_yaw=-4 + cyc(p, 1.5, .55), c_pitch=12 + cyc(p, 2, .22), c_roll=-1 + cyc(p, 1.5, .75), h_yaw=0, h_pitch=12 + cyc(p, 1.2, .35),
        lf_f=.13 + cyc(p, .018, .15), lf_l=.115, lf_u=.20 + cyc(p, .018, .3), lf_yaw=6, lf_pitch=24 + cyc(p, 4, .45), lf_toe=14 + cyc(p, 3, .5),
        rf_f=-.27 + cyc(p, .020, .65), rf_l=-.125, rf_u=.11 + cyc(p, .016, .85), rf_yaw=-14, rf_pitch=46 + cyc(p, 4, .0), rf_toe=26 + cyc(p, 4, .1),
        la_shrug=8, la_prot=2, la_swing=10 + cyc(p, 3, .3), la_abd=62 + cyc(p, 5, .15), la_twist=-4, la_flex=38 + cyc(p, 5, .35), la_pron=30,
        la_wflex=-6 + cyc(p, 6, .5), fing_L=-10,
        # sword held away from the body, tip out to the right and a little back
        **carry(-111 + cyc(p, 3, .45), 3 + cyc(p, 4, .35), -5, -92 + cyc(p, 2, .4), -39 + cyc(p, 3.0, .2), .955, 14, shrug=5))


ARM = ("ra_ik", "ra_shrug", "ra_prot", "ra_az", "ra_el", "ra_reach", "ra_pole", "b_az", "b_el", "b_roll")
FALL0 = full(fall(0.0))

def _to(end, times, **rows):
    """Like chan, but the last key of every row is taken from `end`."""
    return {k: [(t, v) for t, v in zip(times, list(vs)) if v is not None] + [(times[-1], end[k])] for k, vs in rows.items()}


def _default_tracks(start, end, t0, t1):
    return {k: [(0, start[k]), (t0, start[k]), (t1, end[k])] if t0 > 0 else [(0, start[k]), (t1, end[k])]
            for k in start if start[k] != end[k]}


def arm(end, length, frames, **rows):
    """Keys for the sword arm at the given frames (30 per second), ending in `end`.

    These numbers were drafted by hand (path of the hand and of the blade) and then refined by a small optimizer that kept the
    wrist, the forearm twist, the cutting edge and the distance to the armour within limits; see README.md."""
    return {k: [(f * F, v) for f, v in zip(frames, vs)] + [(length, end[k])] for k, vs in rows.items()}


# --------------------------------------------------------------------------------------------------------- jump_start
JS_T = .3


def jump_start(idle0):
    s = dict(idle0)
    s.update(p_u=-.17, p_f=.01, p_pitch=16, p_yaw=-10, c_pitch=26, c_yaw=-8, h_pitch=8, la_swing=-30, la_abd=22, la_flex=36,
             ra_el=-66, ra_az=-96, b_el=-20, lf_pitch=0, rf_pitch=12, lf_f=.12, rf_f=-.14, rf_yaw=-26)
    k = _default_tracks(s, FALL0, .0, JS_T)
    k.update(_to(FALL0, [0, .07, .12, .2, JS_T],
                 p_u=[-.17, -.01, .075, .045], p_f=[.01, .035, .03, .0], p_pitch=[16, 6, 2, 4], c_pitch=[26, 8, 2, 6], h_pitch=[8, -2, -6, 4],
                 lf_pitch=[0, 26, 52, 40], lf_toe=[0, 0, 14, 16], lf_u=[0, 0, .035, .13], lf_f=[.12, .12, .10, .09],
                 rf_pitch=[12, 40, 62, 58], rf_toe=[0, 6, 20, 26], rf_u=[0, 0, .03, .07], rf_f=[-.14, -.14, -.16, -.22],
                 la_swing=[-30, 8, 32, 22], la_abd=[22, 22, 34, 54], la_flex=[36, 40, 48, 44]))
    return keyed(s, k)


# --------------------------------------------------------------------------------------------------------------- land
LAND_T = 14 / 30


def land(end):
    s = dict(end)
    s.update(p_u=-.075, p_f=-.03, p_yaw=-12, p_pitch=8, c_pitch=11, c_yaw=-6, h_pitch=12, la_abd=54, la_flex=36, la_swing=12, la_shrug=6, la_pron=28,
             lf_pitch=8, rf_pitch=20, lf_f=.14, rf_f=-.17, **{k: FALL0[k] for k in ARM})
    k = _default_tracks(s, end, 0, LAND_T)
    k.update(_to(end, [0, .05, .12, .19, .30, .40, LAND_T],
                 p_u=[-.075, -.17, -.255, -.245, -.13, -.062], p_f=[-.03, -.02, .0, .0, -.02, -.033], p_pitch=[8, 14, 21, 21, 10, 4],
                 c_pitch=[11, 18, 33, 36, 20, 7], h_pitch=[12, 11, 16, 20, 12, 3],
                 lf_pitch=[8, 0, 0, 0, 0, 0], rf_pitch=[20, 6, 4, 4, 1, 0],
                 la_abd=[54, 50, 40, 34, 29, 26], la_swing=[12, 14, 18, 16, 8, 3], la_flex=[36, 40, 50, 52, 40, 30]))
    return keyed(s, k)


BALL = .149     # ankle to ball of the foot along the ground, metres


def pivot_right(fn, stance):
    """The right foot stays where it stands in `stance` and turns on the ball of the foot instead of on the heel."""
    def ball(c):
        y = np.radians(c["rf_yaw"])
        return BALL * np.cos(y), BALL * np.sin(y)
    f, l = ball(stance)

    def out(t):
        c = fn(t)
        a, b = ball(c)
        c["rf_f"], c["rf_l"] = stance["rf_f"] + f - a, stance["rf_l"] + l - b
        return c
    return out


# ----------------------------------------------------------------------------------------------------------- attack_1
# A forehand slash at chest-to-waist height from the character's right to its left.  Both attacks are written for the view
# from behind: the blade is cocked out to the right, disappears only while it crosses in front, and comes out on the left.
A1_T = 1.0
A1_CHAIN = 18 * F
A1_MARKS = dict(windup_end=8 * F, hit_start=9 * F, hit_end=14 * F, chain=A1_CHAIN, recover=20 * F, end=A1_T)


def attack_1(start, end):
    k = _default_tracks(start, end, 0, A1_T)
    # legs and pelvis lead: load the back leg, step with the front foot, drive the hips through and brake on the front leg
    k.update(_to(end, [0, 3 * F, 6 * F, 8 * F, 10 * F, 12 * F, 15 * F, 20 * F, 25 * F, A1_T],
                 p_f=[None, -.07, -.105, -.05, .06, .13, .15, .11, .01], p_l=[None, -.03, -.04, -.015, .02, .035, .035, .02, .012],
                 p_u=[None, -.085, -.10, -.11, -.145, -.17, -.165, -.115, -.065],
                 p_yaw=[None, -34, -50, -42, -8, 20, 30, 16, -8], p_pitch=[None, 2, 0, 5, 10, 13, 13, 9, 4], p_roll=[None, 1, 3, 1, -3, -4, -3, 0, 0],
                 rf_pitch=[None, 0, 0, 6, 24, 40, 44, 26, 6], rf_yaw=[None, -42, -44, -40, -24, -12, -10, -20, -36]))
    k.update({"lf_f": [(0, start["lf_f"]), (2 * F, start["lf_f"] + .01), (5 * F, .25), (8 * F, .35), (21 * F, .35), (25 * F, .27), (29 * F, end["lf_f"]), (A1_T, end["lf_f"])],
              "lf_u": [(0, 0), (1 * F, 0), (4.5 * F, .055), (8 * F, 0), (21 * F, 0), (25 * F, .04), (29 * F, 0), (A1_T, 0)],
              "lf_pitch": [(0, 0), (3 * F, 12), (5 * F, 2), (7 * F, -12), (8.5 * F, 0), (20 * F, 0), (23 * F, 14), (27 * F, 2), (29 * F, 0), (A1_T, 0)],
              "lf_toe": [(0, 0), (4 * F, 0), (7 * F, -12), (8.5 * F, 0), (A1_T, 0)]})
    # the chest follows the hips by about a frame, the head stays on the target
    k.update(_to(end, [0, 3.5 * F, 7 * F, 8.7 * F, 11.2 * F, 13.5 * F, 16.5 * F, 21 * F, 26 * F, A1_T],
                 c_yaw=[None, -44, -70, -62, -4, 40, 52, 30, -4], c_pitch=[None, 3, 0, 4, 13, 18, 18, 13, 7], c_roll=[None, 3, 7, 4, -4, -8, -8, -4, 0],
                 h_yaw=[None, -6, -10, -8, 0, 8, 10, 6, 0], h_pitch=[None, 2, 1, 3, 7, 9, 9, 6, 3]))
    # sword arm: hand out and back on the right at shoulder height, through at chest height, across to the left at the waist
    k.update(_to(end, [0, 3.5 * F, 7 * F, 9 * F, 11 * F, 13 * F, 14 * F, 17 * F, 21 * F, 26 * F, A1_T],
                 ra_shrug=[None, 2, 8, 7, 3, 0, -1, -2, -3, -5], ra_prot=[None, -8, -16, -14, 2, 16, 19, 18, 10, 2]))
    k.update(arm(end, A1_T, [3, 6, 8, 10, 11, 12, 13, 14, 16, 18, 22, 26],
                 ra_az=[-78, -80, -62, -48, -36, -15, 7, 22, 26, 28, 10, -21], ra_el=[-40, -13, -7, -16, -18, -18, -23, -27, -24, -23, -34, -46],
                 ra_reach=[.90, .91, .87, .89, .92, .93, .93, .96, .97, .95, .97, .97], ra_pole=[-3, 3, -29, -44, -30, -1, 36, 68, 51, 27, 12, 36],
                 b_az=[-112, -120, -130, -114, -78, -28, 26, 70, 111, 129, 70, -40], b_el=[7, 28, 36, 18, 4, -2, 0, 4, 7, -6, -2, -13],
                 b_roll=[3, 10, 38, 61, 65, 68, 73, 51, -4, -23, -15, 9]))
    # free arm: forward on the wind-up, thrown back by the strike
    k.update(_to(end, [0, 4 * F, 7.5 * F, 10 * F, 13.5 * F, 17 * F, 22 * F, 27 * F, A1_T],
                 la_swing=[None, 34, 60, 40, -24, -42, -20, 0], la_abd=[None, 28, 34, 38, 46, 44, 33, 27], la_flex=[None, 46, 54, 52, 42, 44, 38, 30],
                 la_twist=[None, 12, 16, 10, 0, -4, 2, 7], la_prot=[None, 8, 14, 4, -10, -14, -4, 2], la_shrug=[None, 0, 5, 3, 2, 3, -2, -4]))
    return pivot_right(keyed(start, k), end)


# ----------------------------------------------------------------------------------------------------------- attack_2
# The return: a rising backhand from the left hip to wide on the right, starting in exactly the pose attack_1 has at `chain`.
A2_T = 1.0
A2_MARKS = dict(windup_end=6 * F, hit_start=7 * F, hit_end=12 * F, recover=17 * F, end=A2_T)


def attack_2(start, end):
    k = _default_tracks(start, end, 14 * F, A2_T)
    k.update(_to(end, [0, 2.5 * F, 5 * F, 7 * F, 9 * F, 11 * F, 14 * F, 19 * F, 25 * F, A2_T],
                 p_f=[None, .13, .11, .11, .13, .14, .12, .06, .0], p_l=[None, .04, .045, .03, .0, -.025, -.03, -.015, .005],
                 p_u=[None, -.165, -.17, -.165, -.15, -.14, -.13, -.09, -.06],
                 p_yaw=[None, 36, 40, 30, 2, -26, -38, -32, -20], p_pitch=[None, 12, 11, 10, 8, 5, 4, 4, 3], p_roll=[None, -3, -2, 0, 2, 3, 3, 1, 0],
                 rf_pitch=[None, 42, 44, 36, 22, 8, 4, 2, 0], rf_yaw=[None, -8, -6, -12, -26, -38, -44, -43, -41]))
    k.update({"lf_f": [(0, start["lf_f"]), (17 * F, .35), (21 * F, .27), (26 * F, end["lf_f"]), (A2_T, end["lf_f"])],
              "lf_u": [(0, start["lf_u"]), (17 * F, 0), (21 * F, .04), (26 * F, 0), (A2_T, 0)],
              "lf_pitch": [(0, start["lf_pitch"]), (16 * F, 0), (19 * F, 14), (24 * F, 2), (26 * F, 0), (A2_T, 0)]})
    k.update(_to(end, [0, 3 * F, 5.5 * F, 7.5 * F, 9.8 * F, 12 * F, 15 * F, 20 * F, 26 * F, A2_T],
                 c_yaw=[None, 58, 66, 54, 2, -46, -64, -48, -18], c_pitch=[None, 17, 15, 13, 8, 2, -1, 2, 5], c_roll=[None, -9, -9, -5, 4, 9, 9, 5, 1],
                 h_yaw=[None, 13, 14, 10, 0, -9, -12, -7, -2], h_pitch=[None, 9, 8, 6, 3, 1, 0, 1, 2]))
    # sword arm: the blade starts wrapped round the left side, leads with the knuckles and stops wide on the right
    k.update(_to(end, [0, 3 * F, 5.5 * F, 7 * F, 9 * F, 11 * F, 12 * F, 15 * F, 19 * F, 25 * F, A2_T],
                 ra_shrug=[None, 0, 3, 3, 3, 5, 6, 6, 1, -4], ra_prot=[None, 20, 22, 20, 6, -8, -12, -14, -8, -3]))
    k.update(arm(end, A2_T, [3, 5.5, 7, 8, 9, 10, 11, 12, 13.5, 16, 20, 25],
                 ra_az=[41, 40, 36, 26, 11, -10, -27, -47, -69, -78, -75, -70], ra_el=[-26, -23, -18, -19, -17, -17, -11, -3, 0, -4, -29, -57],
                 ra_reach=[.92, .93, .90, .94, .97, .97, .97, .97, .96, .93, .96, .97], ra_pole=[4, 39, 54, 46, 23, -4, -21, -31, -26, -5, -2, -6],
                 b_az=[139, 156, 149, 126, 84, 34, -18, -59, -96, -122, -125, -120], b_el=[-5, 1, 1, -3, 2, 5, 11, 16, 22, 27, 7, -21],
                 b_roll=[-7, -21, -80, -84, -94, -95, -90, -79, -54, -26, 3, 7]))
    k.update(_to(end, [0, 3 * F, 6 * F, 9 * F, 12 * F, 16 * F, 21 * F, 26 * F, A2_T],
                 la_swing=[None, -34, -14, 6, -26, -40, -18, 0], la_abd=[None, 40, 38, 44, 54, 49, 34, 27], la_flex=[None, 54, 62, 50, 36, 36, 34, 29],
                 la_twist=[None, 2, 6, 4, -4, -4, 3, 7], la_prot=[None, 0, 10, 2, -12, -12, 0, 2]))
    return pivot_right(keyed(start, k), end)


def make_clips(rig, anchor=None):
    """{name: Clip}.

    anchor = channel values of another idle's first pose (rigpose.Rig.channels), for sets whose idle is not ours: land and the
    attacks are then planned to start and end in that stance; build_clips_codegen.ease_to adds what the channels cannot express."""
    i0 = IDLE0 if anchor is None else {**IDLE0, **anchor}
    first = attack_1(i0, i0)
    second = attack_2(full(first(A1_CHAIN)), i0)
    return {c.name: c for c in [
        Clip("idle", IDLE_T, idle, loop=True),
        Clip("walk", WALK_T, walk, loop=True, speed=WALK_V),
        Clip("run", RUN_T, run, loop=True, speed=RUN_V),
        Clip("sprint", SPRINT_T, sprint, loop=True, speed=SPRINT_V),
        Clip("jump_start", JS_T, jump_start(i0), markers=dict(toe_off=.12)),
        Clip("fall", FALL_T, fall, loop=True),
        Clip("land", LAND_T, land(i0), markers=dict(contact=0.0, deepest=.13, recover=.25)),
        Clip("attack_1", A1_T, first, markers=A1_MARKS),
        Clip("attack_2", A2_T, second, markers=A2_MARKS),
    ]}


def sample(rig, clip, fps=FPS):
    """Solve every frame. -> dict(D (n,b,3,3), P (n,b,3), info list, chans list); loops repeat frame 0 as the last frame."""
    n = int(round(clip.length * fps))
    Ds, Ps, infos, ch = [], [], [], []
    state = {}
    for i in range(n + 1):
        t = 0.0 if (clip.loop and i == n) else i / fps
        if clip.loop and i == n:
            state = dict(first)
        c = clip.at(t)
        D, P, info = rig.solve(c, state)
        if i == 0:
            first = dict(state)
        Ds.append([D[b] for b in rig.names])
        Ps.append([P[b] for b in rig.names])
        infos.append(info)
        ch.append(c)
    return dict(D=np.array(Ds), P=np.array(Ps), info=infos, chans=ch, fps=fps)

