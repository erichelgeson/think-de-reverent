#!/usr/bin/env python3
"""
PICT v1/v2 to PNG Converter

Converts QuickDraw PICT vector files to PNG format using Pillow.
Supports both PICT v1 (1-byte opcodes) and v2 (2-byte opcodes).
"""

import struct
import sys
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import BinaryIO, Optional

from PIL import Image, ImageDraw


class PICTError(Exception):
    """PICT parsing error."""
    pass


# =============================================================================
# Data Types
# =============================================================================

@dataclass
class Point:
    """QuickDraw point - stored as (v, h) but Pillow needs (x, y)."""
    v: int  # vertical (y)
    h: int  # horizontal (x)

    def as_tuple(self) -> tuple[int, int]:
        """Return as (x, y) tuple for Pillow."""
        return (self.h, self.v)


@dataclass
class Rect:
    """QuickDraw rectangle."""
    top: int
    left: int
    bottom: int
    right: int

    def as_bbox(self) -> tuple[int, int, int, int]:
        """Return as (x0, y0, x1, y1) bbox for Pillow."""
        return (self.left, self.top, self.right, self.bottom)

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


@dataclass
class Polygon:
    """QuickDraw polygon."""
    points: list[Point]

    def as_tuples(self) -> list[tuple[int, int]]:
        """Return points as list of (x, y) tuples for Pillow."""
        return [p.as_tuple() for p in self.points]


class QDVerb(IntEnum):
    """QuickDraw drawing verbs."""
    FRAME = 0
    PAINT = 1
    ERASE = 2
    INVERT = 3
    FILL = 4


# =============================================================================
# Pen State
# =============================================================================

@dataclass
class PenState:
    """Tracks current drawing state."""
    fg_color: tuple[int, int, int] = (0, 0, 0)        # black
    bg_color: tuple[int, int, int] = (255, 255, 255)  # white
    pen_size: tuple[int, int] = (1, 1)                # width, height
    last_rect: Optional[Rect] = None
    last_oval: Optional[Rect] = None
    pen_loc: Point = None

    def __post_init__(self):
        if self.pen_loc is None:
            self.pen_loc = Point(0, 0)


# =============================================================================
# PICT Reader
# =============================================================================

class PICTReader:
    """Binary reader with big-endian support for PICT files."""

    def __init__(self, fp: BinaryIO):
        self.fp = fp
        self.start_offset = 0
        self._data_start = 0  # Position where PICT data starts (after 512-byte header)

    def skip(self, count: int) -> None:
        self.fp.seek(count, 1)

    def align_word(self) -> None:
        """Align position to word boundary (for PICT v2)."""
        pos = self.fp.tell() - self._data_start
        if pos % 2 == 1:
            self.fp.seek(1, 1)

    def read_bytes(self, count: int) -> bytes:
        data = self.fp.read(count)
        if len(data) < count:
            raise EOFError(f"Expected {count} bytes, got {len(data)}")
        return data

    def read_uint8(self) -> int:
        return struct.unpack('>B', self.read_bytes(1))[0]

    def read_int8(self) -> int:
        return struct.unpack('>b', self.read_bytes(1))[0]

    def read_int16(self) -> int:
        return struct.unpack('>h', self.read_bytes(2))[0]

    def read_uint16(self) -> int:
        return struct.unpack('>H', self.read_bytes(2))[0]

    def read_point(self) -> Point:
        v = self.read_int16()
        h = self.read_int16()
        return Point(v, h)

    def read_rect(self) -> Rect:
        top = self.read_int16()
        left = self.read_int16()
        bottom = self.read_int16()
        right = self.read_int16()
        return Rect(top, left, bottom, right)

    def read_rgb(self) -> tuple[int, int, int]:
        """Read 48-bit RGB color, scale to 8-bit."""
        r = self.read_uint16() >> 8
        g = self.read_uint16() >> 8
        b = self.read_uint16() >> 8
        return (r, g, b)

    def read_polygon(self) -> Polygon:
        """Read polygon: size (2), bbox (8), then points."""
        size = self.read_int16()
        _ = self.read_rect()  # bounding box, skip
        # Remaining bytes are points (4 bytes each)
        point_bytes = size - 10  # size includes the size field and bbox
        num_points = point_bytes // 4
        points = [self.read_point() for _ in range(num_points)]
        return Polygon(points)

    def read_region(self) -> bytes:
        """Read region data (just skip it)."""
        size = self.read_int16()
        # Size includes the size field itself
        if size > 2:
            return self.read_bytes(size - 2)
        return b''

    def position(self) -> int:
        return self.fp.tell()

    def eof(self) -> bool:
        pos = self.fp.tell()
        self.fp.seek(0, 2)
        end = self.fp.tell()
        self.fp.seek(pos)
        return pos >= end


