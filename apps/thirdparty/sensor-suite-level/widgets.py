"""Cairo drawing widgets: spirit levels."""
import math

import gi

gi.require_version("Gtk", "4.0")
gi.require_foreign("cairo")     # stops here, not at the first drawing, if py3-cairo is missing

from gi.repository import Gtk

SMOOTH = 0.5        # part of the way to the newest reading, per tick
REDRAW = 0.1        # degrees; smaller changes are not drawn


def _bubble_color(tilt):
    if tilt < 1.0:  return 0.18, 0.78, 0.32
    if tilt < 3.0:  return 0.95, 0.72, 0.05
    return 0.88, 0.18, 0.12

def _draw_bubble(cr, bx, by, br, r, g, b):
    cr.arc(bx, by, br, 0, 2*math.pi)
    cr.set_source_rgba(r, g, b, 0.28); cr.fill()
    cr.arc(bx, by, br, 0, 2*math.pi)
    cr.set_source_rgba(r, g, b, 0.95); cr.set_line_width(2.5); cr.stroke()
    cr.arc(bx, by, br * 0.30, 0, 2*math.pi)
    cr.set_source_rgba(1, 1, 1, 0.25); cr.fill()

def _rounded_rect(cr, x, y, w, h, rad):
    cr.new_sub_path()
    cr.arc(x+w-rad, y+rad,   rad, -math.pi/2, 0)
    cr.arc(x+w-rad, y+h-rad, rad, 0, math.pi/2)
    cr.arc(x+rad,   y+h-rad, rad, math.pi/2, math.pi)
    cr.arc(x+rad,   y+rad,   rad, math.pi, 3*math.pi/2)
    cr.close_path()


class LevelWidget(Gtk.DrawingArea):
    MAX_ANGLE = 15.0

    def __init__(self):
        super().__init__()
        self._roll = self._pitch = 0.0
        self._cal_roll = self._cal_pitch = 0.0
        self._target_roll = self._target_pitch = 0.0
        self._drawn = (0.0, 0.0)
        self.set_draw_func(self._draw)
        self.set_hexpand(True); self.set_vexpand(True)

    def set_raw_tilt(self, roll, pitch):
        self._target_roll  = roll  - self._cal_roll
        self._target_pitch = pitch - self._cal_pitch

    def smooth_tick(self, share=SMOOTH):
        self._roll  += (self._target_roll  - self._roll)  * share
        self._pitch += (self._target_pitch - self._pitch) * share
        if max(abs(self._roll - self._drawn[0]), abs(self._pitch - self._drawn[1])) >= REDRAW:
            self.queue_draw()

    def get_cal(self):       return (self._cal_roll, self._cal_pitch)
    def set_cal(self, r, p): self._cal_roll = r; self._cal_pitch = p

    @property
    def total_tilt(self): return math.sqrt(self._roll**2 + self._pitch**2)

    def _draw(self, area, cr, w, h):
        self._drawn = (self._roll, self._pitch)
        cx, cy = w/2, h/2
        radius = min(w, h) / 2 * 0.85
        br     = radius * 0.14
        roll   = max(-self.MAX_ANGLE, min(self.MAX_ANGLE, self._roll))
        pitch  = max(-self.MAX_ANGLE, min(self.MAX_ANGLE, self._pitch))
        bx     = cx + (roll  / self.MAX_ANGLE) * (radius - br)
        by     = cy - (pitch / self.MAX_ANGLE) * (radius - br)
        r, g, b = _bubble_color(self.total_tilt)

        cr.arc(cx, cy, radius, 0, 2*math.pi)
        cr.set_source_rgba(0.1, 0.1, 0.12, 0.96); cr.fill_preserve()
        cr.set_source_rgba(r, g, b, 0.35); cr.set_line_width(2.5); cr.stroke()

        cr.arc(cx, cy, radius * 0.13, 0, 2*math.pi)
        cr.set_source_rgba(r, g, b, 0.18); cr.fill_preserve()
        cr.set_source_rgba(r, g, b, 0.55); cr.set_line_width(1.5); cr.stroke()

        for dx, dy in [(-1,0),(1,0),(0,-1),(0,1)]:
            s, e = radius * 0.17, radius * 0.92
            cr.move_to(cx+dx*s, cy+dy*s); cr.line_to(cx+dx*e, cy+dy*e)
        cr.set_source_rgba(0.45, 0.45, 0.45, 0.4); cr.set_line_width(1.0); cr.stroke()
        _draw_bubble(cr, bx, by, br, r, g, b)


