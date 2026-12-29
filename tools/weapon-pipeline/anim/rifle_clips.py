"""The rifle's choreography. Times in seconds, lengths in metres, angles in degrees, Blender axes.

Signs, seen by the shooter: roll > 0 leans the top to the right (shows the left side), pitch > 0 lifts the muzzle,
yaw > 0 turns the muzzle to the left, x right, y forward, z up.
"""
import math

from mathutils import Vector

import rifle_spec as S
from anim.clip import Clip
from anim.curves import fade_out, fast_in, fast_out, follow, heave, kick, track
from anim.rig import IDENTITY, about, matrix, rot, split

GRAVITY = Vector((0, 0, -9.81))
CHANNELS = ("roll", "pitch", "yaw", "x", "y", "z")


def on_frame(*times):
    """Times moved to the nearest exported frame, so that contacts and events are not lost between two keys."""
    return [round(t * S.FPS) / S.FPS for t in times]


def turn(roll=0.0, pitch=0.0, yaw=0.0):
    return rot("z", yaw) @ rot("x", pitch) @ rot("y", roll)


def held(targets, blows, duration, hz, damping, pivot):
    """Body motion of a weapon held by a springy pair of arms: every channel chases its target track and
    answers the blows; the last 0.15 s fade to exactly the rest pose. Returns t -> (location, rotation)."""
    springs = {c: follow(targets.get(c, lambda t: 0.0), duration, hz, damping, blows.get(c, ())) for c in CHANNELS}
    fade = fade_out(duration, 0.15)

    def pose(t):
        roll, pitch, yaw, x, y, z = (springs[c](t) * fade(t) for c in CHANNELS)
        return about(pivot, turn(roll, pitch, yaw), Vector((x, y, z)))
    return pose


def idle(rig):
    """Breathing: two slow sines whose periods both divide the clip length, so the loop has no seam."""
    duration = 4.0
    shoulder = Vector((0, S.STOCK_Y[0], S.BORE_Z))

    def pose(t):
        a = 2 * math.pi * t / duration
        lift, drift = (1 - math.cos(a)) / 2, math.sin(2 * a)
        return {S.BODY: about(shoulder, turn(0.18 * drift, 0.22 * lift, 0.05 * math.sin(a)),
                              Vector((0.0003 * drift, 0, -0.0012 * lift)))}
    return Clip(S.CLIP_IDLE, duration, pose, loop=True)


def fire(rig):
    """One shot. Automatic fire restarts this clip every 0.1 s, so the whole statement - bolt back, bolt home,
    trigger, kick, recovery - fits into the first 0.1 s and the rest is only the wobble dying out.
    The kick is small on purpose: the game adds its own procedural recoil to the `rifle` node.
    """
    duration, back, closed = 0.25, 2 / S.FPS, 5 / S.FPS
    shoulder = Vector((0, S.STOCK_Y[0], S.STOCK_Z[0]))
    push = kick(-0.009, 0.018, 0.55)
    rise = kick(0.70, 0.024, 0.55)             # peaks a little after the push: rotation follows the shove
    lean = kick(0.60, 0.028, 0.45)
    slam = kick(0.0015, 0.014, 0.50, start=closed)   # the bolt running home nudges the weapon forward again
    cycle = track((0, 0), (back, 1, fast_out), (closed, 0, fast_in))
    trigger = track((0, 0), (1 / S.FPS, 1), (0.045, 1), (0.090, 0))
    fade = fade_out(duration, 0.12)

    def pose(t):
        f = fade(t)
        return {
            S.BODY: about(shoulder, turn(lean(t) * f, rise(t) * f), Vector((0, (push(t) + slam(t)) * f, 0))),
            S.BOLT: (rig.back * S.BOLT_TRAVEL * cycle(t), IDENTITY),
            S.CHARGING_HANDLE: (rig.back * S.HANDLE_TRAVEL * cycle(t), IDENTITY),
            S.TRIGGER: (Vector(), rig.trigger_pull(trigger(t))),
        }
    return Clip(S.CLIP_FIRE, duration, pose, events={"shot": 0.0, "eject": back})


