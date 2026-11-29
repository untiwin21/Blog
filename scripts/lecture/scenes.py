"""Validated numerical demonstrations used by Lecture Studio's video compositor."""

from math import cos, exp, hypot, isfinite, pi, sin, sqrt
from pathlib import Path
import subprocess

import composer


TYPES = {"step_response", "value_iteration", "two_link_arm", "gradient_descent", "matrix_transform"}
WIDTH, HEIGHT = 768, 420
INK, PAPER, ACCENT, HIGHLIGHT = "#142d36", "#f3faf7", "#08786f", "#a13b28"


def number(value, default, minimum, maximum):
    value = default if value is None else value
    if type(value) not in (int, float) or not isfinite(value) or not minimum <= value <= maximum:
        raise ValueError("시각화 입력 수치가 지원 범위를 벗어났습니다.")
    return float(value)


def scene_spec(raw):
    if isinstance(raw, dict) and raw.get("kind") == "composition":
        return composer.validate(raw)
    if not isinstance(raw, dict) or raw.get("kind") not in TYPES:
        raise ValueError("지원하는 공학 장면 유형이 아닙니다.")
    kind = raw["kind"]
    parameters = {
        "step_response": (("damping", .35, .08, 1), ("omega", 2, .5, 5)),
        "value_iteration": (("discount", .9, .1, .99),),
        "two_link_arm": (("l1", 1, .25, 2), ("l2", .7, .25, 2), ("q1", 1.05, -pi, pi), ("q2", -1.3, -pi, pi)),
        "gradient_descent": (("start", 2.2, -3, 3), ("rate", .16, .03, .45)),
        "matrix_transform": (("a", 1, -2, 2), ("b", .65, -2, 2), ("c", 0, -2, 2), ("d", 1, -2, 2)),
    }[kind]
    if set(raw) - {"kind", *(name for name, *_ in parameters)}:
        raise ValueError("공학 장면에 정의하지 않은 속성이 있습니다.")
    return {"kind": kind, **{name: number(raw.get(name), default, lo, hi) for name, default, lo, hi in parameters}}


def step_value(t, damping, omega):
    if damping == 1:
        return 1 - exp(-omega * t) * (1 + omega * t)
    wd = omega * sqrt(1 - damping ** 2)
    return 1 - exp(-damping * omega * t) * (cos(wd * t) + damping * omega / wd * sin(wd * t))


def arm_points(l1, l2, q1, q2):
    elbow = (l1 * cos(q1), l1 * sin(q1))
    return elbow, (elbow[0] + l2 * cos(q1 + q2), elbow[1] + l2 * sin(q1 + q2))


def grid_values(discount, sweeps):
    """Deterministic 4x4 MDP, reward +1 on entering the terminal, zero otherwise."""
    values = [0.0] * 16
    for _ in range(sweeps):
        updated = values[:]
        for index in range(15):
            row, col = divmod(index, 4)
            neighbors = {max(0, row - 1) * 4 + col, min(3, row + 1) * 4 + col,
                         row * 4 + max(0, col - 1), row * 4 + min(3, col + 1)}
            updated[index] = max(1 if next_state == 15 else discount * values[next_state] for next_state in neighbors)
        values = updated
    return values


def canvas(title, label):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 66), fill=INK)
    font = composer.font(23)
    draw.text((29, 34), title, font=font, fill="white", anchor="lm")
    draw.text((29, 389), label, font=composer.font(16), fill=INK, anchor="lm")
    return image, draw, font


def plot(draw, trace, xmin, xmax, ymin, ymax, xlabel, ylabel):
    x0, y0, x1, y1 = 95, 90, 711, 344
    loc = lambda x, y: (x0 + (x - xmin) / (xmax - xmin) * (x1 - x0),
                        y1 - (y - ymin) / (ymax - ymin) * (y1 - y0))
    draw.rectangle((x0, y0, x1, y1), outline="#6c8c8a")
    for i in range(5):
        x, y = loc(xmin + (xmax - xmin) * i / 4, ymin + (ymax - ymin) * i / 4)
        draw.line((x, y0, x, y1), fill="#d3e4e1")
        draw.line((x0, y, x1, y), fill="#d3e4e1")
        draw.text((x, y1 + 10), f"{xmin + (xmax - xmin) * i / 4:.2g}", fill=INK, font=composer.font(14), anchor="mt")
        draw.text((x0 - 9, y), f"{ymin + (ymax - ymin) * i / 4:.2g}", fill=INK, font=composer.font(14), anchor="rm")
    points = [loc(*point) for point in trace]
    if len(points) > 1:
        draw.line(points, fill=ACCENT, width=4)
    x, y = points[-1]
    draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=ACCENT)
    draw.text((x1, y1 + 25), xlabel, fill=INK, font=composer.font(15), anchor="rt")
    draw.text((x0, y0 - 10), ylabel, fill=INK, font=composer.font(15), anchor="lb")
    return loc


def scene_frame(raw, progress):
    s = scene_spec(raw)
    return _scene_frame(s, progress)


