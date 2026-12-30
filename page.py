# Clean deterministic parser for THINK Reference page records (see kaitai/Page.ksy)

import kaitaistruct
from kaitaistruct import KaitaiStruct, KaitaiStream, BytesIO


class Page(KaitaiStruct):
    def __init__(self, _io, _parent=None, _root=None):
        self._io = _io
        self._parent = _parent
        self._root = _root if _root else self
        self._read()

    def _read(self):
        self.page_marker = self._io.read_bytes(2)
        if self.page_marker != b"\x44\x52":
            raise kaitaistruct.ValidationNotEqualError(
                b"\x44\x52", self.page_marker, self._io, u"/seq/0")

        self.hyperlink_list_size = self._io.read_u2be()
        self.hyperlink_list = [
            self._io.read_u2be() for _ in range(self.hyperlink_list_size)
        ]

        # Optional clickable hotspot rectangles (QuickDraw Rect: top, left, bottom, right)
        # Used by large index pages such as Inside Mac - Index page 0 ("Traps A-Z").
        self.hotspot_rect_count = self._io.read_u2be()
        self.hotspot_rects = [
            (
                self._io.read_u2be(),  # top
                self._io.read_u2be(),  # left
                self._io.read_u2be(),  # bottom
                self._io.read_u2be(),  # right
            )
            for _ in range(self.hotspot_rect_count)
        ]

        self.title = Page.TitleString(self._io, self, self._root)

        self.chunk_count = self._io.read_u2be()
        self.chunk = [
            Page.Chunk(self._io, self, self._root)
            for _ in range(self.chunk_count)
        ]

    class TitleString(KaitaiStruct):
        """Page header metadata between the hotspot table and chunk_count:
        - see_also_count (u1): number of "See Also" popup menu entries
        - index_entries[see_also_count]: each is page_index (u2be, 0xFFFF = separator/external)
          followed by a 1-byte length-prefixed MacRoman string (may contain CpTk tokens)
        - page title: 1-byte length-prefixed MacRoman string (may contain CpTk tokens)
        - prototype snippet: 1-byte length-prefixed MacRoman string (C/Pascal prototype for Copy, or empty)
        - 0 or 1 pad byte to align to an even (2-byte) offset
        """
        def __init__(self, _io, _parent=None, _root=None):
            self._io = _io
            self._parent = _parent
            self._root = _root if _root else self
            self._read()

        def _read(self):
            self.see_also_count = self._io.read_u1()
            self.index_entries = []
            for _ in range(self.see_also_count):
                entry_index = self._io.read_u2be()
                entry_len = self._io.read_u1()
                entry_raw = self._io.read_bytes(entry_len)
                self.index_entries.append({
                    'index': entry_index,
                    'raw_bytes': entry_raw,
                    'text': entry_raw.decode('mac_roman'),
                })

            self.length = self._io.read_u1()
            self.raw_bytes = self._io.read_bytes(self.length)
            self.text = self.raw_bytes.decode('mac_roman')

            self.prototype_length = self._io.read_u1()
            self.prototype_raw = self._io.read_bytes(self.prototype_length)
            self.prototype = self.prototype_raw.decode('mac_roman')

            # 68k Mac 2-byte alignment before chunk_count
            if self._io.pos() % 2 == 1:
                self._pad = self._io.read_u1()

    class PascalString(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            self._io = _io
            self._parent = _parent
            self._root = _root if _root else self
            self._read()

        def _read(self):
            self.length = self._io.read_u2be()
            self.raw_bytes = self._io.read_bytes(self.length)
            self.text = self.raw_bytes.decode('mac_roman')
            self._pad = self._io.read_bytes((2 - self._io.pos()) % 2)

    class Chunk(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            self._io = _io
            self._parent = _parent
            self._root = _root if _root else self
            self._read()

        def _read(self):
            # Signed 32-bit vertical coordinate:
            # - When negative (high 16 bits == 0xFFFF and bit 15 set), the line contains
            #   one or more inline hyperlinks, and the actual y coordinate is (ycoord_raw & 0x7FFF).
            # - When non-negative, ycoord_raw is the vertical pixel coordinate (can exceed 65535 on very long pages).
            self.ycoord_raw = self._io.read_s4be()
            self.has_links = self.ycoord_raw < 0
            self.unknown = (self.ycoord_raw >> 16) & 0xFFFF
            self.ycoord = (self.ycoord_raw & 0x7FFF) if self.has_links else self.ycoord_raw
            self.xcoord = self._io.read_u2be()
            self.content = Page.PascalString(self._io, self, self._root)
