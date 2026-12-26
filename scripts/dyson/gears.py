"""Gear outline and meshing phase (pure Python so CI can test interference)."""
import math

TAU = math.tau
# (position within one pitch, which radius): root, flank, tip, tip, flank
PROFILE = ((-0.50, "root"), (-0.29, "root"), (-0.13, "tip"), (0.13, "tip"), (0.29, "root"))


def outline(teeth, module):
    """[(angle, radius)] for one full turn; tooth 0 is centred on angle 0."""
    rp = teeth * module / 2
    radii = {"root": rp - 1.3 * module, "tip": rp + 0.88 * module}
    pitch = TAU / teeth
    return [(k * pitch + f * pitch, radii[r]) for k in range(teeth) for f, r in PROFILE]


def mesh_phase(beta, teeth_a, phase_a, teeth_b):
    """Start angle of gear B (in direction `beta` from gear A) so that its gaps
    receive A's teeth. With tooth coordinate u = frac((dir - phase) / pitch),
    meshing requires uA + uB = 0.5 on the line of centres."""
    pa, pb = TAU / teeth_a, TAU / teeth_b
    u_a = ((beta - phase_a) / pa) % 1.0
    return beta + math.pi - pb * ((0.5 - u_a) % 1.0)
