# This is a generated file! Please edit source .ksy file and use kaitai-struct-compiler to rebuild

from pkg_resources import parse_version
import kaitaistruct
from kaitaistruct import KaitaiStruct, KaitaiStream, BytesIO


if parse_version(kaitaistruct.__version__) < parse_version('0.9'):
    raise Exception("Incompatible Kaitai Struct Python API: 0.9 or later is required, but you have %s" % (
        kaitaistruct.__version__))


class Page(KaitaiStruct):
    def __init__(self, _io, _parent=None, _root=None):
        self._io = _io
        self._parent = _parent
        self._root = _root if _root else self
        self._read()

    def _read(self):
        self.page_marker = self._io.read_bytes(2)
        if not self.page_marker == b"\x44\x52":
            raise kaitaistruct.ValidationNotEqualError(
                b"\x44\x52", self.page_marker, self._io, u"/seq/0")
        self.hyperlink_list_size = self._io.read_u2be()
        self.this_page_hyperink_index = self._io.read_u2be()
        self.hyperlink_list = [None] * (self.hyperlink_list_size)
        for i in range(self.hyperlink_list_size):
            self.hyperlink_list[i] = self._io.read_u2be()

        self.title = Page.TitleString(self._io, self, self._root)
        self.chunk_count = self._io.read_u2be()
        if self.chunk_count == 255:
            self.chunk_count2 = self._io.read_u2be()

        actual_chunk_count = self.chunk_count2 if self.chunk_count == 255 else self.chunk_count

        # Bounds check: each chunk is at least 8 bytes, validate chunk_count is reasonable
        remaining_bytes = self._io.size() - self._io.pos()
        max_possible_chunks = remaining_bytes // 8
        if actual_chunk_count > max_possible_chunks:
            # Chunk count seems wrong, likely title parsing error - try to recover
            # by limiting to what's possible
            actual_chunk_count = max_possible_chunks

        self.chunk = [None] * actual_chunk_count
        for i in range(actual_chunk_count):
            # Additional safety: stop if we're near end of data
            if self._io.pos() + 8 > self._io.size():
                self.chunk = self.chunk[:i]  # Truncate to what we successfully read
                break
            try:
                self.chunk[i] = Page.Chunk(self._io, self, self._root)
            except Exception:
                # Chunk parsing failed, truncate and stop
                self.chunk = self.chunk[:i]
                break

    class TitleString(KaitaiStruct):
        """Title can be in multiple formats:
        - Format 0x00: 2-byte length (high byte = 0x00) followed by text
        - Format 0x01: 0x01 0x00 marker, 1-byte style, 1-byte length, text1, 1-byte length, text2
        - Format 0x02: 0x02 0x00 marker, 1-byte unknown, 1-byte length, text1, 0xFFFF, 1-byte length, text2
        """
        def __init__(self, _io, _parent=None, _root=None):
            self._io = _io
            self._parent = _parent
            self._root = _root if _root else self
            self._read()

        def _read(self):
            self.format_byte = self._io.read_u1()
            self.length_or_zero = self._io.read_u1()

            if self.format_byte == 1:
                # Format 0x01: 0x01 0x00, then style byte, then 1-byte length, text
                # followed by a second string (1-byte length, text)
                # Inside Mac databases may have additional entries after the two titles
                self.extended_style = self._io.read_u1()
                self.extended_length = self._io.read_u1()
                self.length = self.extended_length
                self.text = (self._io.read_bytes(self.length)).decode(u"mac_roman")

                # Read second title string
                self.second_length = self._io.read_u1()
                self.second_text = (self._io.read_bytes(self.second_length)).decode(u"mac_roman")

                # Read additional entries (no index, just len+text) until terminator
                self.additional_entries = []
                while True:
                    next_byte = self._io.read_u1()
                    if next_byte == 0xff:
                        # Explicit end marker, chunk_count follows
                        break
                    if next_byte == 0x00:
                        # Could be: high byte of chunk_count, 00 FF terminator, or padding
                        saved_pos = self._io.pos()
                        low_byte = self._io.read_u1()
                        if low_byte == 0xff:
                            break
                        if low_byte < 200 and self._io.pos() + 6 <= self._io.size():
                            unknown = self._io.read_u2be()
                            y = self._io.read_u2be()
                            x = self._io.read_u2be()
                            # Mask off high bit (0x8000) which can be set for formatting
                            if (y & 0x7fff) < 2000 and (x & 0x7fff) < 1000:
                                self._io.seek(saved_pos - 1)
                                break
                        self._io.seek(saved_pos)
                        if low_byte == 0:
                            # Double zero: 00 00 - check if next byte is chunk_count
                            if self._io.pos() + 8 <= self._io.size():
                                peek_pos = self._io.pos()
                                potential_count = self._io.read_u1()
                                if potential_count > 0 and potential_count < 250:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    # Mask off high bit (0x8000) which can be set for formatting
                                    if (y & 0x7fff) < 2000 and (x & 0x7fff) < 1000:
                                        self._io.seek(peek_pos - 2)
                                        break
                                self._io.seek(peek_pos)
                            continue
                        entry_raw = self._io.read_bytes(low_byte)
                        entry_text = entry_raw.decode(u"mac_roman")
                        self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                        continue
                    entry_raw = self._io.read_bytes(next_byte)
                    entry_text = entry_raw.decode(u"mac_roman")
                    self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                    if len(self.additional_entries) > 100:
                        break
                return

            elif 3 <= self.format_byte <= 31:
                # Formats 0x03-0x1F: Inside Mac-style index pages
                # Second byte is HIGH byte of first entry's index
                # Structure: N indexed entries + additional unlinked entries + 0xFF terminator + chunk_count
                # Entry with index: index(2) + len(1) + text(len)
                # Entry without index: len(1) + text(len)
                num_linked_entries = self.format_byte

                # Read linked entries - first entry's index high byte is in length_or_zero
                self.index_entries = []
                for i in range(num_linked_entries):
                    if i == 0:
                        # First entry: use length_or_zero as high byte of index
                        entry_index = (self.length_or_zero << 8) | self._io.read_u1()
                    else:
                        entry_index = self._io.read_u2be()
                    entry_len = self._io.read_u1()
                    entry_raw = self._io.read_bytes(entry_len)
                    entry_text = entry_raw.decode(u"mac_roman")
                    self.index_entries.append({'index': entry_index, 'text': entry_text, 'raw_bytes': entry_raw})

                # First entry is the main title
                if self.index_entries:
                    self.text = self.index_entries[0]['text']
                    self.length = len(self.text)
                else:
                    self.text = ""
                    self.length = 0

                # Read additional unlinked entries (no index, just len+text) until terminator
                # Terminator can be: 0xFF byte, OR chunk_count (00 XX where XX is small)
                self.additional_entries = []
                while True:
                    next_byte = self._io.read_u1()
                    if next_byte == 0xff:
                        # Explicit end marker, chunk_count follows
                        break
                    if next_byte == 0x00:
                        # Could be: (1) high byte of chunk_count, (2) 00 FF terminator, or (3) padding
                        saved_pos = self._io.pos()
                        low_byte = self._io.read_u1()
                        # Check for 00 FF terminator
                        if low_byte == 0xff:
                            # This is the terminator, chunk_count follows
                            break
                        # Check if this looks like chunk_count (small value) followed by valid chunk
                        if low_byte < 200 and self._io.pos() + 6 <= self._io.size():
                            unknown = self._io.read_u2be()
                            y = self._io.read_u2be()
                            x = self._io.read_u2be()
                            # Mask off high bit (0x8000) which can be set for formatting
                            if (y & 0x7fff) < 2000 and (x & 0x7fff) < 1000:
                                # This looks like chunk_count, seek back to before the 0x00
                                self._io.seek(saved_pos - 1)
                                break
                        # Not chunk_count, continue (skip the 00 byte and read low_byte as entry len)
                        self._io.seek(saved_pos)
                        if low_byte == 0:
                            # Double zero: 00 00 - check if next byte is chunk_count
                            if self._io.pos() + 8 <= self._io.size():
                                peek_pos = self._io.pos()
                                potential_count = self._io.read_u1()
                                if potential_count > 0 and potential_count < 250:
                                    # Check if followed by valid chunk header
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    # Mask off high bit (0x8000) which can be set for formatting
                                    if (y & 0x7fff) < 2000 and (x & 0x7fff) < 1000:
                                        # This is 00 00 chunk_count pattern
                                        self._io.seek(peek_pos - 2)  # Back to first 00
                                        break
                                self._io.seek(peek_pos)
                            continue
                        entry_raw = self._io.read_bytes(low_byte)
                        entry_text = entry_raw.decode(u"mac_roman")
                        self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                        continue
                    # next_byte is the entry length
                    entry_raw = self._io.read_bytes(next_byte)
                    entry_text = entry_raw.decode(u"mac_roman")
                    self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})

                    # Safety limit
                    if len(self.additional_entries) > 100:
                        break

                # No padding needed - chunk_count follows directly
                return

            elif self.format_byte == 2 and self.length_or_zero != 0:
                # Format 0x02 Inside Mac variant: 2 index entries
                # Second byte is HIGH byte of first entry's index
                # Same structure as 0x03-0x1F but with exactly 2 indexed entries
                num_linked_entries = 2

                # Read linked entries - first entry's index high byte is in length_or_zero
                self.index_entries = []
                for i in range(num_linked_entries):
                    if i == 0:
                        entry_index = (self.length_or_zero << 8) | self._io.read_u1()
                    else:
                        entry_index = self._io.read_u2be()
                    entry_len = self._io.read_u1()
                    entry_raw = self._io.read_bytes(entry_len)
                    entry_text = entry_raw.decode(u"mac_roman")
                    self.index_entries.append({'index': entry_index, 'text': entry_text, 'raw_bytes': entry_raw})

                if self.index_entries:
                    self.text = self.index_entries[0]['text']
                    self.length = len(self.text)
                else:
                    self.text = ""
                    self.length = 0

                # Read additional unlinked entries (no index, just len+text) until terminator
                self.additional_entries = []
                while True:
                    next_byte = self._io.read_u1()
                    if next_byte == 0xff:
                        # Explicit end marker, chunk_count follows
                        break
                    if next_byte == 0x00:
                        # Could be: (1) high byte of chunk_count, (2) 00 FF terminator, or (3) padding
                        saved_pos = self._io.pos()
                        low_byte = self._io.read_u1()
                        # Check for 00 FF terminator
                        if low_byte == 0xff:
                            break
                        if low_byte < 200 and self._io.pos() + 6 <= self._io.size():
                            unknown = self._io.read_u2be()
                            y = self._io.read_u2be()
                            x = self._io.read_u2be()
                            # Mask off high bit (0x8000) which can be set for formatting
                            if (y & 0x7fff) < 2000 and (x & 0x7fff) < 1000:
                                self._io.seek(saved_pos - 1)
                                break
                        self._io.seek(saved_pos)
                        if low_byte == 0:
                            # Double zero: 00 00 - check if next byte is chunk_count
                            if self._io.pos() + 8 <= self._io.size():
                                peek_pos = self._io.pos()
                                potential_count = self._io.read_u1()
                                if potential_count > 0 and potential_count < 250:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    # Mask off high bit (0x8000) which can be set for formatting
                                    if (y & 0x7fff) < 2000 and (x & 0x7fff) < 1000:
                                        self._io.seek(peek_pos - 2)
                                        break
                                self._io.seek(peek_pos)
                            continue
                        entry_raw = self._io.read_bytes(low_byte)
                        entry_text = entry_raw.decode(u"mac_roman")
                        self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                        continue
                    entry_raw = self._io.read_bytes(next_byte)
                    entry_text = entry_raw.decode(u"mac_roman")
                    self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                    if len(self.additional_entries) > 100:
                        break
                return

            elif self.format_byte == 2 and self.length_or_zero == 0:
                # Format 0x02 MacTech variant: 0x02 0x00, total_size byte, then multiple title strings
                # Structure: len + text, possibly with 00 XX style markers or FFFF delimiters
                # 00 FF marks end of titles - chunk_count follows immediately after
                self.total_size = self._io.read_u1()  # Note: not used for positioning

                # Read first title
                self.extended_length = self._io.read_u1()
                self.length = self.extended_length
                self.text = (self._io.read_bytes(self.length)).decode(u"mac_roman")

                # Read additional titles until we hit end marker (00 FF) or chunk_count
                self.additional_titles = []
                while True:
                    # Peek at next byte to determine what follows
                    next_byte = self._io.read_u1()

                    if next_byte == 0x00:
                        # Could be: 00 FF (end), 00 00 XX (double-zero + chunk_count), 00 XX (style marker)
                        saved_pos = self._io.pos()
                        following = self._io.read_u1()
                        if following == 0xff:
                            break  # End of titles - chunk_count follows immediately
                        if following == 0x00:
                            # Pattern: 00 00 XX ... - the "00 XX" might be chunk_count
                            # following (0x00) is high byte of chunk_count
                            if self._io.pos() + 7 <= self._io.size():
                                low_byte = self._io.read_u1()
                                chunk_count = low_byte  # chunk_count = 0x00XX = low_byte
                                unknown = self._io.read_u2be()
                                y = self._io.read_u2be()
                                x = self._io.read_u2be()
                                # y can have high bit set (0x8000) for formatting, mask it off
                                y_actual = y & 0x7fff
                                x_actual = x & 0x7fff
                                if chunk_count > 0 and chunk_count < 250 and y_actual < 2000 and x_actual < 1000:
                                    # This is 00 + chunk_count (00 XX) pattern
                                    self._io.seek(saved_pos)  # Position at first 00 of chunk_count
                                    break
                            self._io.seek(saved_pos + 1)  # Skip the 00, continue
                            continue
                        # Check if 'following' looks like chunk_count followed by valid chunk header
                        if following < 200 and self._io.pos() + 6 <= self._io.size():
                            unknown = self._io.read_u2be()
                            y = self._io.read_u2be()
                            x = self._io.read_u2be()
                            # y/x can have high bit set (0x8000) for formatting
                            y_actual = y & 0x7fff
                            x_actual = x & 0x7fff
                            if y_actual < 2000 and x_actual < 1000:
                                # This looks like chunk_count, seek back to before the 0x00
                                self._io.seek(saved_pos - 1)
                                break
                        # Didn't match - check if this is '00 NN XX' pattern where NN is end marker
                        # and XX is the actual chunk_count (e.g., 00 02 63 means end marker 02, chunk_count 63)
                        self._io.seek(saved_pos)
                        if following < 16 and self._io.pos() + 8 <= self._io.size():
                            # Skip 'following', read potential chunk_count and validate
                            self._io.read_u1()  # skip 'following'
                            potential_chunk_count = self._io.read_u1()
                            if potential_chunk_count > 0 and potential_chunk_count < 250:
                                unknown = self._io.read_u2be()
                                y = self._io.read_u2be()
                                x = self._io.read_u2be()
                                y_actual = y & 0x7fff
                                x_actual = x & 0x7fff
                                if y_actual < 2000 and x_actual < 1000:
                                    # This is '00 NN chunk_count' pattern, seek back to chunk_count
                                    self._io.seek(saved_pos + 1)  # Position at chunk_count
                                    break
                        # Style marker (00 XX) - skip and continue to read next title
                        self._io.seek(saved_pos + 1)  # Position after the following byte
                        continue
                    elif next_byte == 0xff:
                        # Check what follows
                        saved_pos = self._io.pos()
                        following = self._io.read_u1()
                        if following == 0xff:
                            # FFFF delimiter - next byte is title length
                            continue
                        elif following == 0x00:
                            # FF 00 = terminator, seek back so chunk_count is read at correct position
                            self._io.seek(saved_pos)
                            break
                        else:
                            # Treat following as title length
                            title_len = following
                            if title_len == 0:
                                self._io.seek(saved_pos)
                                break
                            title_text = (self._io.read_bytes(title_len)).decode(u"mac_roman")
                            self.additional_titles.append(title_text)
                    else:
                        # next_byte is the title length
                        title_len = next_byte
                        title_text = (self._io.read_bytes(title_len)).decode(u"mac_roman")
                        self.additional_titles.append(title_text)

                # Format 0x02: chunk_count follows immediately after end marker or heuristic detection
                # No padding needed
                return

            else:
                # Format 0x00: format_byte is high byte (0x00), length_or_zero is actual length
                # Inside Mac databases may have additional entries after the title
                self.length = self.length_or_zero
                self.text = (self._io.read_bytes(self.length)).decode(u"mac_roman")

                # Check if there are additional entries (Inside Mac style)
                # Peek ahead to see if next byte is a potential entry length or chunk_count
                self.additional_entries = []
                while True:
                    next_byte = self._io.read_u1()
                    if next_byte == 0xff:
                        # 0xFF = terminator, chunk_count follows
                        break
                    if next_byte == 0x00:
                        # Could be chunk_count or padding
                        saved_pos = self._io.pos()
                        low_byte = self._io.read_u1()
                        if low_byte == 0xff:
                            # 00 FF = terminator
                            break
                        if low_byte < 200 and self._io.pos() + 6 <= self._io.size():
                            unknown = self._io.read_u2be()
                            y = self._io.read_u2be()
                            x = self._io.read_u2be()
                            # Mask off high bit (0x8000) which can be set for formatting
                            if (y & 0x7fff) < 2000 and (x & 0x7fff) < 1000:
                                self._io.seek(saved_pos - 1)
                                break
                        self._io.seek(saved_pos)
                        if low_byte == 0:
                            # Double zero: 00 00 - check if next byte is chunk_count
                            if self._io.pos() + 8 <= self._io.size():
                                peek_pos = self._io.pos()
                                potential_count = self._io.read_u1()
                                if potential_count > 0 and potential_count < 250:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    # Mask off high bit (0x8000) which can be set for formatting
                                    if (y & 0x7fff) < 2000 and (x & 0x7fff) < 1000:
                                        self._io.seek(peek_pos - 2)
                                        break
                                self._io.seek(peek_pos)
                            continue
                        entry_raw = self._io.read_bytes(low_byte)
                        entry_text = entry_raw.decode(u"mac_roman")
                        self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                        continue
                    # next_byte is entry length
                    entry_raw = self._io.read_bytes(next_byte)
                    entry_text = entry_raw.decode(u"mac_roman")
                    self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                    if len(self.additional_entries) > 100:
                        break
                return

    class PascalString(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            self._io = _io
            self._parent = _parent
            self._root = _root if _root else self
            self._read()

        def _read(self):
            self.length = self._io.read_u2be()
            self.raw_bytes = self._io.read_bytes(self.length)
            self.text = self.raw_bytes.decode(u"mac_roman")
            self._unnamed2 = self._io.read_bytes(((2 - self._io.pos()) % 2))

    class Chunk(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            self._io = _io
            self._parent = _parent
            self._root = _root if _root else self
            self._read()

        def _read(self):
            self.unknown = self._io.read_u2be()
            self.ycoord = self._io.read_u2be()
            self.xcoord = self._io.read_u2be()
            self.content = Page.PascalString(self._io, self, self._root)
