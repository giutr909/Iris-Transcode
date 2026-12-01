"""Pixel-format helpers: map (colour model, chroma, bit depth, alpha) to FFmpeg names.

The preferred name is returned when the encoder supports it; otherwise the
closest pixel format among the ones the encoder reports is picked.
"""

from __future__ import annotations

Spec = tuple[str, str, int, bool]  # (model, chroma, depth, alpha)

_CHROMA_RANK = {"420": 0, "422": 1, "444": 2}
_DEPTH_ORDER = (8, 10, 12, 16, 32)


def _build_table() -> dict[Spec, list[str]]:
    t: dict[Spec, list[str]] = {}
    for chroma in ("420", "422", "444"):
        for depth, suf in ((8, ""), (10, "10le"), (12, "12le"), (16, "16le")):
            t[("yuv", chroma, depth, False)] = [f"yuv{chroma}p{suf}"]
            if not (chroma == "420" and depth == 12):  # yuva420p12le does not exist
                t[("yuv", chroma, depth, True)] = [f"yuva{chroma}p{suf}"]
    t[("yuv", "420", 8, False)] += ["yuvj420p"]
    t[("yuv", "422", 8, False)] += ["yuvj422p"]
    t[("yuv", "444", 8, False)] += ["yuvj444p"]
    t[("rgb", "444", 8, False)] = ["rgb24", "bgr24", "gbrp"]
    t[("rgb", "444", 8, True)] = ["rgba", "bgra", "argb", "abgr", "gbrap"]
    t[("rgb", "444", 10, False)] = ["gbrp10le"]
    t[("rgb", "444", 10, True)] = ["gbrap10le"]
    t[("rgb", "444", 12, False)] = ["gbrp12le"]
    t[("rgb", "444", 12, True)] = ["gbrap12le"]
    t[("rgb", "444", 16, False)] = ["rgb48le", "rgb48be", "gbrp16le"]
    t[("rgb", "444", 16, True)] = ["rgba64le", "rgba64be", "gbrap16le"]
    t[("rgb", "444", 32, False)] = ["gbrpf32le"]
    t[("rgb", "444", 32, True)] = ["gbrapf32le"]
    return t


TABLE = _build_table()
REVERSE: dict[str, tuple[Spec, int]] = {
    name: (spec, i) for spec, names in TABLE.items() for i, name in enumerate(names)
}


def _distance(want: Spec, got: Spec, alias_rank: int = 0) -> float:
    wm, wc, wd, wa = want
    gm, gc, gd, ga = got
    d = 0.0
    if wa and not ga:
        d += 1000
    elif ga and not wa:
        d += 5
    if wm != gm:
        d += 100
    diff = _CHROMA_RANK[gc] - _CHROMA_RANK[wc]
    d += 30 * -diff if diff < 0 else 10 * diff
    di = _DEPTH_ORDER.index(gd) - _DEPTH_ORDER.index(wd)
    d += 15 * -di if di < 0 else 5 * di
    return d + 0.1 * alias_rank


def resolve_pix_fmt(
    model: str, chroma: str, depth: int, alpha: bool, supported: set[str] | None = None
) -> str:
    """Best pixel format name for the wanted properties."""
    if model == "rgb":
        chroma = "444"
    elif depth == 32:
        depth = 16
    want: Spec = (model, chroma, depth, alpha)
    if supported is None:
        if want in TABLE:
            return TABLE[want][0]
        pool = [(spec, names[0], 0) for spec, names in TABLE.items()]
    else:
        pool = [(REVERSE[n][0], n, REVERSE[n][1]) for n in supported if n in REVERSE]
        if not pool:
            return TABLE.get(want, TABLE[("yuv", "420", 8, False)])[0]
        for _, name, rank in pool:
            if REVERSE[name][0] == want and rank == 0:
                return name
    best = min(pool, key=lambda p: (_distance(want, p[0], p[2]), p[1]))
    return best[1]


def describe(pix_fmt: str) -> Spec | None:
    """Human description of a pixel format (chroma, bit depth, alpha)."""
    hit = REVERSE.get(pix_fmt)
    return hit[0] if hit else None
