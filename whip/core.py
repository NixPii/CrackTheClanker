"""Whip physics and appearance. No UI code here: front ends just draw the lines."""

import math
from collections import deque

SEGMENTS = 30
HANDLE = 4  # segments that make up the stiff grip
SEG_LEN = 12.0
DT = 1 / 120
GRAVITY = 1500.0
DRAG = 0.988
ITERATIONS = 18
TIP_LIGHTNESS = 5.0  # how much easier the tip is to move than the grip
CRACK_SPEED = 4500.0  # tip speed in px/s; raise it if the whip cracks too easily
JUMP_SPEED = 17000.0  # px/s; faster than any hand
MAX_LAG = 0.1  # seconds to catch up on after a stall
COOLDOWN = 2.5  # seconds. A quick double Ctrl+C would quit many CLI tools.
ARM_DELAY = 0.6
FLASH_TIME = 0.4
NOTICE_TIME = 1.6
GOLD = (1.0, 0.82, 0.2)


class Whip:
    def __init__(self, crack_speed=CRACK_SPEED, cooldown=COOLDOWN):
        self.crack_speed = crack_speed
        self.cooldown = cooldown
        self.weight = [1 + TIP_LIGHTNESS * (i / SEGMENTS) ** 2 for i in range(SEGMENTS + 1)]
        self.weight[0] = 0.0  # held by the hand
        self.since_crack = math.inf
        self.crack_at = (0.0, 0.0)
        self.power = 1.0
        self.notice = ""
        self.banner = ""  # shown above the hand all the time
        self.put_away()

    def put_away(self):
        self.points, self.prev, self.hand = [], [], None
        self.trail = deque(maxlen=14)
        self.dropped = False
        self.age = self.lag = 0.0

    def reset(self, x, y):
        """Hang the whip from (x, y), at rest."""
        self.put_away()
        self.points = [[x, y + i * SEG_LEN] for i in range(SEGMENTS + 1)]
        self.prev = [p[:] for p in self.points]
        self.hand = (x, y)

    def drop(self):
        self.dropped = True

    def fallen(self, floor):
        return self.dropped and (self.age > 3 or all(p[1] > floor for p in self.points))

    def update(self, x, y, elapsed):
        """Advance the simulation with the hand moving to (x, y). True on a crack."""
        if not self.dropped:
            moved = math.dist(self.hand, (x, y)) if self.hand else math.inf
            if moved > 280 and moved > JUMP_SPEED * max(elapsed, 1 / 60):
                self.reset(x, y)  # first sighting, or the pointer was moved by a program
            elif elapsed > MAX_LAG:
                # The whole movement in so little time would be a flick, so carry the whip part of the way.
                part = 1 - MAX_LAG / elapsed
                dx, dy = (x - self.hand[0]) * part, (y - self.hand[1]) * part
                for p in (*self.points, *self.prev):
                    p[0] += dx
                    p[1] += dy
                self.hand = tuple(self.points[0])
        self.lag = min(self.lag + elapsed, MAX_LAG)
        steps = int(self.lag / DT)
        if not steps:
            return False
        self.lag -= steps * DT
        cracked = False
        x0, y0 = self.hand or (x, y)
        for i in range(1, steps + 1):
            t = i / steps
            cracked |= self._step(x0 + (x - x0) * t, y0 + (y - y0) * t)
        self.hand = (x, y)
        return cracked

    def _step(self, hx, hy):
        self.age += DT
        self.since_crack += DT
        points, prev = self.points, self.prev
        for p, q in zip(points, prev):
            vx, vy = (p[0] - q[0]) * DRAG, (p[1] - q[1]) * DRAG
            q[0], q[1] = p
            p[0] += vx
            p[1] += vy + GRAVITY * DT * DT
        if self.dropped:
            self.weight[0] = 1.0
        else:
            self.weight[0] = 0.0
            points[0][:] = hx, hy
        for _ in range(ITERATIONS):
            for i in range(SEGMENTS):
                self._pull(i, i + 1, SEG_LEN, 1.0)
                # Resist folding: rigid grip, then ever softer leather.
                if i + 2 <= SEGMENTS:
                    stiff = 1.0 if i < HANDLE - 1 else 0.25 * (1 - i / SEGMENTS) ** 2
                    self._pull(i, i + 2, 2 * SEG_LEN, stiff)
        self.trail.append(tuple(points[-1]))

        speed = math.dist(points[-1], prev[-1]) / DT
        if (speed > self.crack_speed and not self.dropped
                and self.age > ARM_DELAY and self.since_crack > self.cooldown):
            self.since_crack = 0.0
            self.crack_at = tuple(points[-1])
            self.power = min(speed / self.crack_speed, 2.0)
            self.notice = ""
            return True
        return False

    def _pull(self, i, j, length, stiffness):
        a, b = self.points[i], self.points[j]
        wa, wb = self.weight[i], self.weight[j]
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1e-6
        k = stiffness * (d - length) / d / (wa + wb)
        a[0] += dx * k * wa
        a[1] += dy * k * wa
        b[0] -= dx * k * wb
        b[1] -= dy * k * wb

    def lines(self):
        """Round-capped lines to draw: (x1, y1, x2, y2, width, (r, g, b, a))."""
        if not self.points:
            return []
        out = []
        trail = list(self.trail)
        for i, (a, b) in enumerate(zip(trail, trail[1:])):
            if math.dist(a, b) > 12:  # only a fast tip leaves a streak
                fade = (i + 1) / len(trail)
                out.append((*a, *b, 5 * fade, (1.0, 0.95, 0.8, 0.35 * fade)))

        curve = smooth(self.points)
        n = len(curve) - 1
        grip = HANDLE / SEGMENTS
        body = []
        for i in range(n):
            t = i / n
            if t < grip:
                width = 14.0
                color = (0.16, 0.08, 0.04) if i % 4 < 2 else (0.27, 0.14, 0.07)
            else:
                width = 9.0 * (1 - t) ** 0.8 + 1.8
                color = (0.62, 0.35, 0.15) if i % 4 < 2 else (0.47, 0.25, 0.10)
            body.append((*curve[i], *curve[i + 1], width, (*color, 1.0)))
        out += [(a, b, c, d, w + 3, (0.07, 0.03, 0.01, 1.0)) for a, b, c, d, w, _ in body]
        out += body

        (x0, y0), (x1, y1) = self.points[-2:]  # frayed cracker at the tip
        angle = math.atan2(y1 - y0, x1 - x0)
        for spread in (-0.45, 0.0, 0.45):
            out.append((x1, y1, x1 + 13 * math.cos(angle + spread),
                        y1 + 13 * math.sin(angle + spread), 1.6, (0.93, 0.85, 0.68, 1.0)))

        if self.since_crack < FLASH_TIME:
            t = self.since_crack / FLASH_TIME
            cx, cy = self.crack_at
            inner = (12 + 55 * t) * self.power
            for i in range(12):
                c, s = math.cos(i * math.tau / 12), math.sin(i * math.tau / 12)
                outer = inner + (34 if i % 2 else 18) * self.power * (1 - t)
                out.append((cx + c * inner, cy + s * inner, cx + c * outer, cy + s * outer,
                            5 * (1 - t) + 1, (*GOLD, 1 - t)))
        return out

    def labels(self):
        """Text to draw: (text, x, y, size, (r, g, b, a)), x being the centre."""
        x, y = self.crack_at
        out = []
        if self.since_crack < FLASH_TIME:
            out.append(("CRACK!", x, y - 60, 30 + 10 * self.power, (*GOLD, 1.0)))
        shown = max(NOTICE_TIME, len(self.notice) * 0.05)  # time to read a long one
        if self.notice and self.since_crack < shown:
            fade = min(1.0, (shown - self.since_crack) * 3)
            out.append((self.notice, x, y + 60, 18, (1.0, 1.0, 1.0, fade)))
        if self.banner and self.points and not self.dropped:
            x, y = self.points[0]
            out.append((self.banner, x, y - 24, 15, (*GOLD, 0.9)))
        return out


def smooth(points, steps=4):
    """Catmull-Rom curve through the points."""
    ends = [points[0], *points, points[-1]]
    out = []
    for p0, p1, p2, p3 in zip(ends, ends[1:], ends[2:], ends[3:]):
        for s in range(steps):
            t = s / steps
            out.append(tuple(
                0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                       + (3 * b - a - 3 * c + d) * t ** 3)
                for a, b, c, d in zip(p0, p1, p2, p3)))
    out.append(tuple(points[-1]))
    return out


def icon_lines(size):
    """Tray icon: a coiled whip, as lines() would return it."""
    k = size / 32
    grip = [(5, 28), (11, 20)]
    coil = [(18 + (10 - 0.27 * i) * math.cos(2.4 + i * 0.36),
             13 + (10 - 0.27 * i) * math.sin(2.4 + i * 0.36)) for i in range(30)]
    out = []
    for path, width, color in ((grip, 5.5, (0.45, 0.24, 0.1, 1.0)), (coil, 2.6, (0.85, 0.55, 0.27, 1.0))):
        for a, b in zip(path, path[1:]):
            out.append((a[0] * k, a[1] * k, b[0] * k, b[1] * k, width * k, color))
    return out
