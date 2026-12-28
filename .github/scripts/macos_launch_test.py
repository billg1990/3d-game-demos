#!/usr/bin/env python3
"""Start an exported Godot game on a CI runner, record frames, and judge whether it really ran.

    macos_launch_test.py --exe <binary inside the .app> --out <evidence folder> [options]
                         [-- <game arguments>]

The game renders a fixed number of frames with Godot's movie writer and quits by itself. This script
runs it, keeps the log, picks three frames as evidence, checks the last one is not blank, and reports
the facts as GitHub annotations and in the job summary.

Result (also in <out>/launch.json):
  PASS     exit code 0, all frames written, no ERROR lines, last frame not blank.         exit code 0
  WARNING  the engine started, but the renderer did not, or something after it went       exit code 0
           wrong. A CI virtual machine has a virtual GPU, so this says little about a real Mac.
  FAIL     the program died or hung before the engine said hello, or could not read its   exit code 1
           game data. That is never the GPU's fault: signature, missing library, bad pack.

The game runs on a pseudo-terminal, not with its output in a file. A release build of Godot does not
flush stdout, so when a game writing to a file is killed or crashes, the start of its log (version,
renderer) is lost; on a terminal every line arrives at once. It also gives real start-up times.

If the game prints a line with "first frame rendered", its time is reported as the start-up time, and
the speed is counted from there. In GitHub Actions the result is also the step output `outcome`.

Standard library only. Also runs on Linux, which is how it was tested.
"""

from __future__ import annotations

import argparse
import json
import os
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]")
# Written by ProjectSettings when the .pck is missing or unreadable.
BAD_PACK = re.compile(r"Couldn't load project data|Couldn't load file.*project\.binary")


def run_on_terminal(command: list[str], log_path: Path, timeout: float, on_timeout: Path) -> dict:
    """Runs the command and returns exit code, timing and output lines with their arrival times."""
    master, slave = pty.openpty()
    start = time.monotonic()
    result: dict = {"timed_out": False, "exit_code": None, "signal": None, "spawn_error": None}
    lines: list[tuple[float, str]] = []
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=slave, stderr=slave)
    except OSError as error:
        os.close(slave)
        os.close(master)
        log_path.write_text(f"could not start: {error}\n")
        return result | {"spawn_error": str(error), "seconds": 0.0, "lines": lines}

    pending = b""
    kill_at = 0.0
    with log_path.open("w", encoding="utf-8") as log:
        while True:
            # Our copy of `slave` stays open, so output written just before the exit is not lost.
            exited = process.poll() is not None
            readable, _, _ = select.select([master], [], [], 0.1 if exited else 0.25)
            if readable:
                pending += os.read(master, 65536)
                *complete, pending = pending.split(b"\n")
                for raw in complete:
                    text = ANSI.sub(b"", raw).decode("utf-8", "replace").rstrip("\r")
                    lines.append((time.monotonic() - start, text))
                    log.write(text + "\n")
                log.flush()
            elif exited:
                break
            now = time.monotonic()
            if not result["timed_out"] and now - start > timeout:
                result["timed_out"] = True
                # A game that hangs at start-up is probably showing an alert box: take its picture.
                if shutil.which("screencapture"):
                    subprocess.run(["screencapture", "-x", str(on_timeout)], timeout=30, check=False)
                process.terminate()
                kill_at = time.monotonic() + 5
            elif result["timed_out"] and now > kill_at and not exited:
                process.kill()
        if pending:
            text = ANSI.sub(b"", pending).decode("utf-8", "replace")
            lines.append((time.monotonic() - start, text))
            log.write(text + "\n")
    os.close(slave)
    os.close(master)
    code = process.returncode
    result["exit_code"] = code
    if code < 0:
        try:
            result["signal"] = signal.Signals(-code).name
        except ValueError:
            result["signal"] = f"signal {-code}"
    return result | {"seconds": time.monotonic() - start, "lines": lines}