def draw(rig):
    """The rifle swings up from just below the frame, muzzle low, is pulled into the shoulder and settles.
    It starts with speed: a spring that has to get going first would leave the picture empty for a tenth of a second."""
    duration = 0.6
    shoulder, ready = on_frame(0.25, 0.45)
    pivot = Vector((0, S.STOCK_Y[0], S.STOCK_Z[0]))
    targets = {"y": track((0, -0.03), (0.22, 0.006, fast_out), (shoulder, 0.006), (shoulder + 0.05, 0)),
               "pitch": track((0, -16.5), (0.24, 0, fast_out)), "roll": track((0, -30), (0.30, 0)),
               "yaw": track((0, 12), (0.28, 0))}
    blows = {"z": [(0.0, 0.55)], "pitch": [(0.0, 120), (shoulder, 28)], "y": [(shoulder, -0.16)]}
    body = held(targets, blows, duration, 4.2, 0.58, pivot)
    return Clip("draw", duration, lambda t: {S.BODY: body(t)}, events={"raise": 0.0, "shoulder": shoulder, "ready": ready})


def reload(rig):
    """Magazine out, fresh magazine in, charging handle racked - with no hands on screen.

    The body is a spring that chases a few poses and is struck by the mechanism. The magazine is on its guide while
    inside the well and in free fall after it. The fresh one is thrown at the well on one curve that never stops,
    and the weapon dips and cants to meet it: cause and answer have to replace the hand that is not there.
    """
    duration = 2.2
    release, touch, seated = on_frame(0.3667, 1.0833, 1.1833)
    grab, pulled, let_go, home = on_frame(1.4333, 1.5667, 1.6167, 1.6667)
    lower = home + 0.055

    # ---- the slide out of the well fixes when the magazine comes free --------------------------
    clear = S.MAG_INSERT_DEPTH + 0.004
    click, gap = 0.004, 0.05                    # the catch lets go: a small drop, a beat, then it slides
    slide_from, push_out, slope = release + gap, 0.30, 7.0      # leaves with 0.3 m/s, then the pull of gravity along the tilted guide
    exit_time = slide_from + (-push_out + math.sqrt(push_out ** 2 + 2 * slope * (clear - click))) / slope

    # ---- body -------------------------------------------------------------------------------
    pivot = Vector((0, sum(S.MAGWELL_Y) / 2, S.BORE_Z))
    up, look = 0.20, 0.74                       # raised; tilted further to show the empty well
    reach, dip = touch - 0.15, touch - 0.02     # the weapon starts towards the incoming magazine; furthest towards it
    push = seated + 0.03                        # shoved up by the magazine
    racking = grab - 0.09
    targets = {
        "roll": track((0, 0), (up, 34, fast_out), (release + 0.15, 34), (look, 39), (reach, 39), (dip, 47), (push, 32), (racking, 33), (grab, 26), (lower, 26), (lower + 0.2, 0)),
        "pitch": track((0, 0), (up, 15, fast_out), (release + 0.15, 14), (look, 20), (reach, 20), (dip, 12), (push, 15), (racking, 15), (grab, 8), (lower, 8), (lower + 0.18, 0)),
        "yaw": track((0, 0), (up, 28, fast_out), (release + 0.15, 28), (look, 32), (reach, 32), (dip, 27), (push, 28), (racking, 28), (grab, 22), (lower, 22), (lower + 0.2, 0)),
        "x": track((0, 0), (up, 0.010, fast_out), (release + 0.15, 0.010), (look, 0.004), (reach, 0.004), (dip, -0.004), (push, 0.012), (racking, 0.012),
                   (grab, 0.004), (pulled, 0.020), (let_go, 0.020), (home, 0.006), (lower, 0.006), (lower + 0.2, 0)),
        "y": track((0, 0), (up, 0.07, fast_out), (grab, 0.075), (pulled, 0.045), (let_go, 0.045), (home, 0.075), (lower, 0.07), (lower + 0.2, 0)),
        "z": track((0, 0), (up, 0.115, fast_out), (release + 0.15, 0.110), (look, 0.128), (reach, 0.128), (dip, 0.090), (push, 0.114), (racking, 0.112),
                   (grab, 0.094), (pulled, 0.088), (let_go, 0.088), (lower, 0.096), (lower + 0.2, 0)),
    }
    # (time, velocity change): what the mechanism does to the hands
    blows = {
        "z": [(release, -0.10), (exit_time, 0.16), (touch, 0.16), (seated, 0.72), (home, 0.10)],
        "pitch": [(0.0, -60), (exit_time, 40), (touch, 30), (seated, 100), (home, -210)],
        "roll": [(release, 60), (exit_time, -50), (touch, -45), (seated, -130), (pulled, 60), (home, -170)],
        "yaw": [(seated, -40), (home, 70)],
        "x": [(home, -0.28)],
        "y": [(home, 0.45)],
    }
    body = held(targets, blows, duration, 4.2, 0.62, pivot)

    # ---- old magazine: click, slide on its guide, free fall ----------------------------------
    def sliding(t):
        s = max(t - slide_from, 0.0)
        return track((release, 0), (release + 0.02, click, fast_out))(t) + push_out * s + slope * s * s / 2

    def in_root(t, offset, rotation):
        return matrix(*body(t)) @ matrix(rig.rest[S.MAGAZINE] + offset, rotation)

    centre_at = lambda t: in_root(t, rig.mag_down * sliding(t), IDENTITY) @ rig.mag_centre
    drop_centre = centre_at(exit_time)
    drop_speed = (drop_centre - centre_at(exit_time - 0.01)) / 0.01
    drop_turn = split(in_root(exit_time, Vector(), IDENTITY))[1]

    def falling(t):
        """Ballistic in the rifle's root space (the shooter's world), expressed in body space for the node."""
        s = t - exit_time
        centre = drop_centre + drop_speed * s + GRAVITY * s * s / 2
        spin = rot("y", 160 * s) @ rot("x", -230 * s) @ drop_turn
        world = matrix(centre, spin) @ matrix(-rig.mag_centre, IDENTITY)
        location, rotation = split(matrix(*body(t)).inverted() @ world)
        return location - rig.rest[S.MAGAZINE], rotation

    # ---- fresh magazine: one curve from the lower left into the mouth of the well, then driven home
    arrive, brake, reach_from = 0.90, 11.0, 0.42        # speed at the mouth, deceleration on the way, distance at which it appears
    returns = touch - (-arrive + math.sqrt(arrive ** 2 + 2 * brake * reach_from)) / brake
    stroke = seated - touch
    caught = 0.30                                       # speed left after the lips have hit the mouth; the push then speeds up until the stop
    shove = 2 * (S.MAG_INSERT_DEPTH - caught * stroke) / stroke ** 2

    def incoming(t):
        """The curve and the turn both flatten out towards the mouth, so the magazine needs no moment to line up."""
        s = touch - t
        gone = arrive * s + brake * s * s / 2           # distance still to go
        q = gone / reach_from
        offset = rig.mag_down * (S.MAG_INSERT_DEPTH + gone) + Vector((-0.17, 0.06, 0)) * q * q
        return offset, rot("y", 38 * q ** 1.5) @ rot("x", -34 * q ** 1.5)

    def driven(t):
        s = min(t, seated) - touch
        return rig.mag_down * (S.MAG_INSERT_DEPTH - caught * s - shove * s * s / 2), IDENTITY

    def magazine(t):
        if t <= exit_time:
            return rig.mag_down * sliding(t), IDENTITY
        if t < returns:
            return falling(t)
        return incoming(t) if t < touch else driven(t)

    # ---- bolt and handle: a heavy pull, a beat at the stop, then the spring ------------------
    rack = track((grab, 0), (pulled, 1, heave), (let_go, 1), (home, 0, fast_in), (home + 0.025, 0.035), (home + 0.06, 0))

    def pose(t):
        return {
            S.BODY: body(t),
            S.MAGAZINE: magazine(t),
            S.BOLT: (rig.back * S.BOLT_TRAVEL * rack(t), IDENTITY),
            S.CHARGING_HANDLE: (rig.back * S.HANDLE_TRAVEL * rack(t), IDENTITY),
        }
    events = {"mag_out": release, "mag_touch": touch, "mag_in": seated, "handle_pull": grab, "handle_back": pulled,
              "charge": let_go, "bolt_home": home, "ready": on_frame(1.9667)[0]}
    return Clip(S.CLIP_RELOAD, duration, pose, events=events)


