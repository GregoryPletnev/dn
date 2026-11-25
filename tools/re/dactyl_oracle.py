#!/usr/bin/env python3
"""Reference model of DACTYL.SS (RIT ssavers.zip), for src/dndactylsav.pas.

Addresses are ORG 100h (file offset + 0x100).

Step handler 0x1AD (called once per BIOS tick by the entry loop at 0x16CA):
  every DURATION ticks (word 0x12F, default 3) it blits frame [0x184] at
  (x [0x180], y [0x182] = 80), then frame = (frame + 1) mod 12 and
  x = (x + 16) mod 640.
Video: mode 12h (640x480, planar). The init at 0x22C enables set/reset on
  planes 0..2 (value 0), so only plane 3 takes the CPU bytes: a set bit is
  color 8, and 0x250 loads DAC 1..15 with the RED/GREEN/BLUE sliders
  (0x11D/0x123/0x129). The bird is one flat color on black.
Blitter 0x290, register for register:
  di = (y + 319) * 80 + x / 8; bx = 32; dx = 320; bp = 0x52 + bx
  0x2BC: stosw ax          (the 16 pixels left of the sprite: the trail)
         cx = bx
  0x2BF: al = lodsb
         $00 n / $FF n: a run of n bytes; a run that reaches the row end
           fills the row, di -= bp, stosw ax (0 or $FFFF), next row,
           and continues; a shorter one fills and leaves ax = n
         literal: stosb; at the row end di -= bp and back to 0x2BC with
           the current ax (so the trail word may carry a literal)
  The rows go bottom-up (net -80 per row); di is 16-bit in segment A000.

The checksum is h = (h*31 + byte) mod 2^32 over the 38400 bytes of the
visible plane-3 memory (80 bytes x 480 rows).

Usage: python3 tools/re/dactyl_oracle.py [steps ...]
"""
import struct
import sys

PATH = 'ssavers_raw/DACTYL.SS'
ORG = 0x100
data = open(PATH, 'rb').read()
word = lambda a: struct.unpack_from('<H', data, a - ORG)[0]
FRAMES = [word(0x192 + 2 * k) - ORG for k in range(12)]


class Dactyl:
    def __init__(self):
        self.vram = bytearray(0x10000)
        self.x, self.y, self.frame = word(0x180), word(0x182), word(0x184)
        self.duration = word(0x12F)
        self.tick = 0
        self.ax = 0

    def blit(self):
        m = self.vram
        si = FRAMES[self.frame]
        di = ((self.y + 0x13F) * 0x50 + (self.x >> 3)) & 0xFFFF
        bx, dx, bp = 0x20, 0x140, 0x52 + 0x20
        ax = 0

        def stosb(v):
            nonlocal di
            m[di] = v & 0xFF
            di = (di + 1) & 0xFFFF

        def stosw(v):
            stosb(v)
            stosb(v >> 8)

        stosw(ax)                                   # 0x2BC
        cx = bx
        while True:
            al = data[si]; si += 1                  # 0x2BF
            ax = (ax & 0xFF00) | al
            if al in (0x00, 0xFF):
                n = data[si]; si += 1
                ax = n                              # xor ah,ah / mov [run],ax
                run = n
                fill = 0 if al == 0 else 0xFF
                while True:
                    run -= cx                       # sub [run],cx
                    if run < 0:                     # jb: shorter than the row
                        cnt = cx + run              # 0x306: add cx,[run]
                        for _ in range(cnt):
                            stosb(fill)
                        ax = cnt                    # pop ax
                        cx -= cnt
                        break
                    ax = 0 if fill == 0 else 0xFFFF
                    for _ in range(cx):
                        stosb(fill)
                    di = (di - bp) & 0xFFFF
                    stosw(ax)
                    cx = bx
                    dx -= 1
                    if dx == 0:
                        return
                continue
            stosb(al)                               # 0x2FC
            cx -= 1
            if cx:
                continue
            di = (di - bp) & 0xFFFF
            dx -= 1
            if dx == 0:
                return
            stosw(ax)                               # back to 0x2BC
            cx = bx

    def step(self):
        """one BIOS tick of the entry loop"""
        self.tick += 1
        if self.tick < self.duration:
            return
        self.tick = 0
        self.blit()
        self.frame = (self.frame + 1) % 12
        self.x = (self.x + 0x10) % 0x280

    def checksum(self):
        h = 0
        for b in self.vram[:80 * 480]:
            h = (h * 31 + b) & 0xFFFFFFFF
        return h


def main():
    steps = sorted(int(a) for a in sys.argv[1:]) or [3, 6, 36, 117, 120, 123, 360]
    d = Dactyl()
    done = 0
    for target in steps:
        while done < target:
            d.step()
            done += 1
        print('steps=%d x=%d frame=%d checksum=%d' % (done, d.x, d.frame, d.checksum()))


if __name__ == '__main__':
    main()
