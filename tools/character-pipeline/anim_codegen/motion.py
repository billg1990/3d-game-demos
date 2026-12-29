"""The clips, written as code. Every clip is a function time -> dict of channel values that rigpose.Rig.solve understands.

Loops (idle, walk, run, fall) are functions of phase and therefore periodic by construction.
One-shots (jump_start, land, attack_1, attack_2) are per-channel key lists with monotone cubic easing (PCHIP), which
gives slow-in/slow-out at every extreme without overshoot. Overlap comes from staggering keys per channel.

Channels (angles in degrees, metres; +yaw left, +pitch forward lean, +roll left side up)
  p_*  pelvis offset f/l/u and yaw/pitch/roll      c_*  chest aim          h_*  head aim   (all in world axes)
  lf_*, rf_*  foot: f/l = where the flat foot's ankle is on the ground, u = lift, yaw,
              pitch (+ heel up about the ball, - toes up about the heel), toe = pitch of the toe joint, knee = knee-out yaw
  la_*, ra_*  arm FK: swing (forward +), abd, twist (inward +), flex, pron, wflex, wdev; shrug, prot = collar bone
              arm IK (ik=1): az/el/reach = wrist position seen from the shoulder in chest space, pf/pl/pu = elbow direction
  b_az, b_el, b_roll  sword direction in world axes; roll 0 = cutting edge down, 90 = edge to the left, -90 = to the right
"""
import numpy as np
from scipy.interpolate import PchipInterpolator, CubicSpline

FPS = 30
TAU = 2 * np.pi

BASE = dict(
    p_f=0, p_l=0, p_u=0, p_yaw=0, p_pitch=0, p_roll=0, c_yaw=0, c_pitch=0, c_roll=0, h_yaw=0, h_pitch=0, h_roll=0,
    lf_f=0, lf_l=.09, lf_u=0, lf_yaw=0, lf_pitch=0, lf_roll=0, lf_toe=0, lf_knee=0,
    rf_f=0, rf_l=-.09, rf_u=0, rf_yaw=0, rf_pitch=0, rf_roll=0, rf_toe=0, rf_knee=0,
    la_ik=0, la_shrug=-4, la_prot=0, la_swing=0, la_abd=10, la_twist=10, la_flex=20, la_pron=15, la_wflex=5, la_wdev=0,
    ra_ik=0, ra_shrug=-4, ra_prot=0, ra_swing=0, ra_abd=10, ra_twist=10, ra_flex=20, ra_pron=15, ra_wflex=0, ra_wdev=0,
    ra_az=-10, ra_el=-70, ra_reach=.9, ra_pf=-.8, ra_pl=-.45, ra_pu=-.3, b_az=0, b_el=0, b_roll=0,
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
        la_shrug=-5 + 3 * cyc(p, 1, .34), la_prot=2, la_swing=2 + 2.4 * cyc(p, 1, .5), la_abd=15 + 2.2 * cyc(p, 1, .38),
        la_twist=22, la_flex=28 + 4.5 * cyc(p, 1, .48), la_pron=22, la_wflex=8 + 4 * cyc(p, 1, .58), fing_L=6 * cyc(p, 1, .66),
        ra_ik=1, ra_shrug=-5 + 2.6 * cyc(p, 1, .34), ra_prot=2, ra_az=-42, ra_el=-69 + 1.6 * cyc(p, 1, .42), ra_reach=.925 - .012 * cyc(p, 1, .4),
        ra_pf=-.8, ra_pl=-.6, ra_pu=-.3, b_az=-16 + 2.5 * cyc(p, 1, .7), b_el=-22 + 4.0 * cyc(p, 1, .52), b_roll=-6)
    return c


# ---------------------------------------------------------------------------------------------------------------- walk
WALK_T, WALK_V = 1.0, 1.40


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