def inspect(rig):
    """Look the rifle over: left side, handle pulled to the stop and let go, selector on and off, then the
    right side with the ejection port, tipped up so that it catches the light of the sky, and back."""
    duration = 3.5
    grab, back, let_go, home = on_frame(0.55, 0.7333, 1.05, 1.10)
    on, off = on_frame(1.35, 1.65)
    turn_over, right, leave, rest = 1.78, 2.23, 2.75, 3.10
    flip = (turn_over + right) / 2              # half-way round the stock points at the eye: hold the rifle further out
    pivot = Vector((0, sum(S.MAGWELL_Y) / 2, S.BORE_Z))
    targets = {
        "roll": track((0, 0), (0.35, 30), (grab, 30), (back, 25), (let_go, 25), (turn_over, 24), (right, -60), (leave, -54), (rest, 0)),
        "pitch": track((0, 0), (0.35, 10), (grab, 11), (back, 7), (let_go, 8), (turn_over, 13), (right, 10), (leave, 14), (rest, 0)),
        "yaw": track((0, 0), (0.35, 30), (turn_over, 36), (right, -46), (leave, -52), (rest, 0)),
        "x": track((0, 0), (0.35, 0), (grab, 0), (back, 0.014), (let_go, 0.014), (home, 0), (turn_over, 0.01), (right, -0.15), (leave, -0.14), (rest, 0)),
        "y": track((0, 0), (0.35, 0.07), (grab, 0.07), (back, 0.045), (let_go, 0.045), (home, 0.07), (turn_over, 0.07), (flip, 0.17), (right, 0.12), (leave, 0.12), (rest, 0)),
        "z": track((0, 0), (0.35, 0.105), (turn_over, 0.115), (right, 0.12), (leave, 0.115), (rest, 0)),
    }
    blows = {"pitch": [(home, -130)], "roll": [(back, 40), (home, -110), (on, 60), (off, -60)], "x": [(home, -0.18)], "y": [(home, 0.30)]}
    body = held(targets, blows, duration, 3.4, 0.68, pivot)
    rack = track((grab, 0), (back, 1, heave), (let_go, 1), (home, 0, fast_in))
    lever = track((on - 0.05, 0), (on, 1, fast_in), (off - 0.05, 1), (off, 0, fast_in))

    def pose(t):
        return {
            S.BODY: body(t),
            S.BOLT: (rig.back * S.BOLT_TRAVEL * rack(t), IDENTITY),
            S.CHARGING_HANDLE: (rig.back * S.HANDLE_TRAVEL * rack(t), IDENTITY),
            S.SELECTOR: (Vector(), rig.selector_turn(S.SELECTOR_THROW_DEG * lever(t))),
        }
    events = {"handle_pull": grab, "handle_back": back, "charge": home, "bolt_home": home, "selector": on, "selector_back": off}
    return Clip("inspect", duration, pose, events=events)


CLIPS = (idle, fire, reload, draw, inspect)
