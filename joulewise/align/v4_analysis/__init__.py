"""ALIGN v4's registered A4 numerical core: the pinned five-term fitter and its sequence adapter.

Ported from ``engine-r23m`` (de4a54db9) as the minimal import closure of the A4 scorer:
``_frozen_residual`` (the 4d54cb47b fitter pinned by cda28a5ef, byte-identical) and ``residual``.
This initializer imports nothing. The engine's eager ``engine``/``io`` imports are not on this line.
"""