def walk(t, side_phase=None):
    p = t / WALK_T
    d = .62
    pk = PchipInterpolator([-.1, 0, .07, .30, .42, .55, .62, .70, .80, .90, 1.0, 1.07],
                           [-16, -21, 0, 0, 7, 34, 54, 50, 20, -12, -21, 0])
    tk = PchipInterpolator([-.1, 0, .07, .30, .52, .62, .70, .80, .90, 1.0, 1.07],
                           [-20, -22, 0, 0, 0, 12, 20, 6, -14, -22, 0])
    c = {}
    for s, off, lat, yw in (("l", 0, .075, 5), ("r", .5, -.075, -7)):
        ft = gait_foot((p - off) % 1, WALK_T, WALK_V, d, .325, lat, yw, pk, tk,
                       [(.22, .022), (.5, .040), (.78, .030)], [(.25, -.690), (.5, -.300), (.75, -.030), (.90, .032)])
        for k, v in ft.items():
            c[f"{s}f_{k}"] = float(v)
    c.update(
        p_f=.004 * np.cos(2 * TAU * (p - .45)), p_l=cyc(p, .022, .31), p_u=-.037 + cyc(p, .018, .32, 2),
        p_yaw=-cyc(p, 6.5, .02), p_roll=cyc(p, 3.2, .20) + cyc(p, .6, .1, 2), p_pitch=4 + cyc(p, 1.0, .05, 2),
        c_yaw=-2 + cyc(p, 5.5, .05), c_roll=-cyc(p, 1.8, .24), c_pitch=5 + cyc(p, 1.3, .13, 2),
        h_yaw=cyc(p, 1.0, .10), h_pitch=2.5 - cyc(p, .8, .15, 2), h_roll=-cyc(p, .5, .25),
        la_shrug=-4 + cyc(p, 1.2, .1, 2), la_prot=cyc(p, 4, .55), la_swing=1 + cyc(p, 23, .54), la_abd=9 + cyc(p, 1.5, .3, 2),
        la_twist=16, la_flex=25 + cyc(p, 13, .60), la_pron=20, la_wflex=6 + cyc(p, 6, .72), fing_L=cyc(p, 5, .70),
        ra_shrug=-4 + cyc(p, 1.2, .15, 2), ra_prot=cyc(p, 2.5, .06), ra_swing=-10 + cyc(p, 9, .05), ra_abd=15 + cyc(p, 1, .3, 2),
        ra_twist=-20, ra_flex=30 + cyc(p, 6, .13), ra_pron=8, ra_wflex=0, ra_wdev=22 + cyc(p, 4, .22))
    return c


# ----------------------------------------------------------------------------------------------------------------- run
RUN_T, RUN_V = 22 / 30, 4.6


def run(t):
    p = t / RUN_T
    d = .29
    pk = PchipInterpolator([-.08, 0, .035, .12, .20, .29, .38, .52, .66, .80, .92, 1.0, 1.035],
                           [-6, -8, 0, 4, 24, 58, 76, 74, 38, 8, -4, -8, 0])
    tk = PchipInterpolator([-.08, 0, .035, .15, .22, .29, .38, .52, .66, .80, .92, 1.0, 1.035],
                           [-10, -10, 0, 0, 0, 18, 30, 30, 16, 0, -8, -10, 0])
    c = {}
    for s, off, lat, yw in (("l", 0, .055, 3), ("r", .5, -.055, -5)):
        ft = gait_foot((p - off) % 1, RUN_T, RUN_V, d, .345, lat, yw, pk, tk,
                       [(.16, .115), (.36, .230), (.55, .205), (.75, .125), (.90, .078)],
                       [(.16, -.985), (.36, -.80), (.55, -.34), (.75, .0), (.90, .045)])
        for k, v in ft.items():
            c[f"{s}f_{k}"] = float(v)
    c.update(
        p_f=.0, p_l=cyc(p, .014, .16), p_u=-.064 + cyc(p, .044, .385, 2),
        p_yaw=-cyc(p, 9, .0), p_roll=cyc(p, 4, .10), p_pitch=14 + cyc(p, 3, .22, 2),
        c_yaw=-2 + cyc(p, 11, .03), c_roll=-cyc(p, 2.5, .15), c_pitch=22 + cyc(p, 3, .20, 2),
        h_yaw=cyc(p, 1.5, .08), h_pitch=8 - cyc(p, 1.2, .2, 2), h_roll=-cyc(p, .8, .2),
        la_shrug=0 + cyc(p, 2.5, .2, 2), la_prot=cyc(p, 8, .53), la_swing=-6 + cyc(p, 46, .52), la_abd=13 + cyc(p, 3, .02),
        la_twist=15 + cyc(p, 10, .55), la_flex=86 + cyc(p, 16, .58), la_pron=6, la_wflex=6 + cyc(p, 7, .72), fing_L=22,
        ra_shrug=cyc(p, 2, .2, 2), ra_prot=cyc(p, 5, .04), ra_swing=-22 + cyc(p, 26, .03), ra_abd=20 + cyc(p, 3, .5),
        ra_twist=-22, ra_flex=62 + cyc(p, 11, .09), ra_pron=14, ra_wdev=30 + cyc(p, 7, .20))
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
        ra_ik=1, ra_shrug=6, ra_prot=0, ra_az=-72 + cyc(p, 2, .4), ra_el=-26 + cyc(p, 3.5, .2), ra_reach=.88, ra_pf=-.6, ra_pl=-.3, ra_pu=-.6,
        b_az=-38 + cyc(p, 3, .45), b_el=8 + cyc(p, 5, .35), b_roll=0)


