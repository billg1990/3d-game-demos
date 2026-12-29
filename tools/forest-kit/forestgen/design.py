"""The hand-made part of the level: where things are. Everything else is derived from these numbers by rules.

World metres, x = east, z = south (north is -z). Change a number here, re-run build_level.py, look at the previews.
"""
from __future__ import annotations

SIZE = 200.0
SAMPLES = 401
CELL = SIZE / (SAMPLES - 1)
PLAY = 84.0                 # playable rectangle is +-PLAY
CHUNK = 25.0
WATER = -0.6

SPAWN = (0.0, 38.0)
SPAWN_RADIUS = 12.0
GLADE = (-12.0, -52.0)
GLADE_RADIUS = 8.5

# River centreline (upstream = west), continues beyond the world so the ribbon reaches both edges.
RIVER = [(-118, 34), (-104, 31), (-93, 28), (-86, 18), (-92, 3), (-90, -10), (-79, -18), (-66, -12), (-51, -2),
         (-37, -3), (-26, -15), (-14, -20), (-3, -12), (9, -3), (24, 3), (39, -1), (48, -11), (55, -21),
         (66, -29), (79, -26), (89, -19), (92, -6), (85.5, 10.5), (92, 21.5), (103, 25), (118, 28)]
BRIDGE_X = 1.0              # the bridge sits on the centreline where it crosses this x
FORD_X = 54.0

BRIDGE_LENGTH = 12.0
DECK_ABOVE_WATER = 1.0
PAD_BELOW_DECK = 0.02       # ground is this much under the deck top at both ends, so nothing z-fights

OUTCROP = (37.0, -56.0)
OUTCROP_HEIGHT = 5.1
# Rock crags that close the view along the river where it leaves the map: x0, z0, x1, z1, height of the top
CRAGS = [(80.5, -7, 78.5, 30, 16.0), (-80, 0, -78, 36, 16.0),                      # between the playable area and the river
         (98.5, -22, 98, 13, 18.0), (-98.5, -18, -97.5, 17, 19.0),                    # outer side of the last bend
         (89, 34, 100, 34.5, 16.0), (-86, 41, -100, 44, 15.5)]                     # south of the exits

# Trails. "B-" / "B+" stand for the bridge ends (south / north), "F" for the ford centre.
TRAILS = [
    ("main", 1.6, [SPAWN, (1.5, 28), (-3.5, 17), (-6.5, 7), "B+", "B-", (6, -24), (-1, -33), (-9, -42), GLADE]),
    ("north_bank", 1.6, [GLADE, (2, -48), (12, -39), (23, -33), (35, -32), "F-", "F", "F+"]),
    ("south_loop", 1.6, ["F+", (62, -5), (56, 5), (45, 14), (34, 25), (22, 32), (10, 37), SPAWN]),
    ("outcrop", 1.2, [(12, -39), (11, -48), (17, -55), (26, -56), (37, -56)]),
    ("west", 1.2, [(-3.5, 17), (-16, 18), (-29, 13), (-41, 19), (-55, 17), (-62, 6)]),
]

# FPS targets (demo 02 stands training posts on the same spots): x, z, and either "spawn" or a wanted firing distance.
# "spawn" = a range target: it must be seen from the spawn POINT itself, within 45 deg of the spawn direction (north), and it
# faces the spawn. Those get a wide lane free of trunks, pines, bushes, reeds and tall grass, and a gap towards the sun so
# they stand in the light (request of both game teams after measuring what can really be seen: leaves have no colliders).
# The others are found by walking: each gets a firing point on a trail and a trunk-free lane to it, see placement.targets().
# From the spawn (0, 38): 19.6 m at -38 deg, 26.0 m at +35 deg, 38.0 m at -24 deg, 56.8 m at +14 deg.
TARGETS = [(-12, 22.5, "spawn"), (15.0, 16.7, "spawn"), (-34, 31, 34), (38.5, 48, 40), (-15.5, 3.3, "spawn"), (33, 11.5, 14), (14, -17, "spawn")]
SUN_XZ = (0.567, 0.824)     # horizontal direction towards the sun (environment.sun.direction), unit length
SUN_GAP = (11.0, 3.0)       # length and half width of the tree-free gap on the sun side of a range target

# Small natural clearings without trees: x, z, radius
GLADES = [(-58, 14, 8), (-40, 44, 8), (45, 44, 9), (-52, -50, 8), (66, 14, 7), (4, 68, 8), (64, -56, 7), (-70, -36, 6), (-12, -78, 6)]
# Corridors kept free of trunks so there is something to look (and shoot) along: x0, z0, x1, z1, half width
SIGHT_LINES = [(-40, 44, 0, 38, 3.0), (45, 44, 10, 39, 2.5), (-52, -50, -12, -52, 3.0), (0, 38, 4, 68, 2.5), (37, -55, 14, -22, 5.5), (14, -22, 1, -8, 3.0)]
