"""BVH motion-capture files as arrays (numpy only)."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from charlib import gltf_io as g  # noqa: E402


class Bvh:
    """names, parents, offsets (J, 3), fps, and per frame: rot (F, J, 4) and pos (F, J, 3), both global."""

    def __init__(self, path):
        self.path = Path(path)
        lines = self.path.read_text(errors="replace").splitlines()
        self.names, self.parents, offsets, channels, stack, end = [], [], [], [], [], False
        for at, line in enumerate(lines):
            words = line.split()
            if not words:
                continue
            if words[0] in ("ROOT", "JOINT"):
                self.names.append(words[1])
                self.parents.append(stack[-1] if stack else -1)
            elif words[0] == "End":
                end = True
            elif words[0] == "{":
                stack.append(-2 if end else len(self.names) - 1)
            elif words[0] == "}":
                if stack.pop() == -2:
                    end = False
            elif words[0] == "OFFSET" and not end:
                offsets.append([float(w) for w in words[1:4]])
            elif words[0] == "CHANNELS":
                channels.append([w.lower() for w in words[2:]])
            elif words[0] == "MOTION":
                break
        frames = int(lines[at + 1].split()[-1])
        self.fps = round(1 / float(lines[at + 2].split()[-1]), 2)
        data = np.array([[float(v) for v in row.split()] for row in lines[at + 3:at + 3 + frames]])
        if data.shape != (frames, sum(map(len, channels))):
            raise ValueError(f"{path}: {data.shape} values for {frames} frames")
        self.offsets, self.index = np.array(offsets), {n: i for i, n in enumerate(self.names)}
        self.rot, self.pos = np.empty((frames, len(self.names), 4)), np.empty((frames, len(self.names), 3))
        col = 0
        for j, kinds in enumerate(channels):
            q, shift = np.tile([0.0, 0, 0, 1], (frames, 1)), np.tile(self.offsets[j], (frames, 1))
            for kind in kinds:
                value, axis = data[:, col], "xyz".index(kind[0])
                col += 1
                if kind.endswith("position"):
                    shift[:, axis] = value + (0 if self.parents[j] < 0 else self.offsets[j, axis])
                else:
                    turn = np.zeros((frames, 4))
                    turn[:, axis], turn[:, 3] = np.sin(np.radians(value) / 2), np.cos(np.radians(value) / 2)
                    q = g.qmul(q, turn)
            p = self.parents[j]
            self.rot[:, j] = q if p < 0 else g.qmul(self.rot[:, p], q)
            self.pos[:, j] = shift if p < 0 else self.pos[:, p] + g.qrot(self.rot[:, p], shift)

    def __len__(self):
        return len(self.rot)

    def leg_length(self):
        thigh, shin, foot = (self.pos[0, self.index[n]] for n in ("LeftUpLeg", "LeftLeg", "LeftFoot"))
        return float(np.linalg.norm(shin - thigh) + np.linalg.norm(foot - shin))