FALL0 = full(fall(0.0))

# --------------------------------------------------------------------------------------------------------- jump_start
JS_T = .3
_js0 = dict(IDLE0)
_js0.update(p_u=-.17, p_f=.01, p_pitch=16, p_yaw=-10, c_pitch=26, c_yaw=-8, h_pitch=8, la_swing=-30, la_abd=22, la_flex=36, ra_el=-60, ra_az=-68, ra_reach=.90,
            b_az=-24, b_el=-16, lf_pitch=0, rf_pitch=12, lf_f=.12, rf_f=-.14, rf_yaw=-26)
_ends = lambda *ks: {k: FALL0[k] for k in ks}


def _to(end, times, **rows):
    """Like chan, but the last key of every row is taken from `end`."""
    return {k: [(t, v) for t, v in zip(times, list(vs)) if v is not None] + [(times[-1], end[k])] for k, vs in rows.items()}


def _default_tracks(start, end, t0, t1):
    return {k: [(0, start[k]), (t0, start[k]), (t1, end[k])] if t0 > 0 else [(0, start[k]), (t1, end[k])]
            for k in start if start[k] != end[k]}


_js = _default_tracks(_js0, FALL0, .0, JS_T)
_js.update(_to(FALL0, [0, .07, .12, .2, JS_T],
               p_u=[-.17, -.01, .075, .045], p_f=[.01, .035, .03, .0], p_pitch=[16, 6, 2, 4], c_pitch=[26, 8, 2, 6], h_pitch=[8, -2, -6, 4],
               lf_pitch=[0, 26, 52, 40], lf_toe=[0, 0, 14, 16], lf_u=[0, 0, .035, .13], lf_f=[.12, .12, .10, .09],
               rf_pitch=[12, 40, 62, 58], rf_toe=[0, 6, 20, 26], rf_u=[0, 0, .03, .07], rf_f=[-.14, -.14, -.16, -.22],
               la_swing=[-30, 8, 32, 22], la_abd=[22, 22, 34, 54], la_flex=[36, 40, 48, 44],
               ra_az=[-68, -56, -50, -62], ra_el=[-60, -56, -42, -30], ra_reach=[.90, .88, .86, .87],
               b_az=[-24, -24, -26, -34], b_el=[-16, -14, 2, 10]))

# --------------------------------------------------------------------------------------------------------------- land
LAND_T = 14 / 30
_ld0 = dict(IDLE0)
_ld0.update(p_u=-.075, p_f=-.03, p_yaw=-12, p_pitch=8, c_pitch=11, c_yaw=-6, h_pitch=12, la_abd=54, la_flex=36, la_swing=12, la_shrug=6, la_pron=28,
            lf_pitch=8, rf_pitch=20, lf_f=.14, rf_f=-.17,
            ra_az=-66, ra_el=-32, ra_reach=.88, ra_pf=-.6, ra_pl=-.3, ra_pu=-.6, ra_shrug=5, b_az=-30, b_el=6, b_roll=0)
_ld = _default_tracks(_ld0, IDLE0, 0, LAND_T)
_ld.update(_to(IDLE0, [0, .05, .12, .19, .30, .40, LAND_T],
               p_u=[-.075, -.17, -.255, -.245, -.13, -.062], p_f=[-.03, -.02, .0, .0, -.02, -.033], p_pitch=[8, 14, 21, 21, 10, 4],
               c_pitch=[11, 18, 33, 36, 20, 7], h_pitch=[12, 11, 16, 20, 12, 3],
               lf_pitch=[8, 0, 0, 0, 0, 0], rf_pitch=[20, 6, 4, 4, 1, 0],
               la_abd=[54, 50, 36, 28, 22, 17], la_swing=[12, 14, 18, 16, 8, 3], la_flex=[36, 40, 50, 52, 40, 30],
               ra_az=[-66, -66, -64, -60, -52, -45], ra_el=[-32, -42, -58, -64, -68, -69], ra_reach=[.88, .87, .86, .87, .91, .925],
               b_az=[-30, -30, -28, -26, -22, -18], b_el=[6, 2, -10, -16, -20, -22]))

