"""Removable spring for the paper motion test. All dimensions in mm."""

from math import log, pi

import numpy as np
import v2_architecture as v
from manifold3d import CrossSection as C

PITCH_RADIUS, TURNS, AMPLITUDE = 0.65, 12, 5.10
WIDTH, HEIGHT = 0.50, 0.96  # one Arachne wall, five layers
CENTRES, EYE = 19.80, 0.82  # unloaded eye spacing and inside radius


def centreline():
    """Half legs and quarter turns join the meander to the eyes on the load line."""

    def bend(x, y, start, stop):
        t = np.radians(np.linspace(start, stop, abs(stop - start) // 10 + 1))
        return np.column_stack((x + r * np.cos(t), y + r * np.sin(t)))

    r = PITCH_RADIUS
    x = CENTRES / 2 - TURNS * r
    lead = EYE + 0.10
    points = [[(lead, 0)], bend(x - r, r, -90, 0)]
    for i in range(TURNS):
        sign = (-1) ** i
        points.append(
            bend(x + (2 * i + 1) * r, sign * (AMPLITUDE - r), 180, 180 - sign * 180)
        )
    points.extend([bend(CENTRES - x + r, -r, 180, 90), [(CENTRES - lead, 0)]])
    return np.vstack(points)


def spring():
    eye = C.circle(EYE + WIDTH, 48) - C.circle(EYE, 48)
    return (v.ribbon(centreline(), WIDTH) + eye + eye.translate((CENTRES, 0))).extrude(
        HEIGHT
    )


def extension(flex):
    # Centred eyes neglect play on both posts, overestimating the stretch.
    return v.POST_X - (flex.stem_end - 0.4) - CENTRES


def bending_strain(delta, width=WIDTH):
    """Linear elastic screening calculation, not a fatigue or creep rating.

    M = F*y. By Castigliano, delta = F*integral(y² ds)/(EI). Each U has
    two straight half legs and a semicircle. Omit the compliant end leads.
    Apply the rectangular curved-beam inner-fibre factor at the U apex.
    """
    r = PITCH_RADIUS
    b = AMPLITUDE - r
    integral = TURNS * (2 * b**3 / 3 + r * (pi * b**2 + 4 * b * r + pi * r**2 / 2))
    inner = r - width / 2
    neutral = width / log((r + width / 2) / inner)
    factor = (neutral / inner - 1) * width / (6 * (r - neutral))
    return factor * delta * width * AMPLITUDE / (2 * integral)