def read_png(path: Path) -> tuple[int, int, int, bytearray]:
    """Decodes a non-interlaced RGB or RGBA PNG: (width, height, channels, pixels as 8-bit values).

    Godot writes 16 bits per value when the picture is HDR; then only the high bytes are returned.
    """
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    position, compressed, header = 8, b"", None
    while position < len(data):
        size, kind = struct.unpack_from(">I4s", data, position)
        body = data[position + 8 : position + 8 + size]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            compressed += body
        position += size + 12
    if header is None:
        raise ValueError("no IHDR chunk")
    width, height, depth, colour, _, _, interlace = header
    if depth not in (8, 16) or colour not in (2, 6) or interlace:
        raise ValueError(f"unsupported PNG (depth {depth}, colour type {colour}, interlace {interlace})")
    channels = 3 if colour == 2 else 4
    step = channels * depth // 8  # bytes per pixel; the filters work on bytes
    stride = width * step
    raw = zlib.decompress(compressed)
    pixels = bytearray()
    previous = bytearray(stride)
    for row in range(height):
        offset = row * (stride + 1)
        method = raw[offset]
        line = bytearray(raw[offset + 1 : offset + 1 + stride])
        if method == 1:
            for i in range(step, stride):
                line[i] = (line[i] + line[i - step]) & 255
        elif method == 2:
            for i in range(stride):
                line[i] = (line[i] + previous[i]) & 255
        elif method == 3:
            for i in range(stride):
                left = line[i - step] if i >= step else 0
                line[i] = (line[i] + (left + previous[i]) // 2) & 255
        elif method == 4:
            for i in range(stride):
                a = line[i - step] if i >= step else 0
                b = previous[i]
                c = previous[i - step] if i >= step else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif method != 0:
            raise ValueError(f"unknown PNG filter {method}")
        pixels += line
        previous = line
    return width, height, channels, pixels if depth == 8 else pixels[0::2]


def picture_stats(path: Path) -> dict:
    """A picture of space is mostly black, so 'not blank' means: some bright pixels, many colours."""
    width, height, channels, pixels = read_png(path)
    count = width * height
    brightness = [
        max(r, g, b)
        for r, g, b in zip(pixels[0::channels], pixels[1::channels], pixels[2::channels])
    ]
    colours = len(set(zip(pixels[0::channels], pixels[1::channels], pixels[2::channels])))
    bright = sum(1 for value in brightness if value > 40) / count
    return {
        "width": width,
        "height": height,
        "brightest": max(brightness),
        "bright_percent": round(100 * bright, 2),
        "colours": colours,
        "blank": max(brightness) < 60 or bright < 0.001 or colours < 32,
    }


def annotate(level: str, title: str, message: str) -> None:
    """One GitHub annotation (readable through the REST API) and one line in the job summary."""
    escaped = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{level} title={title}::{escaped}", flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"- **{title}** ({level}): {message.replace(chr(10), '<br>')}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch test for an exported Godot game.")
    parser.add_argument("--exe", required=True, help="the program to start")
    parser.add_argument("--out", required=True, type=Path, help="folder for the evidence")
    parser.add_argument("--frames", type=int, default=150)
    parser.add_argument("--resolution", default="1280x720")
    parser.add_argument("--label", default="Launch test", help="title of the annotations")
    parser.add_argument("--timeout", type=float, default=180, help="seconds")
    parser.add_argument("--engine-arg", action="append", default=[], help="extra engine option")
    parser.add_argument("game_args", nargs="*", help="arguments for the game, after --")
    options = parser.parse_args()

    out: Path = options.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    frames_dir = out.parent / (out.name + "-frames")
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir()

    command = [
        options.exe,
        "--resolution", options.resolution,
        "--fixed-fps", "30",
        "--write-movie", str(frames_dir / "frame.png"),
        "--quit-after", str(options.frames),
        *options.engine_arg,
    ]  # fmt: skip
    if options.game_args:
        command += ["--", *options.game_args]
    print("running:", command, flush=True)
    run = run_on_terminal(command, out / "run.log", options.timeout, out / "timeout-screen.png")
    lines: list[tuple[float, str]] = run.pop("lines")
    print(*(f"{when:7.2f}  {text}" for when, text in lines), sep="\n", flush=True)

    def first(pattern: str) -> tuple[float, str] | None:
        return next(((when, text) for when, text in lines if re.search(pattern, text)), None)

    engine = first(r"^Godot Engine v")
    renderer = first(r" Using Device")
    first_frame = first(r"first frame rendered")
    recorded = first(r"^Done recording movie")
    errors = [text for _, text in lines if re.search(r"\bERROR:|Parse Error|crashed with signal", text)]
    warnings = [text for _, text in lines if re.search(r"\bWARNING:", text)]
    bad_pack = any(BAD_PACK.search(text) for _, text in lines)

    frames = sorted(frames_dir.glob("frame*.png"))
    picture: dict = {}
    if frames:
        for name, frame in (("first", frames[0]), ("middle", frames[len(frames) // 2]), ("last", frames[-1])):
            shutil.copyfile(frame, out / f"frame-{name}.png")
        try:
            picture = picture_stats(frames[-1])
        except (ValueError, zlib.error, struct.error, IndexError) as error:
            picture = {"blank": None, "error": str(error)}

    if run["timed_out"]:
        ending = f"stopped by the {options.timeout:.0f} s time limit"
    elif run["spawn_error"]:
        ending = f"could not be started: {run['spawn_error']}"
    else:
        ending = f"exit code {run['exit_code']}" + (f" ({run['signal']})" if run["signal"] else "")

    problems = []
    if run["exit_code"] != 0 or run["timed_out"]:
        problems.append(ending)
    if len(frames) < options.frames:
        problems.append(f"only {len(frames)} of {options.frames} frames written")
    if errors:
        problems.append(f"{len(errors)} error lines, first: {errors[0]}")
    if frames and picture.get("blank") is not False:
        problems.append(f"last frame looks blank or unreadable: {picture}")

    if engine is None or bad_pack:
        outcome, level = "FAIL", "error"
        headline = (
            "The engine started but could not read the game data (.pck)."
            if bad_pack
            else "The program ended before the engine printed its version. This is not a GPU problem; "
            "SIGKILL here usually means that macOS rejected the code signature."
        )
    elif renderer is None:
        outcome, level = "WARNING", "warning"
        headline = (
            "The program and engine start, but no renderer came up in this virtual machine. "
            "This does not show that it fails on a real Mac, and it does not show that it works."
        )
    elif problems:
        outcome, level = "WARNING", "warning"
        headline = "The game started and a renderer came up, but the run was not clean."
    else:
        outcome, level = "PASS", "notice"
        headline = "The game started, rendered every frame and quit cleanly."

    facts = [headline, f"Ending: {ending} after {run['seconds']:.1f} s."]
    facts.append(f"Renderer: {renderer[1]} (at {renderer[0]:.1f} s)" if renderer else "Renderer: none")
    facts.append(f"Frames: {len(frames)} of {options.frames}. Last frame: {picture or 'none'}")
    if first_frame:
        facts.append(f"First frame after {first_frame[0]:.1f} s: {first_frame[1]}")
    if first_frame and recorded and len(frames) > 1:
        rate = (len(frames) - 1) / max(recorded[0] - first_frame[0], 0.001)
        facts.append(f"Speed after that: {rate:.1f} frames/s including PNG writing (virtual GPU, not a benchmark).")
    if problems:
        facts.append("Problems: " + "; ".join(problems))
    if engine is None and lines:
        facts.append("Last output: " + " | ".join(text for _, text in lines[-5:]))
    annotate(level, f"{options.label} {outcome}", "\n".join(facts))
    if errors:
        annotate("warning", f"{options.label} - error lines", "\n".join(errors[:15]))
    if warnings:
        annotate("warning", f"{options.label} - engine warnings", "\n".join(warnings[:15]))

    record = {
        "outcome": outcome,
        "engine": engine[1] if engine else None,
        "engine_seconds": engine[0] if engine else None,
        "renderer": renderer[1] if renderer else None,
        "renderer_seconds": renderer[0] if renderer else None,
        "first_frame": first_frame[1] if first_frame else None,
        "first_frame_seconds": first_frame[0] if first_frame else None,
        "frames": len(frames),
        "picture": picture,
        "problems": problems,
        "errors": errors,
        "warnings": warnings,
        "command": command,
        **run,
    }
    (out / "launch.json").write_text(json.dumps(record, indent=2) + "\n")
    shutil.rmtree(frames_dir, ignore_errors=True)
    if step_output := os.environ.get("GITHUB_OUTPUT"):
        with open(step_output, "a", encoding="utf-8") as file:
            file.write(f"outcome={outcome}\n")
    return 1 if outcome == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