# ----------------------------------------------------------------------------------------------------------- attack_1
A1_T = 1.0
A1_CHAIN = .60
_a1 = {}
# legs and pelvis lead: load the right leg, step the left foot forward, drive the hips through
_a1.update(_to(IDLE0, [0, .10, .21, .29, .35, .43, .56, .70, .85, A1_T],
               p_f=[None, -.07, -.11, -.02, .12, .215, .235, .15, .01], p_l=[None, -.03, -.045, -.01, .02, .035, .035, .02, .012],
               p_u=[None, -.08, -.09, -.105, -.165, -.215, -.21, -.13, -.062],
               p_yaw=[None, -32, -46, -34, -2, 26, 32, 16, -8], p_pitch=[None, 1, -2, 5, 12, 16, 15, 10, 4], p_roll=[None, 1, 3, 0, -4, -4, -3, 0, 0],
               lf_f=[.14, .145, .25, .44, .49, .49, .49, .40, .20], lf_u=[0, .025, .085, .05, 0, 0, 0, .05, .035], lf_pitch=[0, 10, 6, -16, 0, 0, 0, 16, 10],
               lf_toe=[0, 0, 0, -16, 0, 0, 0, 0, 0],
               rf_pitch=[None, 0, 0, 8, 28, 46, 49, 30, 6], rf_yaw=[None, -42, -44, -38, -22, -10, -8, -18, -36]))
# torso follows the hips by about a frame, the head stays on the target
_a1.update(_to(IDLE0, [0, .12, .235, .285, .385, .47, .58, .72, .87, A1_T],
               c_yaw=[None, -42, -68, -62, -8, 46, 58, 32, -3], c_pitch=[None, 0, -9, -2, 16, 28, 27, 17, 7], c_roll=[None, 4, 10, 6, -6, -12, -11, -5, 0],
               h_yaw=[None, -6, -10, -8, 0, 10, 12, 7, 0], h_pitch=[None, 0, -2, 2, 8, 12, 12, 8, 3]))
# sword arm: wind up over the right shoulder, sweep down across the body to the low left
_a1.update(_to(IDLE0, [0, .12, .225, .285, .365, .415, .475, .58, .72, .87, A1_T],
               ra_az=[None, -66, -78, -74, -34, 0, 24, 28, 8, -26], ra_el=[None, -36, 16, 24, 4, -12, -28, -32, -44, -62],
               ra_reach=[None, .78, .70, .74, .93, .975, .955, .92, .84, .89],
               ra_pf=[None, -.7, -.5, -.5, -.4, -.3, -.3, -.3, -.5, -.7], ra_pl=[None, -.6, -.6, -.6, -.6, -.6, -.7, -.7, -.6, -.6],
               ra_pu=[None, -.4, -.5, -.5, -.6, -.6, -.3, -.2, -.3, -.3],
               ra_shrug=[None, 4, 12, 12, 4, 0, -4, -5, -5, -5], ra_prot=[None, -8, -16, -14, 6, 16, 20, 18, 8, 2]))
# the blade drags behind the hand, crosses it after the hit and carries on round to the back left; b_roll turns the
# fist over (palm up -> palm down) as it crosses, otherwise the wrist would have to bend further than a wrist can
_a1.update(_to(IDLE0, [0, .12, .235, .30, .365, .415, .46, .515, .61, .74, .87, A1_T],
               b_az=[None, -48, -122, -142, -96, -22, 62, 138, 160, 92, 14], b_el=[None, 22, 56, 50, 32, 6, -9, -13, -8, -10, -22],
               b_roll=[None, 8, 34, 72, 76, 74, 56, 4, -46, -44, -8]))
# free arm: counterbalance - forward on the wind-up, thrown back by the strike
_a1.update(_to(IDLE0, [0, .13, .25, .34, .45, .59, .76, .90, A1_T],
               la_swing=[None, 34, 66, 48, -24, -46, -20, 0], la_abd=[None, 24, 30, 38, 46, 42, 26, 17], la_flex=[None, 44, 50, 50, 40, 44, 38, 30],
               la_twist=[None, 26, 30, 18, 0, -4, 12, 21], la_prot=[None, 8, 14, 4, -10, -14, -4, 2], la_shrug=[None, 0, 5, 3, 2, 3, -2, -4]))

