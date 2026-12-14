#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Turn one MIPI-packed RAW10 Bayer frame (V4L2 pgAA = SGRBG10P) into viewable PNGs.

Usage: raw10-to-png.py <frame.raw> <width> <height> <out-prefix>
         [--stride N] [--order GRBG|RGGB|BGGR|GBRG] [--black 64] [--rotate 90]

Writes <out-prefix>-rgb.png (half-resolution demosaic: one RGB pixel per 2x2 Bayer quad,
black level subtracted, grey-world white balance, gamma 2.2, optional rotation) and
<out-prefix>-gray.png (the raw mosaic as 8-bit grey, full size, no processing), and prints
statistics (min/max/mean per channel, share of clipped pixels) for checking the frame by file.
"""
import argparse
import sys

import numpy as np
from PIL import Image


def unpack_raw10(buf, width, height, stride):
    packed_w = width * 10 // 8
    need = stride * height
    if len(buf) < need:
        sys.exit(f"file has {len(buf)} bytes, need {need} (stride {stride} x height {height})")
    rows = np.frombuffer(buf[:need], dtype=np.uint8).reshape(height, stride)[:, :packed_w]
    groups = rows.reshape(height, width // 4, 5).astype(np.uint16)
    lsb = groups[:, :, 4]
    out = np.empty((height, width // 4, 4), dtype=np.uint16)
    for i in range(4):
        out[:, :, i] = (groups[:, :, i] << 2) | ((lsb >> (2 * i)) & 0x3)
    return out.reshape(height, width)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("width", type=int)
    ap.add_argument("height", type=int)
    ap.add_argument("out")
    ap.add_argument("--stride", type=int, default=0, help="bytes per line (default width*10/8)")
    ap.add_argument("--order", default="GRBG")
    ap.add_argument("--black", type=int, default=64)
    ap.add_argument("--rotate", type=int, default=0, help="degrees counter-clockwise")
    a = ap.parse_args()
    if a.width % 4:
        sys.exit("width must be a multiple of 4")
    stride = a.stride or a.width * 10 // 8
    with open(a.raw, "rb") as f:
        buf = f.read()
    px = unpack_raw10(buf, a.width, a.height, stride)

    Image.fromarray((px >> 2).astype(np.uint8), "L").save(a.out + "-gray.png")

    q = {
        a.order[0]: px[0::2, 0::2], a.order[1] + "1": px[0::2, 1::2],
        a.order[2] + "2": px[1::2, 0::2], a.order[3] + "3": px[1::2, 1::2],
    }
    chans = {}
    for k, v in q.items():
        chans.setdefault(k[0], []).append(v.astype(np.float32))
    r = chans["R"][0]
    b = chans["B"][0]
    g = (chans["G"][0] + chans["G"][1]) / 2
    for name, c in (("R", r), ("G", g), ("B", b)):
        print(f"{name}: min {c.min():.0f} max {c.max():.0f} mean {c.mean():.1f}")
    print(f"clipped (>=1020): {np.mean(px >= 1020) * 100:.2f} %  "
          f"at/below black ({a.black}): {np.mean(px <= a.black) * 100:.2f} %")

    rgb = np.stack([r, g, b], axis=-1) - a.black
    rgb = np.clip(rgb, 0, None)
    means = rgb.reshape(-1, 3).mean(axis=0)
    means[means == 0] = 1
    rgb *= means[1] / means  # grey world
    peak = np.percentile(rgb, 99.5) or 1
    rgb = np.clip(rgb / peak, 0, 1) ** (1 / 2.2)
    img = Image.fromarray((rgb * 255 + 0.5).astype(np.uint8), "RGB")
    if a.rotate:
        img = img.rotate(a.rotate, expand=True)
    img.save(a.out + "-rgb.png")
    print(f"wrote {a.out}-rgb.png {img.size[0]}x{img.size[1]} and {a.out}-gray.png {a.width}x{a.height}")


if __name__ == "__main__":
    main()