class LinearLevelWidget(Gtk.DrawingArea):
    MAX_ANGLE = 10.0

    def __init__(self):
        super().__init__()
        self._angle = self._target = self._cal_offset = self._drawn = 0.0
        self.set_draw_func(self._draw)
        self.set_hexpand(True); self.set_vexpand(False)
        self.set_size_request(-1, 116)

    def set_raw_angle(self, a): self._target = a - self._cal_offset

    def smooth_tick(self, share=SMOOTH):
        self._angle += (self._target - self._angle) * share
        if abs(self._angle - self._drawn) >= REDRAW: self.queue_draw()

    def get_cal(self):    return self._cal_offset
    def set_cal(self, v): self._cal_offset = v

    @property
    def tilt(self): return abs(self._angle)

    def _draw(self, area, cr, w, h):
        self._drawn = self._angle
        cx, cy = w/2, h/2
        tw     = w * 0.86
        th     = min(h * 0.54, 68.0)
        br     = th * 0.42
        tx, ty = cx - tw/2, cy - th/2
        max_tr = tw/2 - br
        r, g, b = _bubble_color(self.tilt)

        _rounded_rect(cr, tx, ty, tw, th, th/2)
        cr.set_source_rgba(0.1, 0.1, 0.12, 0.96); cr.fill_preserve()
        cr.set_source_rgba(r, g, b, 0.35); cr.set_line_width(2.0); cr.stroke()

        cr.move_to(cx, ty+th*0.10); cr.line_to(cx, ty+th*0.90)
        cr.set_source_rgba(r, g, b, 0.70); cr.set_line_width(2.0); cr.stroke()

        for deg in (1.0, 2.0, 3.0):
            off = (deg / self.MAX_ANGLE) * max_tr
            f   = 0.22 if deg != 2.0 else 0.16
            for sign in (-1, 1):
                x = cx + sign * off
                cr.move_to(x, ty+th*f); cr.line_to(x, ty+th*(1-f))
            cr.set_source_rgba(0.45, 0.45, 0.45, 0.35); cr.set_line_width(1.0); cr.stroke()

        a  = max(-self.MAX_ANGLE, min(self.MAX_ANGLE, self._angle))
        bx = cx + (a / self.MAX_ANGLE) * max_tr
        _draw_bubble(cr, bx, cy, br, r, g, b)


class VerticalLevelWidget(Gtk.DrawingArea):
    MAX_ANGLE = 10.0

    def __init__(self):
        super().__init__()
        self._angle = self._target = self._cal_offset = self._drawn = 0.0
        self.set_draw_func(self._draw)
        self.set_hexpand(False); self.set_vexpand(True)
        self.set_size_request(68, -1)

    def set_raw_angle(self, a): self._target = a - self._cal_offset

    def smooth_tick(self, share=SMOOTH):
        self._angle += (self._target - self._angle) * share
        if abs(self._angle - self._drawn) >= REDRAW: self.queue_draw()

    def get_cal(self):    return self._cal_offset
    def set_cal(self, v): self._cal_offset = v

    @property
    def tilt(self): return abs(self._angle)

    def _draw(self, area, cr, w, h):
        self._drawn = self._angle
        cx, cy = w/2, h/2
        th     = h * 0.82
        tw     = min(w * 0.68, 48.0)
        br     = tw * 0.42
        tx, ty = cx - tw/2, cy - th/2
        max_tr = th/2 - br
        r, g, b = _bubble_color(self.tilt)

        _rounded_rect(cr, tx, ty, tw, th, tw/2)
        cr.set_source_rgba(0.1, 0.1, 0.12, 0.96); cr.fill_preserve()
        cr.set_source_rgba(r, g, b, 0.35); cr.set_line_width(2.0); cr.stroke()

        cr.move_to(tx+tw*0.10, cy); cr.line_to(tx+tw*0.90, cy)
        cr.set_source_rgba(r, g, b, 0.70); cr.set_line_width(2.0); cr.stroke()

        for deg in (1.0, 2.0, 3.0):
            off = (deg / self.MAX_ANGLE) * max_tr
            f   = 0.22 if deg != 2.0 else 0.16
            for sign in (-1, 1):
                y = cy + sign * off
                cr.move_to(tx+tw*f, y); cr.line_to(tx+tw*(1-f), y)
            cr.set_source_rgba(0.45, 0.45, 0.45, 0.35); cr.set_line_width(1.0); cr.stroke()

        a  = max(-self.MAX_ANGLE, min(self.MAX_ANGLE, self._angle))
        by = cy - (a / self.MAX_ANGLE) * max_tr
        _draw_bubble(cr, cx, by, br, r, g, b)