# =============================================================================
# PICT Renderer
# =============================================================================

class PICTRenderer:
    """Renders PICT drawing operations using Pillow."""

    def __init__(self, width: int, height: int, offset_x: int = 0, offset_y: int = 0):
        self.image = Image.new('RGB', (width, height), (255, 255, 255))
        self.draw = ImageDraw.Draw(self.image)
        self.offset_x = offset_x
        self.offset_y = offset_y

    def _offset_point(self, p: tuple[int, int]) -> tuple[int, int]:
        return (p[0] - self.offset_x, p[1] - self.offset_y)

    def _offset_bbox(self, bbox: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        x0 = bbox[0] - self.offset_x
        y0 = bbox[1] - self.offset_y
        x1 = bbox[2] - self.offset_x
        y1 = bbox[3] - self.offset_y
        # Ensure valid bbox (x1 >= x0, y1 >= y0)
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y0, y1
        return (x0, y0, x1, y1)

    def draw_line(self, p1: Point, p2: Point, state: PenState) -> None:
        start = self._offset_point(p1.as_tuple())
        end = self._offset_point(p2.as_tuple())
        width = max(state.pen_size[0], state.pen_size[1])
        self.draw.line([start, end], fill=state.fg_color, width=width)

    def draw_rect(self, rect: Rect, verb: QDVerb, state: PenState) -> None:
        bbox = self._offset_bbox(rect.as_bbox())
        if verb == QDVerb.FRAME:
            width = max(state.pen_size[0], state.pen_size[1])
            self.draw.rectangle(bbox, outline=state.fg_color, width=width)
        elif verb in (QDVerb.PAINT, QDVerb.FILL):
            self.draw.rectangle(bbox, fill=state.fg_color)
        elif verb == QDVerb.ERASE:
            self.draw.rectangle(bbox, fill=state.bg_color)
        # INVERT is skipped (complex XOR operation)

    def draw_oval(self, rect: Rect, verb: QDVerb, state: PenState) -> None:
        bbox = self._offset_bbox(rect.as_bbox())
        if verb == QDVerb.FRAME:
            width = max(state.pen_size[0], state.pen_size[1])
            self.draw.ellipse(bbox, outline=state.fg_color, width=width)
        elif verb in (QDVerb.PAINT, QDVerb.FILL):
            self.draw.ellipse(bbox, fill=state.fg_color)
        elif verb == QDVerb.ERASE:
            self.draw.ellipse(bbox, fill=state.bg_color)

    def draw_polygon(self, poly: Polygon, verb: QDVerb, state: PenState) -> None:
        points = [self._offset_point(p) for p in poly.as_tuples()]
        if len(points) < 2:
            return
        if verb == QDVerb.FRAME:
            width = max(state.pen_size[0], state.pen_size[1])
            # Draw as connected lines
            for i in range(len(points) - 1):
                self.draw.line([points[i], points[i + 1]], fill=state.fg_color, width=width)
            # Close the polygon
            if len(points) > 2:
                self.draw.line([points[-1], points[0]], fill=state.fg_color, width=width)
        elif verb in (QDVerb.PAINT, QDVerb.FILL):
            self.draw.polygon(points, fill=state.fg_color)
        elif verb == QDVerb.ERASE:
            self.draw.polygon(points, fill=state.bg_color)

    def save(self, path: str) -> None:
        self.image.save(path, 'PNG')


# =============================================================================
# PICT Parser (v1 and v2)
# =============================================================================

class PICTParser:
    """Parser for PICT v1 and v2 formats."""

    # Opcode names for debugging
    OPCODE_NAMES = {
        0x0000: 'NOP',
        0x0001: 'Clip',
        0x0002: 'BkPat',
        0x0003: 'TxFont',
        0x0004: 'TxFace',
        0x0005: 'TxMode',
        0x0006: 'SpExtra',
        0x0007: 'PnSize',
        0x0008: 'PnMode',
        0x0009: 'PnPat',
        0x000A: 'FillPat',
        0x000B: 'OvSize',
        0x000C: 'Origin',
        0x000D: 'TxSize',
        0x000E: 'FgColor',
        0x000F: 'BkColor',
        0x0010: 'TxRatio',
        0x0011: 'Version',
        0x001A: 'RGBFgCol',
        0x001B: 'RGBBkCol',
        0x0012: 'BkPixPat',
        0x0013: 'PnPixPat',
        0x0014: 'FillPixPat',
        0x0015: 'PnLocHFrac',
        0x0016: 'ChExtra',
        0x001E: 'DefHilite',
        0x0020: 'Line',
        0x0021: 'LineFrom',
        0x0022: 'ShortLine',
        0x0023: 'ShortLineFrom',
        0x0028: 'LongText',
        0x0029: 'DHText',
        0x002A: 'DVText',
        0x002B: 'DHDVText',
        0x002C: 'fontName',
        0x002E: 'GlyphState',
        0x0030: 'frameRect',
        0x0031: 'paintRect',
        0x0032: 'eraseRect',
        0x0033: 'invertRect',
        0x0034: 'fillRect',
        0x0038: 'frameSameRect',
        0x0039: 'paintSameRect',
        0x003A: 'eraseSameRect',
        0x003B: 'invertSameRect',
        0x003C: 'fillSameRect',
        0x0040: 'frameRRect',
        0x0041: 'paintRRect',
        0x0042: 'eraseRRect',
        0x0043: 'invertRRect',
        0x0044: 'fillRRect',
        0x0050: 'frameOval',
        0x0051: 'paintOval',
        0x0052: 'eraseOval',
        0x0053: 'invertOval',
        0x0054: 'fillOval',
        0x0058: 'frameSameOval',
        0x0059: 'paintSameOval',
        0x005A: 'eraseSameOval',
        0x005B: 'invertSameOval',
        0x005C: 'fillSameOval',
        0x0060: 'frameArc',
        0x0061: 'paintArc',
        0x0062: 'eraseArc',
        0x0063: 'invertArc',
        0x0064: 'fillArc',
        0x0070: 'framePoly',
        0x0071: 'paintPoly',
        0x0072: 'erasePoly',
        0x0073: 'invertPoly',
        0x0074: 'fillPoly',
        0x0080: 'frameRgn',
        0x0081: 'paintRgn',
        0x0082: 'eraseRgn',
        0x0083: 'invertRgn',
        0x0084: 'fillRgn',
        0x0090: 'BitsRect',
        0x0091: 'BitsRgn',
        0x0098: 'PackBitsRect',
        0x0099: 'PackBitsRgn',
        0x009A: 'DirectBitsRect',
        0x009B: 'DirectBitsRgn',
        0x00A0: 'ShortComment',
        0x00A1: 'LongComment',
        0x00FF: 'EndOfPicture',
        0x02FF: 'Version',
        0x0C00: 'HeaderOp',
    }

    def __init__(self, reader: PICTReader, verbose: bool = False):
        self.reader = reader
        self.state = PenState()
        self.renderer: Optional[PICTRenderer] = None
        self.frame: Optional[Rect] = None
        self.verbose = verbose
        self.version = 1  # Default to v1, will be updated when Version opcode is seen

    def log(self, msg: str) -> None:
        if self.verbose:
            print(msg, file=sys.stderr)

    def read_opcode(self) -> int:
        """Read opcode based on PICT version."""
        if self.version == 1:
            return self.reader.read_uint8()
        else:
            # PICT v2: word-aligned 2-byte opcodes
            self.reader.align_word()
            return self.reader.read_uint16()

    def parse(self) -> Image.Image:
        """Parse the PICT file and return rendered image."""
        # Detect if file has 512-byte header or starts with PICT data directly
        # PICT data starts with: size (2), frame rect (8), version opcode
        # Files without header have reasonable size/frame at offset 0
        # Files with header have 512 bytes of padding first

        # Read first bytes to detect format
        test_data = self.reader.read_bytes(14)

        # Check if this looks like valid PICT header data
        # (reasonable frame rectangle values)
        import struct
        test_size = struct.unpack('>H', test_data[0:2])[0]
        test_top = struct.unpack('>h', test_data[2:4])[0]
        test_left = struct.unpack('>h', test_data[4:6])[0]
        test_bottom = struct.unpack('>h', test_data[6:8])[0]
        test_right = struct.unpack('>h', test_data[8:10])[0]
        test_opcode = test_data[10]

        # Heuristic: if frame looks reasonable and opcode is 0x00 or 0x11, no header
        # Require positive dimensions (bottom > top, right > left) to avoid all-zeros case
        has_header = True
        if (abs(test_top) < 5000 and abs(test_left) < 5000 and
            abs(test_bottom) < 5000 and abs(test_right) < 5000 and
            test_bottom > test_top and test_right > test_left and
            test_opcode in (0x00, 0x11)):
            has_header = False
            self.log("Detected PICT without 512-byte header")

        if has_header:
            # Skip remaining 498 bytes of header (we read 14 already)
            self.reader.skip(512 - 14)
        else:
            # Rewind to start
            self.reader.fp.seek(0)

        self.reader._data_start = self.reader.position()

        # Read picture size (ignored, may be inaccurate)
        _ = self.reader.read_int16()

        # Read frame rectangle
        self.frame = self.reader.read_rect()
        self.log(f"Frame: {self.frame}")

        # Handle negative dimensions
        width = abs(self.frame.width)
        height = abs(self.frame.height)
        if width == 0:
            width = 1
        if height == 0:
            height = 1

        # Sanity check dimensions
        if width > 10000 or height > 10000:
            raise PICTError(f"Unreasonable frame size: {width}x{height}")

        # Create renderer with frame dimensions
        self.renderer = PICTRenderer(
            width, height,
            min(self.frame.left, self.frame.right),
            min(self.frame.top, self.frame.bottom)
        )

        # Process opcodes
        max_opcodes = 100000  # Safety limit
        opcode_count = 0

        while not self.reader.eof() and opcode_count < max_opcodes:
            try:
                opcode = self.read_opcode()
            except EOFError:
                break

            opcode_count += 1

            if opcode == 0x00FF:  # End of picture
                self.log("EndOfPicture")
                break

            self._dispatch_opcode(opcode)

        return self.renderer.image

    def _dispatch_opcode(self, opcode: int) -> None:
        """Dispatch to appropriate opcode handler."""
        name = self.OPCODE_NAMES.get(opcode, f'Unknown(0x{opcode:04X})')
        self.log(f"Opcode 0x{opcode:04X}: {name}")

        # NOP
        if opcode == 0x0000:
            pass

        # Clip region
        elif opcode == 0x0001:
            self.reader.read_region()

        # Patterns (8 bytes each)
        elif opcode in (0x0002, 0x0009, 0x000A):
            self.reader.skip(8)

        # TxFont, TxMode, PnMode, TxSize (2 bytes)
        elif opcode in (0x0003, 0x0005, 0x0008, 0x000D):
            self.reader.skip(2)

        # TxFace (1 byte)
        elif opcode == 0x0004:
            self.reader.skip(1)

        # SpExtra (4 bytes - Fixed point)
        elif opcode == 0x0006:
            self.reader.skip(4)

        # PenSize
        elif opcode == 0x0007:
            v = self.reader.read_int16()
            h = self.reader.read_int16()
            self.state.pen_size = (max(1, abs(h)), max(1, abs(v)))
            self.log(f"  PenSize: {self.state.pen_size}")

        # OvSize (4 bytes)
        elif opcode == 0x000B:
            self.reader.skip(4)

        # Origin (4 bytes)
        elif opcode == 0x000C:
            self.reader.skip(4)

        # FgColor/BkColor (4 bytes - old-style color)
        elif opcode in (0x000E, 0x000F):
            self.reader.skip(4)

        # TxRatio (8 bytes)
        elif opcode == 0x0010:
            self.reader.skip(8)

        # Version (v1 style: 0x11)
        elif opcode == 0x0011:
            version_byte = self.reader.read_uint8()
            self.version = version_byte
            self.log(f"  Version: {self.version}")
            if self.version == 2:
                # Skip the 0xFF byte that follows
                self.reader.skip(1)

        # PixPatternOp (0x12-0x14): BkPixPat, PnPixPat, FillPixPat
        elif opcode in (0x0012, 0x0013, 0x0014):
            self._handle_pixel_pattern()

        # PnLocHFrac (0x15) - pen location horizontal fraction (2 bytes)
        elif opcode == 0x0015:
            self.reader.skip(2)

        # ChExtra (0x16) - extra space for characters (4 bytes, Fixed point)
        elif opcode == 0x0016:
            self.reader.skip(4)

        # Version (v2 style: 0x02FF)
        elif opcode == 0x02FF:
            self.version = 2
            self.log(f"  Version: 2 (extended)")

        # HeaderOp (v2 extended header)
        elif opcode == 0x0C00:
            # Skip 24 bytes of v2 header
            self.reader.skip(24)
            self.log("  Skipped v2 header")

        # DefHilite
        elif opcode == 0x001E:
            pass  # No data

        # RGBFgCol
        elif opcode == 0x001A:
            self.state.fg_color = self.reader.read_rgb()
            self.log(f"  FgColor: {self.state.fg_color}")

        # RGBBkCol
        elif opcode == 0x001B:
            self.state.bg_color = self.reader.read_rgb()
            self.log(f"  BgColor: {self.state.bg_color}")

        # Line (2 points)
        elif opcode == 0x0020:
            p1 = self.reader.read_point()
            p2 = self.reader.read_point()
            self.renderer.draw_line(p1, p2, self.state)
            self.state.pen_loc = p2

        # LineFrom (1 point, from pen location)
        elif opcode == 0x0021:
            p2 = self.reader.read_point()
            self.renderer.draw_line(self.state.pen_loc, p2, self.state)
            self.state.pen_loc = p2

        # ShortLine (point + signed byte deltas)
        elif opcode == 0x0022:
            p1 = self.reader.read_point()
            dh = self.reader.read_int8()
            dv = self.reader.read_int8()
            p2 = Point(p1.v + dv, p1.h + dh)
            self.renderer.draw_line(p1, p2, self.state)
            self.state.pen_loc = p2

        # ShortLineFrom (signed byte deltas from pen location)
        elif opcode == 0x0023:
            dh = self.reader.read_int8()
            dv = self.reader.read_int8()
            p1 = self.state.pen_loc
            p2 = Point(p1.v + dv, p1.h + dh)
            self.renderer.draw_line(p1, p2, self.state)
            self.state.pen_loc = p2

        # Text opcodes (skip them)
        elif opcode == 0x0028:  # LongText
            self.reader.read_point()
            length = self.reader.read_uint8()
            self.reader.skip(length)
        elif opcode == 0x0029:  # DHText
            self.reader.skip(1)  # dh
            length = self.reader.read_uint8()
            self.reader.skip(length)
        elif opcode == 0x002A:  # DVText
            self.reader.skip(1)  # dv
            length = self.reader.read_uint8()
            self.reader.skip(length)
        elif opcode == 0x002B:  # DHDVText
            self.reader.skip(2)  # dh, dv
            length = self.reader.read_uint8()
            self.reader.skip(length)
        elif opcode == 0x002C:  # fontName
            length = self.reader.read_uint16()
            self.reader.skip(length)

        # GlyphState (0x2E) - length-prefixed glyph state data
        elif opcode == 0x002E:
            length = self.reader.read_uint16()
            if length > 0:
                self.reader.skip(length)

        # Rect operations (0x30-0x34)
        elif 0x0030 <= opcode <= 0x0034:
            rect = self.reader.read_rect()
            self.state.last_rect = rect
            verb = QDVerb(opcode - 0x0030)
            self.renderer.draw_rect(rect, verb, self.state)

        # Reserved rect opcodes (0x35-0x37) - 8 bytes
        elif 0x0035 <= opcode <= 0x0037:
            self.reader.skip(8)

        # Same rect operations (0x38-0x3C)
        elif 0x0038 <= opcode <= 0x003C:
            if self.state.last_rect:
                verb = QDVerb(opcode - 0x0038)
                self.renderer.draw_rect(self.state.last_rect, verb, self.state)

        # Reserved same rect opcodes (0x3D-0x3F) - 0 bytes
        elif 0x003D <= opcode <= 0x003F:
            pass

        # RoundRect operations (0x40-0x44) - treat as rect
        elif 0x0040 <= opcode <= 0x0044:
            rect = self.reader.read_rect()
            self.state.last_rect = rect
            verb = QDVerb(opcode - 0x0040)
            self.renderer.draw_rect(rect, verb, self.state)

        # Reserved roundrect opcodes (0x45-0x47) - 8 bytes
        elif 0x0045 <= opcode <= 0x0047:
            self.reader.skip(8)

        # Same roundrect operations (0x48-0x4C) - 0 bytes
        elif 0x0048 <= opcode <= 0x004C:
            pass

        # Reserved same roundrect (0x4D-0x4F) - 0 bytes
        elif 0x004D <= opcode <= 0x004F:
            pass

        # Oval operations (0x50-0x54)
        elif 0x0050 <= opcode <= 0x0054:
            rect = self.reader.read_rect()
            self.state.last_oval = rect
            verb = QDVerb(opcode - 0x0050)
            self.renderer.draw_oval(rect, verb, self.state)

        # Reserved oval opcodes (0x55-0x57) - 8 bytes
        elif 0x0055 <= opcode <= 0x0057:
            self.reader.skip(8)

        # Same oval operations (0x58-0x5C)
        elif 0x0058 <= opcode <= 0x005C:
            if self.state.last_oval:
                verb = QDVerb(opcode - 0x0058)
                self.renderer.draw_oval(self.state.last_oval, verb, self.state)

        # Reserved same oval (0x5D-0x5F) - 0 bytes
        elif 0x005D <= opcode <= 0x005F:
            pass

        # Arc operations (0x60-0x64) - skip
        elif 0x0060 <= opcode <= 0x0064:
            self.reader.read_rect()  # bounds
            self.reader.skip(4)  # startAngle, arcAngle

        # Reserved arc opcodes (0x65-0x67) - 12 bytes (rect + angles)
        elif 0x0065 <= opcode <= 0x0067:
            self.reader.skip(12)

        # Same arc operations (0x68-0x6C) - 4 bytes (angles only)
        elif 0x0068 <= opcode <= 0x006C:
            self.reader.skip(4)

        # Reserved same arc (0x6D-0x6F) - 4 bytes
        elif 0x006D <= opcode <= 0x006F:
            self.reader.skip(4)

        # Polygon operations (0x70-0x74)
        elif 0x0070 <= opcode <= 0x0074:
            poly = self.reader.read_polygon()
            verb = QDVerb(opcode - 0x0070)
            self.renderer.draw_polygon(poly, verb, self.state)

        # Reserved polygon opcodes (0x75-0x77) - read polygon data
        elif 0x0075 <= opcode <= 0x0077:
            self.reader.read_polygon()

        # Same polygon operations (0x78-0x7C) - 0 bytes
        elif 0x0078 <= opcode <= 0x007C:
            pass

        # Reserved same polygon (0x7D-0x7F) - 0 bytes
        elif 0x007D <= opcode <= 0x007F:
            pass

        # Region operations (0x80-0x84) - skip region data
        elif 0x0080 <= opcode <= 0x0087:
            self.reader.read_region()

        # Bitmap opcodes (0x90, 0x91, 0x98, 0x99, 0x9A, 0x9B)
        elif opcode in (0x0090, 0x0091, 0x0098, 0x0099, 0x009A, 0x009B):
            self._handle_bitmap_opcode(opcode)

        # ShortComment
        elif opcode == 0x00A0:
            self.reader.skip(2)  # comment kind

        # LongComment
        elif opcode == 0x00A1:
            self.reader.skip(2)  # comment kind
            length = self.reader.read_uint16()
            self.reader.skip(length)

        # Reserved opcodes (0xA2-0xAF) - read 2-byte length
        elif 0x00A2 <= opcode <= 0x00AF:
            length = self.reader.read_uint16()
            self.reader.skip(length)

        # Reserved opcodes (0xB0-0xCF) - 0 bytes
        elif 0x00B0 <= opcode <= 0x00CF:
            pass

        # Reserved opcodes (0xD0-0xFE) - read 4-byte length
        elif 0x00D0 <= opcode <= 0x00FE:
            length = self.reader.read_uint16()
            length2 = self.reader.read_uint16()
            length = (length << 16) | length2
            self.reader.skip(length)

        # Reserved opcodes with known sizes (v2)
        elif 0x0100 <= opcode <= 0x01FF:
            self.reader.skip(2)
        elif 0x0200 <= opcode <= 0x02FE:
            self.reader.skip(4)
        elif 0x0300 <= opcode <= 0x0BFF:
            # Variable length based on opcode
            self.reader.skip(opcode >> 7)
        elif 0x0C01 <= opcode <= 0x7FFF:
            self.reader.skip(opcode >> 7)
        elif 0x8000 <= opcode <= 0x80FF:
            pass  # 0 bytes
        elif 0x8100 <= opcode <= 0x81FF:
            # Read 4-byte length
            length = self.reader.read_uint16()
            length2 = self.reader.read_uint16()
            length = (length << 16) | length2
            self.reader.skip(length)

        else:
            self.log(f"  Warning: Unknown opcode 0x{opcode:04X}")

    def _handle_pixel_pattern(self) -> None:
        """Handle pixel pattern opcodes (0x12-0x14): BkPixPat, PnPixPat, FillPixPat.

        Structure:
        1. patternType (2 bytes) - 0=old-style, 1=color, 2=RGB
        2. pattern (8 bytes) - the 8x8 1-bit pattern
        3. If patternType == 1: pixMap + colorTable + pixelData
        4. If patternType == 2: RGB color (6 bytes)
        """
        pattern_type = self.reader.read_uint16()
        self.reader.skip(8)  # 8-byte old-style pattern

        self.log(f"    PixPattern type={pattern_type}")

        if pattern_type == 1:
            # Full color pixmap pattern - read pixMap header
            row_bytes_raw = self.reader.read_uint16()
            row_bytes = row_bytes_raw & 0x3FFF
            bounds = self.reader.read_rect()

            # Read rest of pixMap header (46 bytes after rowBytes+bounds)
            self.reader.skip(2)   # version
            self.reader.skip(2)   # packType
            self.reader.skip(4)   # packSize
            self.reader.skip(4)   # hRes
            self.reader.skip(4)   # vRes
            self.reader.skip(2)   # pixelType
            self.reader.skip(2)   # pixelSize
            self.reader.skip(2)   # cmpCount
            self.reader.skip(2)   # cmpSize
            self.reader.skip(4)   # planeBytes
            self.reader.skip(4)   # pmTable
            self.reader.skip(4)   # pmReserved

            # Read color table
            self.reader.skip(4)   # ctSeed
            self.reader.skip(2)   # ctFlags
            ct_size = self.reader.read_uint16()
            for _ in range(ct_size + 1):
                self.reader.skip(8)  # index(2) + rgb(6)

            # Read pixel data (height scanlines)
            height = bounds.bottom - bounds.top
            if row_bytes > 250:
                for _ in range(height):
                    scanline_len = self.reader.read_uint16()
                    self.reader.skip(scanline_len)
            else:
                for _ in range(height):
                    scanline_len = self.reader.read_uint8()
                    self.reader.skip(scanline_len)

        elif pattern_type == 2:
            # RGB pattern - just an RGB color (6 bytes)
            self.reader.skip(6)

    def _unpack_bits(self, packed: bytes, expected_len: int) -> bytes:
        """Unpack PackBits RLE compressed data."""
        result = bytearray()
        i = 0
        while i < len(packed) and len(result) < expected_len:
            flag = packed[i]
            i += 1
            if flag < 128:
                # Literal run: copy next (flag + 1) bytes
                count = flag + 1
                if i + count <= len(packed):
                    result.extend(packed[i:i + count])
                    i += count
            elif flag > 128:
                # Repeat run: repeat next byte (257 - flag) times
                count = 257 - flag
                if i < len(packed):
                    result.extend([packed[i]] * count)
                    i += 1
            # flag == 128 is NOP
        return bytes(result[:expected_len])

    def _handle_bitmap_opcode(self, opcode: int) -> None:
        """Handle bitmap/pixmap opcodes (0x90, 0x91, 0x98, 0x99, 0x9A, 0x9B)."""
        self.log(f"  Handling bitmap opcode 0x{opcode:04X}")

        # Read rowBytes
        row_bytes_raw = self.reader.read_uint16()
        is_pixmap = bool(row_bytes_raw & 0x8000)
        row_bytes = row_bytes_raw & 0x3FFF

        self.log(f"    rowBytes={row_bytes}, is_pixmap={is_pixmap}")

        # Read bounds rectangle
        bounds = self.reader.read_rect()
        self.log(f"    bounds={bounds}")

        height = bounds.bottom - bounds.top
        width = bounds.right - bounds.left

        bits_per_pixel = 1
        color_table = [(255, 255, 255), (0, 0, 0)]  # Default B&W

        if is_pixmap:
            # Read pixmap header (46 bytes after rowBytes+bounds already read)
            # Structure: version(2), packType(2), packSize(4), hRes(4), vRes(4),
            #            pixelType(2), pixelSize(2), cmpCount(2), cmpSize(2),
            #            planeBytes(4), pmTable(4), pmReserved(4)
            _version = self.reader.read_uint16()
            _pack_type = self.reader.read_uint16()
            _pack_size = self.reader.read_uint16()
            self.reader.skip(2)  # pack_size high word
            _h_res = self.reader.read_uint16()
            self.reader.skip(2)  # h_res frac
            _v_res = self.reader.read_uint16()
            self.reader.skip(2)  # v_res frac
            _pixel_type = self.reader.read_uint16()
            bits_per_pixel = self.reader.read_uint16()
            _cmp_count = self.reader.read_uint16()
            _cmp_size = self.reader.read_uint16()
            self.reader.skip(4)  # planeBytes
            self.reader.skip(4)  # pmTable
            self.reader.skip(4)  # pmReserved

            self.log(f"    bits_per_pixel={bits_per_pixel}")

            # Read color table
            _ct_seed = self.reader.read_uint16()
            self.reader.skip(2)  # seed high
            _ct_flags = self.reader.read_uint16()
            ct_size = self.reader.read_uint16()
            color_table = []
            for _ in range(ct_size + 1):
                _index = self.reader.read_uint16()
                r = self.reader.read_uint16() >> 8
                g = self.reader.read_uint16() >> 8
                b = self.reader.read_uint16() >> 8
                color_table.append((r, g, b))
            self.log(f"    color_table has {len(color_table)} entries")

        # Read srcRect, dstRect, mode
        src_rect = self.reader.read_rect()
        dst_rect = self.reader.read_rect()
        mode = self.reader.read_uint16()
        self.log(f"    srcRect={src_rect}, dstRect={dst_rect}, mode={mode}")

        # For region-clipped opcodes, skip the region
        if opcode in (0x0091, 0x0099, 0x009B):
            self.reader.read_region()

        # Now read the pixel data
        if height <= 0 or width <= 0:
            self.log("    Empty bitmap, skipping")
            return

        # For packed opcodes (0x98, 0x99), read PackBits compressed data
        if opcode in (0x0098, 0x0099):
            pixels = self._read_packbits_data(row_bytes, height)
        elif opcode in (0x0090, 0x0091):
            # Uncompressed - just read raw data
            pixels = self.reader.read_bytes(row_bytes * height)
        else:
            # DirectBits (0x9A, 0x9B) - more complex, skip for now
            self.log("    DirectBits not fully supported, skipping pixel data")
            return

        # Render the bitmap
        self._render_bitmap(pixels, bounds, dst_rect, row_bytes, bits_per_pixel, color_table)

    def _read_packbits_data(self, row_bytes: int, height: int) -> bytes:
        """Read PackBits compressed scanlines."""
        pixels = bytearray()

        for y in range(height):
            # Read scanline byte count
            if row_bytes > 250:
                scanline_len = self.reader.read_uint16()
            else:
                scanline_len = self.reader.read_uint8()

            # Read packed scanline
            packed = self.reader.read_bytes(scanline_len)

            # Unpack
            unpacked = self._unpack_bits(packed, row_bytes)
            pixels.extend(unpacked)

            # Pad to row_bytes if needed
            if len(unpacked) < row_bytes:
                pixels.extend(bytes(row_bytes - len(unpacked)))

        return bytes(pixels)

    def _render_bitmap(self, pixels: bytes, bounds: Rect, dst_rect: Rect,
                       row_bytes: int, bits_per_pixel: int,
                       color_table: list[tuple[int, int, int]]) -> None:
        """Render bitmap data to the image."""
        height = bounds.bottom - bounds.top
        width = bounds.right - bounds.left

        # Calculate destination position with offset
        dst_x = dst_rect.left - self.renderer.offset_x
        dst_y = dst_rect.top - self.renderer.offset_y

        self.log(f"    Rendering {width}x{height} bitmap at ({dst_x}, {dst_y})")

        for y in range(height):
            row_start = y * row_bytes
            for x in range(width):
                # Calculate pixel index based on bits_per_pixel
                if bits_per_pixel == 1:
                    byte_idx = row_start + (x // 8)
                    bit_idx = 7 - (x % 8)
                    if byte_idx < len(pixels):
                        pixel_val = (pixels[byte_idx] >> bit_idx) & 1
                    else:
                        pixel_val = 0
                elif bits_per_pixel == 2:
                    byte_idx = row_start + (x // 4)
                    shift = 6 - (x % 4) * 2
                    if byte_idx < len(pixels):
                        pixel_val = (pixels[byte_idx] >> shift) & 0x03
                    else:
                        pixel_val = 0
                elif bits_per_pixel == 4:
                    byte_idx = row_start + (x // 2)
                    shift = 4 if (x % 2) == 0 else 0
                    if byte_idx < len(pixels):
                        pixel_val = (pixels[byte_idx] >> shift) & 0x0F
                    else:
                        pixel_val = 0
                elif bits_per_pixel == 8:
                    byte_idx = row_start + x
                    if byte_idx < len(pixels):
                        pixel_val = pixels[byte_idx]
                    else:
                        pixel_val = 0
                else:
                    continue  # Unsupported depth

                # Look up color
                if pixel_val < len(color_table):
                    color = color_table[pixel_val]
                else:
                    color = (0, 0, 0)

                # Draw pixel
                px = dst_x + x
                py = dst_y + y
                if 0 <= px < self.renderer.image.width and 0 <= py < self.renderer.image.height:
                    self.renderer.image.putpixel((px, py), color)


# =============================================================================
# Main
# =============================================================================

def convert_pict_to_png(input_path: str, output_path: str, verbose: bool = False) -> None:
    """Convert a PICT file to PNG."""
    with open(input_path, 'rb') as fp:
        reader = PICTReader(fp)
        parser = PICTParser(reader, verbose=verbose)
        image = parser.parse()
        image.save(output_path, 'PNG')
        print(f"Saved: {output_path}")


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: pict2png.py [-v] <input.pict> [output.png]", file=sys.stderr)
        print("  -v  Verbose mode (show opcodes)", file=sys.stderr)
        return 1

    args = sys.argv[1:]
    verbose = False

    if args[0] == '-v':
        verbose = True
        args = args[1:]

    if not args:
        print("Error: No input file specified", file=sys.stderr)
        return 1

    input_path = args[0]

    if not Path(input_path).exists():
        print(f"Error: File not found: {input_path}", file=sys.stderr)
        return 1

    if len(args) >= 2:
        output_path = args[1]
    else:
        output_path = str(Path(input_path).with_suffix('.png'))

    try:
        convert_pict_to_png(input_path, output_path, verbose=verbose)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
