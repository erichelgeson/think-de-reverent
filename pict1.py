#!/usr/bin/env python3
"""
PICT v1 Renderer - Renders classic Macintosh PICT version 1 files to PNG.

This is a simple renderer that handles common QuickDraw opcodes found in
PICT v1 files, particularly those used in documentation diagrams.

Based on Apple Technical Note QD14 and Inside Macintosh: Imaging with QuickDraw.

Usage:
    python pict1.py input.pict output.png
    python pict1.py --debug input.pict output.png
    cat input.pict | python pict1.py - output.png
"""

import argparse
import struct
import sys
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont


class PICTv1Renderer:
    """Renders PICT v1 files using PIL/Pillow."""

    # PICT v1 opcodes
    OPCODES = {
        0x00: 'NOP',
        0x01: 'ClipRgn',
        0x02: 'BkPat',
        0x03: 'TxFont',
        0x04: 'TxFace',
        0x05: 'TxMode',
        0x06: 'SpExtra',
        0x07: 'PnSize',
        0x08: 'PnMode',
        0x09: 'PnPat',
        0x0A: 'FillPat',
        0x0B: 'OvSize',
        0x0C: 'Origin',
        0x0D: 'TxSize',
        0x0E: 'FgColor',
        0x0F: 'BkColor',
        0x10: 'TxRatio',
        0x11: 'picVersion',
        0x20: 'Line',
        0x21: 'LineFrom',
        0x22: 'ShortLine',
        0x23: 'ShortLineFrom',
        0x28: 'LongText',
        0x29: 'DHText',
        0x2A: 'DVText',
        0x2B: 'DHDVText',
        0x30: 'frameRect',
        0x31: 'paintRect',
        0x32: 'eraseRect',
        0x33: 'invertRect',
        0x34: 'fillRect',
        0x38: 'frameSameRect',
        0x39: 'paintSameRect',
        0x3A: 'eraseSameRect',
        0x3B: 'invertSameRect',
        0x3C: 'fillSameRect',
        0x40: 'frameRRect',
        0x41: 'paintRRect',
        0x42: 'eraseRRect',
        0x43: 'invertRRect',
        0x44: 'fillRRect',
        0x48: 'frameSameRRect',
        0x50: 'frameOval',
        0x51: 'paintOval',
        0x52: 'eraseOval',
        0x53: 'invertOval',
        0x54: 'fillOval',
        0x58: 'frameSameOval',
        0x60: 'frameArc',
        0x61: 'paintArc',
        0x62: 'eraseArc',
        0x63: 'invertArc',
        0x64: 'fillArc',
        0x68: 'frameSameArc',
        0x69: 'paintSameArc',
        0x70: 'framePoly',
        0x71: 'paintPoly',
        0x72: 'erasePoly',
        0x73: 'invertPoly',
        0x74: 'fillPoly',
        0x80: 'frameRgn',
        0x81: 'paintRgn',
        0x82: 'eraseRgn',
        0x83: 'invertRgn',
        0x84: 'fillRgn',
        0x90: 'BitsRect',
        0x91: 'BitsRgn',
        0x98: 'PackBitsRect',
        0x99: 'PackBitsRgn',
        0xA0: 'ShortComment',
        0xA1: 'LongComment',
        0xFF: 'EndOfPicture',
    }

    def __init__(self, debug=False):
        self.debug = debug
        self.reset_state()

    def reset_state(self):
        """Reset drawing state."""
        self.pen_loc = (0, 0)
        self.pen_size = (1, 1)
        self.pen_mode = 0
        self.text_font = 0
        self.text_size = 12
        self.text_face = 0
        self.text_loc = (0, 0)
        self.ov_size = (0, 0)  # For rounded rectangles
        self.last_rect = (0, 0, 0, 0)
        self.last_arc = (0, 0)  # start_angle, arc_angle
        self.fg_color = 'black'
        self.bg_color = 'white'
        self.origin = (0, 0)

    def log(self, msg):
        """Print debug message if debug mode is enabled."""
        if self.debug:
            print(msg, file=sys.stderr)

    def read_word(self, f):
        """Read a 2-byte big-endian signed integer."""
        data = f.read(2)
        if len(data) < 2:
            return None
        return struct.unpack('>h', data)[0]

    def read_uword(self, f):
        """Read a 2-byte big-endian unsigned integer."""
        data = f.read(2)
        if len(data) < 2:
            return None
        return struct.unpack('>H', data)[0]

    def read_byte(self, f):
        """Read a single byte."""
        data = f.read(1)
        if len(data) < 1:
            return None
        return data[0]

    def read_sbyte(self, f):
        """Read a signed byte."""
        data = f.read(1)
        if len(data) < 1:
            return None
        return struct.unpack('b', data)[0]

    def read_point(self, f):
        """Read a Point (v, h) - note: vertical first!"""
        v = self.read_word(f)
        h = self.read_word(f)
        return (h, v)  # Return as (x, y)

    def read_rect(self, f):
        """Read a Rect (top, left, bottom, right)."""
        top = self.read_word(f)
        left = self.read_word(f)
        bottom = self.read_word(f)
        right = self.read_word(f)
        return (left, top, right, bottom)  # Return as (x1, y1, x2, y2)

    def read_region(self, f):
        """Read a Region (size, bounding rect, optional data)."""
        size = self.read_uword(f)
        rect = self.read_rect(f)
        # Read remaining region data (size includes the size word)
        remaining = size - 10
        if remaining > 0:
            f.read(remaining)
        return rect

    def read_pattern(self, f):
        """Read an 8-byte pattern."""
        return f.read(8)

    def read_string(self, f):
        """Read a Pascal-style string (length byte + characters)."""
        length = self.read_byte(f)
        if length is None or length == 0:
            return ""
        text = f.read(length)
        # Decode as Mac Roman, replacing carriage returns with newlines
        try:
            return text.decode('mac_roman').replace('\r', '\n')
        except:
            return text.decode('latin-1', errors='replace').replace('\r', '\n')

    def detect_header(self, data):
        """Detect if the PICT has a 512-byte header and find the start offset."""
        # Check for version byte at offset 10 (no header) or 522 (with header)
        if len(data) > 12 and data[10] == 0x11 and data[11] == 0x01:
            return 0  # No header
        if len(data) > 524 and data[522] == 0x11 and data[523] == 0x01:
            return 512  # Has 512-byte header
        # Try to find version marker
        for offset in [0, 512]:
            if len(data) > offset + 12:
                if data[offset + 10] == 0x11 and data[offset + 11] == 0x01:
                    return offset
        return 0  # Default to no header

    def render(self, data):
        """Render PICT data to a PIL Image."""
        self.reset_state()

        # Detect and skip header
        header_offset = self.detect_header(data)
        self.log(f"Header offset: {header_offset}")

        f = BytesIO(data[header_offset:])

        # Read picture size (can be inaccurate, so we ignore it)
        pic_size = self.read_uword(f)
        self.log(f"Picture size: {pic_size}")

        # Read picture frame (bounding rectangle)
        pic_frame = self.read_rect(f)
        self.log(f"Picture frame: {pic_frame}")

        # Calculate image dimensions
        x1, y1, x2, y2 = pic_frame
        width = x2 - x1
        height = y2 - y1

        # Handle negative coordinates by offsetting
        self.origin = (-x1, -y1)

        # Ensure minimum size
        width = max(width, 1)
        height = max(height, 1)

        self.log(f"Image size: {width}x{height}, origin offset: {self.origin}")

        # Create image with white background
        self.image = Image.new('RGB', (width, height), 'white')
        self.draw = ImageDraw.Draw(self.image)

        # Try to load a basic font
        try:
            # Try to load a monospace font
            self.font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 12)
        except:
            try:
                self.font = ImageFont.truetype("/usr/share/fonts/TTF/DejaVuSansMono.ttf", 12)
            except:
                self.font = ImageFont.load_default()

        # Process opcodes
        while True:
            opcode = self.read_byte(f)
            if opcode is None:
                break

            op_name = self.OPCODES.get(opcode, f'Unknown_{opcode:02X}')

            if opcode == 0xFF:  # EndOfPicture
                self.log(f"Opcode {opcode:02X} ({op_name}): End of picture")
                break

            self.process_opcode(f, opcode, op_name)

        return self.image

    def offset_point(self, x, y):
        """Apply origin offset to a point."""
        return (x + self.origin[0], y + self.origin[1])

    def offset_rect(self, rect):
        """Apply origin offset to a rectangle."""
        x1, y1, x2, y2 = rect
        ox, oy = self.origin
        return (x1 + ox, y1 + oy, x2 + ox, y2 + oy)

    def process_opcode(self, f, opcode, op_name):
        """Process a single opcode."""

        if opcode == 0x00:  # NOP
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x01:  # ClipRgn
            rect = self.read_region(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0x02:  # BkPat
            pattern = self.read_pattern(f)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x03:  # TxFont
            self.text_font = self.read_word(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): font={self.text_font}")

        elif opcode == 0x04:  # TxFace
            self.text_face = self.read_byte(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): face={self.text_face}")

        elif opcode == 0x05:  # TxMode
            mode = self.read_word(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): mode={mode}")

        elif opcode == 0x06:  # SpExtra
            extra = f.read(4)  # Fixed point
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x07:  # PnSize
            self.pen_size = self.read_point(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): size={self.pen_size}")

        elif opcode == 0x08:  # PnMode
            self.pen_mode = self.read_word(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): mode={self.pen_mode}")

        elif opcode == 0x09:  # PnPat
            pattern = self.read_pattern(f)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x0A:  # FillPat
            pattern = self.read_pattern(f)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x0B:  # OvSize
            self.ov_size = self.read_point(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): size={self.ov_size}")

        elif opcode == 0x0C:  # Origin
            dh = self.read_word(f)
            dv = self.read_word(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): dh={dh}, dv={dv}")

        elif opcode == 0x0D:  # TxSize
            self.text_size = self.read_word(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): size={self.text_size}")
            self.update_font()

        elif opcode == 0x0E:  # FgColor
            color = f.read(4)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x0F:  # BkColor
            color = f.read(4)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x10:  # TxRatio
            numer = self.read_point(f)
            denom = self.read_point(f)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x11:  # picVersion
            version = self.read_byte(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): version={version}")

        elif opcode == 0x20:  # Line
            self.pen_loc = self.read_point(f)
            new_pt = self.read_point(f)
            self.draw_line(self.pen_loc, new_pt)
            self.pen_loc = new_pt
            self.log(f"Opcode {opcode:02X} ({op_name}): to {new_pt}")

        elif opcode == 0x21:  # LineFrom
            new_pt = self.read_point(f)
            self.draw_line(self.pen_loc, new_pt)
            self.pen_loc = new_pt
            self.log(f"Opcode {opcode:02X} ({op_name}): to {new_pt}")

        elif opcode == 0x22:  # ShortLine
            self.pen_loc = self.read_point(f)
            dh = self.read_sbyte(f)
            dv = self.read_sbyte(f)
            new_pt = (self.pen_loc[0] + dh, self.pen_loc[1] + dv)
            self.draw_line(self.pen_loc, new_pt)
            self.pen_loc = new_pt
            self.log(f"Opcode {opcode:02X} ({op_name}): from {self.pen_loc} delta ({dh},{dv})")

        elif opcode == 0x23:  # ShortLineFrom
            dh = self.read_sbyte(f)
            dv = self.read_sbyte(f)
            new_pt = (self.pen_loc[0] + dh, self.pen_loc[1] + dv)
            self.draw_line(self.pen_loc, new_pt)
            self.pen_loc = new_pt
            self.log(f"Opcode {opcode:02X} ({op_name}): delta ({dh},{dv})")

        elif opcode == 0x28:  # LongText
            self.text_loc = self.read_point(f)
            text = self.read_string(f)
            self.draw_text(self.text_loc, text)
            self.log(f"Opcode {opcode:02X} ({op_name}): at {self.text_loc} '{text}'")

        elif opcode == 0x29:  # DHText
            dh = self.read_byte(f)
            text = self.read_string(f)
            self.text_loc = (self.text_loc[0] + dh, self.text_loc[1])
            self.draw_text(self.text_loc, text)
            self.log(f"Opcode {opcode:02X} ({op_name}): dh={dh} '{text}'")

        elif opcode == 0x2A:  # DVText
            dv = self.read_byte(f)
            text = self.read_string(f)
            self.text_loc = (self.text_loc[0], self.text_loc[1] + dv)
            self.draw_text(self.text_loc, text)
            self.log(f"Opcode {opcode:02X} ({op_name}): dv={dv} '{text}'")

        elif opcode == 0x2B:  # DHDVText
            dh = self.read_byte(f)
            dv = self.read_byte(f)
            text = self.read_string(f)
            self.text_loc = (self.text_loc[0] + dh, self.text_loc[1] + dv)
            self.draw_text(self.text_loc, text)
            self.log(f"Opcode {opcode:02X} ({op_name}): dh={dh} dv={dv} '{text}'")

        elif opcode == 0x30:  # frameRect
            rect = self.read_rect(f)
            self.last_rect = rect
            self.draw_rect_frame(rect)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0x31:  # paintRect
            rect = self.read_rect(f)
            self.last_rect = rect
            self.draw_rect_fill(rect)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0x32:  # eraseRect
            rect = self.read_rect(f)
            self.last_rect = rect
            self.draw_rect_erase(rect)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode in (0x38, 0x39, 0x3A, 0x3B, 0x3C):  # SameRect variants
            if opcode == 0x38:
                self.draw_rect_frame(self.last_rect)
            elif opcode == 0x39:
                self.draw_rect_fill(self.last_rect)
            elif opcode == 0x3A:
                self.draw_rect_erase(self.last_rect)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x40:  # frameRRect
            rect = self.read_rect(f)
            self.last_rect = rect
            self.draw_rrect_frame(rect)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0x41:  # paintRRect
            rect = self.read_rect(f)
            self.last_rect = rect
            self.draw_rrect_fill(rect)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0x50:  # frameOval
            rect = self.read_rect(f)
            self.last_rect = rect
            self.draw_oval_frame(rect)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0x51:  # paintOval
            rect = self.read_rect(f)
            self.last_rect = rect
            self.draw_oval_fill(rect)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0x60:  # frameArc
            rect = self.read_rect(f)
            start_angle = self.read_word(f)
            arc_angle = self.read_word(f)
            self.last_rect = rect
            self.last_arc = (start_angle, arc_angle)
            self.draw_arc_frame(rect, start_angle, arc_angle)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect} start={start_angle} arc={arc_angle}")

        elif opcode == 0x61:  # paintArc
            rect = self.read_rect(f)
            start_angle = self.read_word(f)
            arc_angle = self.read_word(f)
            self.last_rect = rect
            self.last_arc = (start_angle, arc_angle)
            self.draw_arc_fill(rect, start_angle, arc_angle)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect} start={start_angle} arc={arc_angle}")

        elif opcode in (0x68, 0x69):  # frameSameArc, paintSameArc
            start_angle = self.read_word(f)
            arc_angle = self.read_word(f)
            self.last_arc = (start_angle, arc_angle)
            if opcode == 0x68:
                self.draw_arc_frame(self.last_rect, start_angle, arc_angle)
            else:
                self.draw_arc_fill(self.last_rect, start_angle, arc_angle)
            self.log(f"Opcode {opcode:02X} ({op_name}): start={start_angle} arc={arc_angle}")

        elif opcode == 0x70:  # framePoly
            poly = self.read_polygon(f)
            self.draw_polygon_frame(poly)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x71:  # paintPoly
            poly = self.read_polygon(f)
            self.draw_polygon_fill(poly)
            self.log(f"Opcode {opcode:02X} ({op_name})")

        elif opcode == 0x80:  # frameRgn
            rect = self.read_region(f)
            self.draw_rect_frame(rect)  # Simplified: just frame the bounding rect
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0x81:  # paintRgn
            rect = self.read_region(f)
            self.draw_rect_fill(rect)
            self.log(f"Opcode {opcode:02X} ({op_name}): {rect}")

        elif opcode == 0xA0:  # ShortComment
            kind = self.read_word(f)
            self.log(f"Opcode {opcode:02X} ({op_name}): kind={kind}")

        elif opcode == 0xA1:  # LongComment
            kind = self.read_word(f)
            size = self.read_word(f)
            data = f.read(size)
            self.log(f"Opcode {opcode:02X} ({op_name}): kind={kind} size={size}")

        else:
            self.log(f"Opcode {opcode:02X} ({op_name}): UNHANDLED")

    def update_font(self):
        """Update the font based on current text size."""
        try:
            self.font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", self.text_size)
        except:
            try:
                self.font = ImageFont.truetype("/usr/share/fonts/TTF/DejaVuSansMono.ttf", self.text_size)
            except:
                pass  # Keep default font

    def read_polygon(self, f):
        """Read a polygon structure."""
        size = self.read_uword(f)
        rect = self.read_rect(f)  # Bounding rect
        # Read points (size - 10 bytes remaining, 4 bytes per point)
        num_points = (size - 10) // 4
        points = []
        for _ in range(num_points):
            pt = self.read_point(f)
            points.append(pt)
        return points

    def draw_line(self, p1, p2):
        """Draw a line from p1 to p2."""
        p1 = self.offset_point(*p1)
        p2 = self.offset_point(*p2)
        width = max(self.pen_size[0], 1)
        self.draw.line([p1, p2], fill=self.fg_color, width=width)

    def draw_text(self, loc, text):
        """Draw text at the given location."""
        x, y = self.offset_point(*loc)
        # Adjust y position (QuickDraw text position is baseline)
        y -= self.text_size
        self.draw.text((x, y), text, fill=self.fg_color, font=self.font)

    def draw_rect_frame(self, rect):
        """Draw a rectangle outline."""
        rect = self.offset_rect(rect)
        self.draw.rectangle(rect, outline=self.fg_color, width=max(self.pen_size[0], 1))

    def draw_rect_fill(self, rect):
        """Draw a filled rectangle."""
        rect = self.offset_rect(rect)
        self.draw.rectangle(rect, fill=self.fg_color)

    def draw_rect_erase(self, rect):
        """Erase a rectangle (fill with background)."""
        rect = self.offset_rect(rect)
        self.draw.rectangle(rect, fill=self.bg_color)

    def draw_rrect_frame(self, rect):
        """Draw a rounded rectangle outline."""
        rect = self.offset_rect(rect)
        radius = min(self.ov_size[0] // 2, self.ov_size[1] // 2, 10)
        self.draw.rounded_rectangle(rect, radius=radius, outline=self.fg_color, width=max(self.pen_size[0], 1))

    def draw_rrect_fill(self, rect):
        """Draw a filled rounded rectangle."""
        rect = self.offset_rect(rect)
        radius = min(self.ov_size[0] // 2, self.ov_size[1] // 2, 10)
        self.draw.rounded_rectangle(rect, radius=radius, fill=self.fg_color)

    def draw_oval_frame(self, rect):
        """Draw an oval outline."""
        rect = self.offset_rect(rect)
        self.draw.ellipse(rect, outline=self.fg_color, width=max(self.pen_size[0], 1))

    def draw_oval_fill(self, rect):
        """Draw a filled oval."""
        rect = self.offset_rect(rect)
        self.draw.ellipse(rect, fill=self.fg_color)

    def _draw_arc_manual(self, rect, start_angle, arc_angle, fill=None, width=1):
        """Draw an arc manually, matching QuickDraw rendering.

        For arcs in the left half of the ellipse (start angles 180-360),
        we apply a horizontal flip to correct the orientation.
        """
        import math
        x1, y1, x2, y2 = rect
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        rx, ry = (x2 - x1) / 2, (y2 - y1) / 2

        if rx == 0 or ry == 0:
            return

        # Determine flip type based on arc position
        # Arc3-type (start~180): needs 45° diagonal flip
        # Arc4-type (start~270): needs horizontal flip
        mid_angle = (start_angle + arc_angle / 2) % 360
        flip_45 = 135 < mid_angle < 270       # Arc3: mid=225
        flip_horiz = 270 <= mid_angle <= 315  # Arc4: mid=315

        # Generate arc points
        steps = max(20, abs(arc_angle) // 3)  # More steps for larger arcs
        points = []
        for i in range(steps + 1):
            # QuickDraw angle (0=top, clockwise)
            qd_angle = start_angle + arc_angle * i / steps
            # Convert to math angle (0=right, counter-clockwise)
            math_angle = math.radians(90 - qd_angle)

            px = cx + rx * math.cos(math_angle)
            py = cy - ry * math.sin(math_angle)  # Subtract because y increases downward

            # Apply appropriate flip
            if flip_45:
                dx, dy = px - cx, py - cy
                px = cx - dy
                py = cy - dx
            elif flip_horiz:
                # 90° clockwise rotation for Arc4
                dx, dy = px - cx, py - cy
                px = cx + dy
                py = cy - dx

            points.append((px, py))

        # Draw as connected line segments
        if fill is None:
            fill = self.fg_color
        for i in range(len(points) - 1):
            self.draw.line([points[i], points[i+1]], fill=fill, width=width)

    def draw_arc_frame(self, rect, start_angle, arc_angle):
        """Draw an arc outline."""
        rect = self.offset_rect(rect)
        self._draw_arc_manual(rect, start_angle, arc_angle,
                              fill=self.fg_color, width=max(self.pen_size[0], 1))

    def draw_arc_fill(self, rect, start_angle, arc_angle):
        """Draw a filled arc (pie slice)."""
        rect = self.offset_rect(rect)
        import math
        x1, y1, x2, y2 = rect
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        rx, ry = (x2 - x1) / 2, (y2 - y1) / 2

        if rx == 0 or ry == 0:
            return

        # Determine flip type (same logic as _draw_arc_manual)
        mid_angle = (start_angle + arc_angle / 2) % 360
        flip_45 = 135 < mid_angle < 270
        flip_horiz = 270 <= mid_angle <= 315

        steps = max(20, abs(arc_angle) // 3)
        points = [(cx, cy)]  # Start at center for pie slice
        for i in range(steps + 1):
            qd_angle = start_angle + arc_angle * i / steps
            math_angle = math.radians(90 - qd_angle)
            px = cx + rx * math.cos(math_angle)
            py = cy - ry * math.sin(math_angle)
            if flip_45:
                dx, dy = px - cx, py - cy
                px = cx - dy
                py = cy - dx
            elif flip_horiz:
                # 90° clockwise rotation for Arc4
                dx, dy = px - cx, py - cy
                px = cx + dy
                py = cy - dx
            points.append((px, py))
        points.append((cx, cy))  # Back to center

        self.draw.polygon(points, fill=self.fg_color)

    def draw_polygon_frame(self, points):
        """Draw a polygon outline."""
        if len(points) < 2:
            return
        points = [self.offset_point(*p) for p in points]
        self.draw.polygon(points, outline=self.fg_color)

    def draw_polygon_fill(self, points):
        """Draw a filled polygon."""
        if len(points) < 2:
            return
        points = [self.offset_point(*p) for p in points]
        self.draw.polygon(points, fill=self.fg_color)


def render_pict(data, debug=False):
    """Render PICT data to a PIL Image."""
    renderer = PICTv1Renderer(debug=debug)
    return renderer.render(data)


def main():
    parser = argparse.ArgumentParser(
        description='Render PICT v1 files to PNG',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
    python pict1.py input.pict output.png
    python pict1.py --debug input.pict output.png
    cat input.pict | python pict1.py - output.png
'''
    )
    parser.add_argument('input', help='Input PICT file (use - for stdin)')
    parser.add_argument('output', help='Output PNG file')
    parser.add_argument('--debug', '-d', action='store_true', help='Enable debug output')

    args = parser.parse_args()

    # Read input
    if args.input == '-':
        data = sys.stdin.buffer.read()
    else:
        with open(args.input, 'rb') as f:
            data = f.read()

    # Render
    try:
        image = render_pict(data, debug=args.debug)
        image.save(args.output, 'PNG')
        print(f"Saved {args.output}", file=sys.stderr)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        if args.debug:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
