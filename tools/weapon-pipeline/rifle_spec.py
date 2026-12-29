"""Design contract of the demo-03 rifle ("FR-27 Kestrel", an original fictional carbine).

Single source of truth for dimensions, pivots, travels, node names and clip names.
Model code and animation code both import this module; neither hard-codes these numbers.

Coordinates are BLENDER axes, metres:  +X = shooter's right, +Y = forward (towards the muzzle),
+Z = up.  The glTF exporter maps (x, y, z) -> (x, z, -y), so in the .glb the barrel points
along -Z, +Y is up and +X is right (a Three.js camera looks down -Z, so a camera-parented view
model needs no rotation).

Origin = centre plane of the rifle, top of the pistol grip where it meets the receiver.
"""

NAME = "FR-27 Kestrel"

# ---------------------------------------------------------------- node names (exact, contract)
ROOT = "rifle"                    # static root; the game positions this node
BODY = "body"                     # child of ROOT; whole-weapon motion of the clips (recoil, reload tilt, sway)
MAGAZINE = "magazine"             # child of BODY; rest pose = seated in the mag well
BOLT = "bolt"                     # child of BODY; rest pose = closed (forward)
CHARGING_HANDLE = "charging_handle"   # child of BODY; left side; rest pose = forward
TRIGGER = "trigger"               # child of BODY; rest pose = released
SELECTOR = "selector"             # child of BODY; fire-selector lever, left side (detail, optional motion)
MUZZLE = "muzzle"                 # empty, child of BODY, at the muzzle crown on the bore axis
EJECT = "eject"                   # empty, child of BODY, at the ejection port (right side)
AIM = "aim"                       # empty, child of BODY, on the sight line behind the optic (camera position for ADS)
ANIMATED_NODES = (BODY, MAGAZINE, BOLT, CHARGING_HANDLE, TRIGGER, SELECTOR)
EMPTIES = (MUZZLE, EJECT, AIM)

# ---------------------------------------------------------------- clip names (exact, contract)
CLIP_IDLE, CLIP_FIRE, CLIP_RELOAD = "idle", "fire", "reload"
CLIP_OPTIONAL = ("draw", "inspect")
FPS = 60

# ---------------------------------------------------------------- gameplay numbers the clips are authored for
MAGAZINE_CAPACITY = 30
ROUNDS_PER_MINUTE = 600            # one shot every 0.1 s; `fire` completes its mechanism within that time

# ---------------------------------------------------------------- overall layout
BORE_Z = 0.058                    # height of the bore axis
HALF_W = 0.021                    # half width of the receiver
RECEIVER_Y = (-0.100, 0.210)      # rear face, front face
LOWER_Z = (0.000, 0.040)          # lower receiver bottom / parting line
UPPER_Z = (0.040, 0.092)          # upper receiver; rail sits on top
RAIL_Z = (0.092, 0.101)           # top rail
RAIL_Y = (-0.090, 0.385)
RAIL_HALF_W = 0.0105

HANDGUARD_Y = (0.210, 0.385)
HANDGUARD_HALF_W = 0.022
HANDGUARD_Z = (0.030, 0.086)

BARREL_RADIUS = 0.008
MUZZLE_DEVICE_Y = (0.500, 0.565)
MUZZLE_DEVICE_RADIUS = 0.012
MUZZLE_POS = (0.0, 0.567, BORE_Z)

STOCK_Y = (-0.320, -0.100)        # butt pad at -0.320; mostly behind the first-person camera
STOCK_Z = (-0.040, 0.085)

GRIP_TOP_Y = (-0.045, 0.005)      # the grip hangs below the origin
GRIP_LENGTH = 0.105
GRIP_RAKE_DEG = 17.0              # bottom of the grip sits further back
GRIP_HALF_W = 0.015

TRIGGER_GUARD_Y = (0.005, 0.082)
TRIGGER_GUARD_Z = -0.046          # lowest point
TRIGGER_PIVOT = (0.0, 0.046, -0.002)   # node origin; the blade hangs ~0.030 below
TRIGGER_PULL_DEG = 14.0           # magnitude of the pull; the blade tip moves BACKWARD, which is a NEGATIVE rotation about +X

# ---------------------------------------------------------------- magazine
MAGWELL_Y = (0.095, 0.165)
MAGWELL_MOUTH_Z = -0.025          # bottom edge of the mag well
MAG_SECTION = (0.024, 0.060)      # x, y size of the magazine body
MAG_TOP_Z = 0.034                 # feed lips when seated (inside the receiver)
MAG_BOTTOM_Z = -0.150             # floor plate when seated
MAG_ORIGIN = (0.0, 0.130, MAGWELL_MOUTH_Z)   # node origin: on the magazine axis at the mag-well mouth
MAG_RAKE_DEG = 6.0                # the magazine leans: its bottom sits further FORWARD by this angle (a POSITIVE rotation about +X)
MAG_INSERT_DEPTH = MAG_TOP_Z - MAGWELL_MOUTH_Z   # 0.059: it must travel this far along its axis to clear the well
ROUND_DIAMETER = 0.0095           # the visible top cartridge
ROUND_LENGTH = 0.056

# ---------------------------------------------------------------- bolt / charging handle
EJECTION_PORT_Y = (0.085, 0.160)  # opening in the RIGHT side wall (x = +HALF_W)
EJECTION_PORT_Z = (0.050, 0.076)
BOLT_ORIGIN = (0.0, 0.160, BORE_Z)    # node origin at the bolt face, closed
BOLT_TRAVEL = 0.085               # moves towards -Y when cycling
EJECT_POS = (HALF_W + 0.002, 0.120, 0.064)
EJECT_DIR = (0.86, -0.26, 0.43)   # suggested casing velocity direction (right, slightly back, up); Blender axes

HANDLE_SLOT_Y = (0.0865, 0.1845)   # slot in the LEFT side wall (x = -HALF_W)
HANDLE_Z = 0.072
HANDLE_ORIGIN = (-HALF_W, 0.178, HANDLE_Z)   # node origin on the left wall, handle forward
HANDLE_TRAVEL = 0.085             # moves towards -Y when pulled
HANDLE_KNOB_LENGTH = 0.022        # sticks out towards -X

SELECTOR_ORIGIN = (-HALF_W, -0.012, 0.022)   # left side above the grip; rotates about +X
SELECTOR_THROW_DEG = 45.0

# ---------------------------------------------------------------- sights
OPTIC_Y = (-0.015, 0.050)         # open reflex sight on the rail
OPTIC_WINDOW_Z = 0.132            # centre of the lens window = sight line height
AIM_POS = (0.0, -0.130, OPTIC_WINDOW_Z)
REAR_SIGHT_Y = -0.075
FRONT_SIGHT_Y = 0.365

# ---------------------------------------------------------------- first-person presentation (starting point)
# Position of ROOT in the view-model camera's space, glTF axes (+X right, +Y up, -Z forward), metres.
VIEW_POSITION_GLTF = (0.095, -0.165, -0.215)
VIEW_ROTATION_DEG_GLTF = (1.5, 4.0, 0.0)   # XYZ Euler: slight pitch up, slight yaw towards screen centre
VIEW_FOV_DEG = 50.0               # vertical FOV of a separate view-model camera
VIEW_NEAR = 0.01