# ----------------------------------------------------------------------------------------------------------- attack_2
A2_T = 29 / 30
_a1fn = keyed(IDLE0, _a1)
_a2s = full(_a1fn(A1_CHAIN))
_a2 = _default_tracks(_a2s, IDLE0, .5, A2_T)
_a2.update(_to(IDLE0, [0, .08, .17, .24, .30, .37, .48, .62, .80, A2_T],
               p_f=[None, .20, .17, .16, .19, .21, .20, .13, .0], p_l=[None, .045, .05, .03, -.005, -.03, -.03, -.015, .005],
               p_u=[None, -.215, -.22, -.21, -.185, -.17, -.165, -.12, -.06],
               p_yaw=[None, 38, 42, 28, -4, -32, -40, -32, -19], p_pitch=[None, 14, 13, 11, 8, 4, 3, 4, 3], p_roll=[None, -3, -2, 0, 3, 4, 3, 1, 0],
               lf_f=[None, .49, .49, .49, .49, .49, .49, .40, .20], lf_u=[None, 0, 0, 0, 0, 0, 0, .05, .035],
               lf_pitch=[None, 0, 0, 0, 0, 0, 0, 16, 10],
               lf_yaw=[None, 10, 10, 8, 4, 2, 2, 4, 7],
               rf_pitch=[None, 50, 51, 44, 28, 12, 8, 4, 0], rf_yaw=[None, -6, -4, -10, -26, -40, -44, -43, -41]))
_a2.update(_to(IDLE0, [0, .09, .19, .26, .32, .39, .50, .64, .82, A2_T],
               c_yaw=[None, 64, 74, 60, 6, -44, -64, -50, -20], c_pitch=[None, 26, 22, 18, 9, 0, -4, 1, 5], c_roll=[None, -11, -12, -6, 5, 11, 11, 6, 1],
               h_yaw=[None, 14, 15, 10, 0, -10, -13, -8, -2], h_pitch=[None, 12, 10, 8, 4, 0, -1, 1, 2]))
_a2.update(_to(IDLE0, [0, .09, .19, .26, .31, .35, .41, .52, .66, .83, A2_T],
               ra_az=[None, 36, 42, 40, 22, -4, -44, -70, -66, -48], ra_el=[None, -20, -6, -6, -10, -8, 6, 16, -18, -58],
               ra_reach=[None, .84, .72, .74, .91, .97, .96, .92, .86, .89],
               ra_pf=[None, .1, .3, .3, .1, -.2, -.3, -.4, -.6, -.75], ra_pl=[None, -.7, -.7, -.7, -.7, -.7, -.6, -.5, -.6, -.6],
               ra_pu=[None, -.3, -.1, -.1, -.3, -.6, -.7, -.7, -.5, -.35],
               ra_shrug=[None, 0, 5, 5, 4, 4, 6, 8, 2, -4], ra_prot=[None, 20, 22, 20, 8, 0, -10, -16, -8, 1]))
# rising backhand: the blade starts wrapped round the left shoulder, lags, then whips past the hand to the high right
_a2.update(_to(IDLE0, [0, .10, .20, .27, .315, .355, .395, .45, .56, .74, A2_T],
               b_az=[None, 180, 200, 188, 126, 40, -46, -128, -146, -64], b_el=[None, 10, 30, 24, 4, 4, 20, 38, 42, 4],
               b_roll=[None, -54, -58, -66, -86, -92, -82, -30, 34, 12]))
_a2.update(_to(IDLE0, [0, .10, .20, .31, .40, .54, .72, .88, A2_T],
               la_swing=[None, -34, -14, 6, -26, -44, -18, 0], la_abd=[None, 34, 26, 40, 56, 52, 28, 16], la_flex=[None, 56, 64, 52, 34, 36, 34, 29],
               la_twist=[None, 16, 34, 14, -4, -4, 13, 21], la_prot=[None, 4, 12, 2, -12, -12, 0, 2]))

CLIPS = {c.name: c for c in [
    Clip("idle", IDLE_T, idle, loop=True),
    Clip("walk", WALK_T, walk, loop=True, speed=WALK_V),
    Clip("run", RUN_T, run, loop=True, speed=RUN_V),
    Clip("jump_start", JS_T, keyed(_js0, _js), markers=dict(toe_off=.12)),
    Clip("fall", FALL_T, fall, loop=True),
    Clip("land", LAND_T, keyed(_ld0, _ld), markers=dict(contact=0.0, deepest=.13, can_move=.25)),
    Clip("attack_1", A1_T, _a1fn, markers=dict(windup_end=.29, hit_start=.36, hit_end=.50, chain_to_attack_2=A1_CHAIN, recovery_end=A1_T)),
    Clip("attack_2", A2_T, keyed(_a2s, _a2), markers=dict(windup_end=.25, hit_start=.30, hit_end=.43, recovery_end=round(A2_T, 4))),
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