def _scene_frame(s, progress):
    if s["kind"] == "composition":
        return composer.frame(s, progress)
    progress = min(1, max(0, progress))
    kind = s["kind"]
    if kind == "step_response":
        zeta, wn = s["damping"], s["omega"]
        horizon = min(20, 12 / wn)
        t = progress * horizon
        image, draw, _ = canvas("Second-order unit step response", f"damping ratio = {zeta:g}    natural frequency = {wn:g} rad/s    t = {t:.2f} s")
        loc = plot(draw, [(t * i / 110, step_value(t * i / 110, zeta, wn)) for i in range(111)],
                   0, horizon, 0, 2, "Time (s)", "Response y(t)")
        draw.line((*loc(0, 1), *loc(horizon, 1)), fill=HIGHLIGHT, width=1)
        return image
    if kind == "gradient_descent":
        x, rate = s["start"], s["rate"]
        iteration = round(progress * 15)
        for _ in range(iteration):
            x -= rate * 2 * x
        image, draw, _ = canvas("Gradient descent on f(x) = x²", f"Step {iteration}    learning rate = {rate:g}    x = {x:.3f}")
        loc = plot(draw, [(i / 10, (i / 10) ** 2) for i in range(-32, 33)], -3.2, 3.2, 0, 11, "x", "f(x)")
        px, py = loc(x, x * x)
        draw.ellipse((px - 9, py - 9, px + 9, py + 9), fill=HIGHLIGHT)
        return image
    if kind == "value_iteration":
        discount = s["discount"]
        sweep = round(progress * 7)
        image, draw, font = canvas("4 × 4 Gridworld · Value iteration", f"Sweep {sweep}    discount = {discount:g}    reward +1 when entering goal")
        for i, value in enumerate(grid_values(discount, sweep)):
            row, col = divmod(i, 4)
            x, y = 241 + col * 70, 81 + row * 70
            shade = int(244 - 97 * value)
            draw.rectangle((x, y, x + 66, y + 66), fill=(shade, 246, 226), outline=ACCENT)
            draw.text((x + 33, y + 33), "Goal" if i == 15 else f"{value:.2f}", font=font, fill=INK, anchor="mm")
        return image
    if kind == "two_link_arm":
        l1, l2, q1, q2 = (s[key] for key in ("l1", "l2", "q1", "q2"))
        first, second = progress * q1, progress * q2
        image, draw, _ = canvas("Planar two-link forward kinematics", f"L1 = {l1:g} m, L2 = {l2:g} m    q1 = {first:.2f} rad, q2 = {second:.2f} rad")
        scale = 133 / (l1 + l2)
        origin = (385, 222)
        draw.line((222, 222, 553, 222), fill="#8ea6a7")
        draw.line((385, 79, 385, 365), fill="#8ea6a7")
        draw.text((545, 229), "x", fill=INK)
        draw.text((394, 82), "y", fill=INK)
        elbow, tip = arm_points(l1, l2, first, second)
        map_point = lambda point: (origin[0] + point[0] * scale, origin[1] - point[1] * scale)
        trail = [map_point(arm_points(l1, l2, q1 * progress * i / 30, q2 * progress * i / 30)[1]) for i in range(31)]
        draw.line(trail, fill="#90bfb6", width=3)
        e, t = map_point(elbow), map_point(tip)
        draw.line((origin, e), fill=ACCENT, width=9)
        draw.line((e, t), fill=HIGHLIGHT, width=9)
        for x, y in (origin, e, t):
            draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=INK)
        return image
    a, b, c, d = (s[key] for key in ("a", "b", "c", "d"))
    image, draw, _ = canvas("Matrix transformation of a coordinate grid", f"A = [{a:g}, {b:g}; {c:g}, {d:g}]    v ↦ ((1 − u)I + uA)v   u = {progress:.2f}")
    position = lambda x, y: (384 + 24 * ((1 - progress) * x + progress * (a * x + b * y)),
                             220 - 24 * ((1 - progress) * y + progress * (c * x + d * y)))
    for line in range(-2, 3):
        draw.line((position(line, -2), position(line, 2)), fill="#bfd3cd", width=2)
        draw.line((position(-2, line), position(2, line)), fill="#bfd3cd", width=2)
    draw.line((position(0, 0), position(1, 0)), fill=ACCENT, width=7)
    draw.line((position(0, 0), position(0, 1)), fill=HIGHLIGHT, width=7)
    return image


def render_scene(spec, path, seconds, start_fraction=0, end_fraction=1):
    spec = scene_spec(spec)
    fps = 30
    width, height = (composer.WIDTH, composer.HEIGHT) if spec["kind"] == "composition" else (WIDTH, HEIGHT)
    frames = max(2, round(seconds * fps))
    command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-video_size", f"{width}x{height}", "-framerate", str(fps), "-i", "pipe:0",
               "-c:v", "libx264", "-preset", "veryfast", "-threads", "2", "-pix_fmt", "yuv420p", "-y", str(Path(path))]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        try:
            for index in range(frames):
                fraction = start_fraction + (end_fraction - start_fraction) * index / (frames - 1)
                encoder.stdin.write(_scene_frame(spec, fraction).tobytes())
            encoder.stdin.close()
            if encoder.wait(timeout=90):
                raise ValueError("공학 시각화 클립 인코딩에 실패했습니다.")
        finally:
            if encoder.poll() is None:
                encoder.kill()
