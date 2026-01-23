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

        # Check if TitleString pre-read the chunk_count (index page format)
        if hasattr(self.title, 'pre_read_chunk_count') and self.title.pre_read_chunk_count is not None:
            self.chunk_count = self.title.pre_read_chunk_count
        else:
            self.chunk_count = self._io.read_u2be()
            if self.chunk_count == 255:
                self.chunk_count2 = self._io.read_u2be()

        actual_chunk_count = getattr(self, 'chunk_count2', None) if self.chunk_count == 255 else self.chunk_count
        if actual_chunk_count is None:
            actual_chunk_count = self.chunk_count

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
                        # Could be: (1) 0x00 terminator with chunk_count following
                        #           (2) 0x00 XX entry, or (3) 0x00 FF terminator
                        saved_pos = self._io.pos()

                        # First check for 0x00 0xFF terminator
                        low_byte = self._io.read_u1()
                        if low_byte == 0xff:
                            break

                        # MacTech style: 0x00 is just a terminator, next 2 bytes are chunk_count
                        # Check if the 2 bytes starting at saved_pos look like chunk_count
                        # and the 8 bytes after that look like a valid chunk header
                        if self._io.pos() + 7 <= self._io.size():
                            self._io.seek(saved_pos)
                            potential_count = self._io.read_u2be()
                            if 0 < potential_count < 5000:
                                unknown = self._io.read_u2be()
                                y = self._io.read_u2be()
                                x = self._io.read_u2be()
                                y_actual = y & 0x7fff
                                x_actual = x & 0x7fff
                                if y_actual < 2000 and x_actual < 1000:
                                    # This looks like valid chunk data - 0x00 was terminator
                                    self._io.seek(saved_pos)
                                    break

                        # Not MacTech style, check other patterns
                        self._io.seek(saved_pos)
                        low_byte = self._io.read_u1()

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
                            # Double zero: 00 00 XX - check if XX is chunk_count
                            if self._io.pos() + 7 <= self._io.size():
                                potential_count = self._io.read_u1()
                                if potential_count > 0 and potential_count < 250:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    y_actual = y & 0x7fff
                                    x_actual = x & 0x7fff
                                    if unknown == 0 and y_actual < 2000 and x_actual < 1000:
                                        # Valid chunk found - pre-read chunk_count
                                        self.pre_read_chunk_count = potential_count
                                        self._io.seek(self._io.pos() - 6)
                                        return
                                    self._io.seek(saved_pos + 1)
                                else:
                                    self._io.seek(saved_pos + 1)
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

            elif 1 <= self.format_byte <= 31 and self.length_or_zero == 0xff:
                # Index page format: count + FFFF + len+text entries + 00 XX indexed entries + content
                # Structure: count(1) FF FF len(1) text ... FFFF len(1) text ... 00 XX len(1) text ... 00 01 chunk_count chunks
                # The format_byte is the count, length_or_zero is first FF of FFFF delimiter
                self.index_entries = []
                self.additional_entries = []
                self.pre_read_chunk_count = None  # Will be set if we find 00 01 chunk_count pattern

                # First, scan for valid chunk headers to find where chunks actually start
                scan_start = self._io.pos()
                chunk_header_pos = None
                for scan_pos in range(scan_start, self._io.size() - 8):
                    self._io.seek(scan_pos)
                    unknown = self._io.read_u2be()
                    y = self._io.read_u2be()
                    x = self._io.read_u2be()
                    str_len = self._io.read_u2be()
                    y_actual = y & 0x7fff
                    x_actual = x & 0x7fff
                    if unknown == 0 and y_actual < 2000 and x_actual < 1000 and str_len < 5000:
                        if scan_pos + 8 + str_len <= self._io.size():
                            chunk_header_pos = scan_pos
                            break
                self._io.seek(scan_start)

                # If we found a chunk header, use it directly as a fallback
                if chunk_header_pos is not None:
                    if chunk_header_pos >= 1:
                        self._io.seek(chunk_header_pos - 1)
                        self.pre_read_chunk_count = self._io.read_u1()
                        if self.pre_read_chunk_count == 0 and chunk_header_pos >= 2:
                            self._io.seek(chunk_header_pos - 2)
                            self.pre_read_chunk_count = self._io.read_u2be()
                        self._io.seek(chunk_header_pos)
                    else:
                        self._io.seek(chunk_header_pos)
                    self.text = ""
                    self.length = 0
                    return

                # Skip the second FF (we already read first FF as length_or_zero)
                next_byte = self._io.read_u1()
                # Now at position after FFFF

                # Read FFFF-delimited entries
                while True:
                    next_byte = self._io.read_u1()
                    if next_byte == 0xff:
                        # Check for FFFF delimiter
                        peek = self._io.read_u1()
                        if peek == 0xff:
                            continue  # Skip FFFF, read next entry
                        else:
                            # Single FF followed by length - read entry
                            self._io.seek(self._io.pos() - 1)
                            entry_len = peek
                            if entry_len > 0 and self._io.pos() + entry_len <= self._io.size():
                                entry_raw = self._io.read_bytes(entry_len)
                                entry_text = entry_raw.decode(u"mac_roman")
                                self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                            continue
                    if next_byte == 0x00:
                        # Start of 00 XX indexed entries OR 00 NN chunk_count marker
                        saved_pos = self._io.pos()
                        second_byte = self._io.read_u1()

                        # Check for 00 00 XX pattern - XX might be chunk_count
                        if second_byte == 0x00:
                            if self._io.pos() + 7 <= self._io.size():
                                potential_count = self._io.read_u1()
                                if potential_count > 0:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    y_actual = y & 0x7fff
                                    x_actual = x & 0x7fff
                                    if unknown == 0 and y_actual < 2000 and x_actual < 1000:
                                        # Valid chunk header found - store chunk_count
                                        self.pre_read_chunk_count = potential_count
                                        self._io.seek(self._io.pos() - 6)
                                        self.text = self.additional_entries[0]['text'] if self.additional_entries else ""
                                        self.length = len(self.text)
                                        return
                                    self._io.seek(saved_pos + 1)
                                else:
                                    self._io.seek(saved_pos + 1)
                            continue

                        # Check for 00 NN XX pattern (NN <= 0x10 is chunk_count marker)
                        if 0x01 <= second_byte <= 0x10:
                            # This could be 00 NN chunk_count - check if valid chunk follows
                            if self._io.pos() + 8 <= self._io.size():
                                potential_count = self._io.read_u1()
                                unknown = self._io.read_u2be()
                                y = self._io.read_u2be()
                                x = self._io.read_u2be()
                                y_actual = y & 0x7fff
                                x_actual = x & 0x7fff
                                if unknown == 0 and y_actual < 2000 and x_actual < 1000 and potential_count > 0:
                                    # Valid chunk header found - store chunk_count and position at first chunk
                                    self.pre_read_chunk_count = potential_count
                                    # Stream is now positioned right after chunk header peek, seek back to chunk start
                                    self._io.seek(self._io.pos() - 6)  # Back to start of first chunk
                                    self.text = self.additional_entries[0]['text'] if self.additional_entries else ""
                                    self.length = len(self.text)
                                    return
                            self._io.seek(saved_pos + 1)

                        # 00 XX len text = indexed entry (XX is page reference)
                        page_ref = second_byte
                        entry_len = self._io.read_u1()
                        if entry_len == 0 or self._io.pos() + entry_len > self._io.size():
                            # Invalid - might be end of entries, seek back
                            self._io.seek(saved_pos)
                            break
                        entry_raw = self._io.read_bytes(entry_len)
                        entry_text = entry_raw.decode(u"mac_roman")
                        self.index_entries.append({'index': page_ref, 'text': entry_text, 'raw_bytes': entry_raw})
                        continue

                    # Regular entry: next_byte is length
                    entry_len = next_byte
                    if entry_len == 0 or self._io.pos() + entry_len > self._io.size():
                        self._io.seek(self._io.pos() - 1)
                        break
                    entry_raw = self._io.read_bytes(entry_len)
                    entry_text = entry_raw.decode(u"mac_roman")
                    self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})

                    if len(self.additional_entries) + len(self.index_entries) > 200:
                        break

                # After index entries, look for chunk_count
                # Pattern: title_len title 00 01 chunk_count OR just chunk_count
                while self._io.pos() + 8 <= self._io.size():
                    b1 = self._io.read_u1()
                    if b1 == 0x00:
                        b2 = self._io.read_u1()
                        # 00 NN marker (NN <= 0x10) - chunk_count follows as 1 byte
                        if 0x01 <= b2 <= 0x10:
                            if self._io.pos() + 7 <= self._io.size():
                                potential_count = self._io.read_u1()
                                unknown = self._io.read_u2be()
                                y = self._io.read_u2be()
                                x = self._io.read_u2be()
                                y_actual = y & 0x7fff
                                x_actual = x & 0x7fff
                                if unknown == 0 and y_actual < 2000 and x_actual < 1000 and potential_count > 0:
                                    # Valid chunk found - pre-read chunk_count and position at first chunk
                                    self.pre_read_chunk_count = potential_count
                                    self._io.seek(self._io.pos() - 6)  # Position at start of first chunk
                                    break
                            break
                        elif b2 == 0x00:
                            # 00 00 XX pattern - check if XX is chunk_count
                            if self._io.pos() + 7 <= self._io.size():
                                potential_count = self._io.read_u1()
                                if potential_count > 0:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    y_actual = y & 0x7fff
                                    x_actual = x & 0x7fff
                                    if unknown == 0 and y_actual < 2000 and x_actual < 1000:
                                        # Valid chunk found - pre-read chunk_count
                                        self.pre_read_chunk_count = potential_count
                                        self._io.seek(self._io.pos() - 6)
                                        break
                                    self._io.seek(self._io.pos() - 7)
                            continue
                        else:
                            # 00 XX - another indexed entry, skip
                            entry_len = self._io.read_u1()
                            if entry_len > 0 and self._io.pos() + entry_len <= self._io.size():
                                self._io.read_bytes(entry_len)
                            continue
                    elif b1 == 0xff:
                        # FFFF delimiter or FF XX entry
                        b2 = self._io.read_u1()
                        if b2 != 0xff:
                            # FF len text - skip it
                            entry_len = b2
                            if entry_len > 0 and self._io.pos() + entry_len <= self._io.size():
                                self._io.read_bytes(entry_len)
                        continue
                    elif 1 <= b1 <= 200:
                        # Could be: entry length or chunk_count
                        # Check if followed by valid chunk header
                        if self._io.pos() + 7 <= self._io.size():
                            unknown = self._io.read_u2be()
                            y = self._io.read_u2be()
                            x = self._io.read_u2be()
                            y_actual = y & 0x7fff
                            x_actual = x & 0x7fff
                            if unknown == 0 and y_actual < 2000 and x_actual < 1000:
                                # This is chunk_count - pre-read it
                                self.pre_read_chunk_count = b1
                                self._io.seek(self._io.pos() - 6)  # Position at start of first chunk
                                break
                            # Not chunk_count - might be entry length, skip text
                            self._io.seek(self._io.pos() - 6)
                            if self._io.pos() + b1 <= self._io.size():
                                self._io.read_bytes(b1)
                        continue
                    else:
                        break

                # Set title from first additional entry if available
                if self.additional_entries:
                    self.text = self.additional_entries[0]['text']
                    self.length = len(self.text)
                else:
                    self.text = ""
                    self.length = 0
                return

            elif 3 <= self.format_byte <= 31:
                # Formats 0x03-0x1F: Inside Mac-style index pages
                # Second byte is HIGH byte of first entry's index
                # Structure: N indexed entries + additional unlinked entries + 0xFF terminator + chunk_count
                # Entry with index: index(2) + len(1) + text(len)
                # Entry without index: len(1) + text(len)
                num_linked_entries = self.format_byte

                # First, scan for valid chunk headers to find where chunks actually start
                # This helps handle malformed or unusual page structures
                scan_start = self._io.pos()
                chunk_header_pos = None
                for scan_pos in range(scan_start, self._io.size() - 8):
                    self._io.seek(scan_pos)
                    unknown = self._io.read_u2be()
                    y = self._io.read_u2be()
                    x = self._io.read_u2be()
                    str_len = self._io.read_u2be()
                    y_actual = y & 0x7fff
                    x_actual = x & 0x7fff
                    if unknown == 0 and y_actual < 2000 and x_actual < 1000 and str_len < 5000:
                        if scan_pos + 8 + str_len <= self._io.size():
                            chunk_header_pos = scan_pos
                            break
                self._io.seek(scan_start)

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

                # If we found a chunk header, use it directly as a fallback
                # This handles cases where the entry structure is non-standard
                if chunk_header_pos is not None:
                    # Get chunk_count from byte(s) before chunk header
                    if chunk_header_pos >= 1:
                        self._io.seek(chunk_header_pos - 1)
                        self.pre_read_chunk_count = self._io.read_u1()
                        if self.pre_read_chunk_count == 0 and chunk_header_pos >= 2:
                            self._io.seek(chunk_header_pos - 2)
                            self.pre_read_chunk_count = self._io.read_u2be()
                        self._io.seek(chunk_header_pos)
                    else:
                        self._io.seek(chunk_header_pos)
                    return

                # Read additional unlinked entries (no index, just len+text) until terminator
                # Terminator can be: 0xFF byte, OR chunk_count (00 XX where XX is small)
                self.additional_entries = []
                while True:
                    # If we found chunk header position and we're past it, use it directly
                    if chunk_header_pos is not None and self._io.pos() >= chunk_header_pos:
                        # Get chunk_count from byte before chunk header
                        if chunk_header_pos >= 1:
                            self._io.seek(chunk_header_pos - 1)
                            self.pre_read_chunk_count = self._io.read_u1()
                            if self.pre_read_chunk_count == 0 and chunk_header_pos >= 2:
                                # Try 2-byte chunk_count
                                self._io.seek(chunk_header_pos - 2)
                                self.pre_read_chunk_count = self._io.read_u2be()
                            self._io.seek(chunk_header_pos)
                        else:
                            self._io.seek(chunk_header_pos)
                        return

                    next_byte = self._io.read_u1()
                    if next_byte == 0xff:
                        # Explicit end marker, chunk_count follows
                        break
                    if next_byte == 0x00:
                        # Could be: (1) high byte of chunk_count, (2) 00 FF terminator, (3) 00 01 terminator, or (4) padding
                        saved_pos = self._io.pos()
                        low_byte = self._io.read_u1()
                        # Check for 00 FF terminator
                        if low_byte == 0xff:
                            # This is the terminator, chunk_count follows
                            break
                        # Check for 00 NN terminator (MacTech style with 1-byte chunk_count)
                        # NN can be 01, 02, 03, etc. - it's a marker followed by 1-byte chunk_count
                        if low_byte <= 0x10:  # Markers are typically small values
                            if self._io.pos() + 8 <= self._io.size():
                                potential_count = self._io.read_u1()
                                unknown = self._io.read_u2be()
                                y = self._io.read_u2be()
                                x = self._io.read_u2be()
                                y_actual = y & 0x7fff
                                x_actual = x & 0x7fff
                                if unknown == 0 and y_actual < 2000 and x_actual < 1000 and potential_count > 0:
                                    # Valid chunk found - pre-read chunk_count and position at first chunk
                                    self.pre_read_chunk_count = potential_count
                                    self._io.seek(self._io.pos() - 6)  # Position at start of first chunk
                                    return
                            self._io.seek(saved_pos + 1)
                            continue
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
                            # Double zero: 00 00 XX - check if XX is chunk_count
                            if self._io.pos() + 7 <= self._io.size():
                                potential_count = self._io.read_u1()
                                if potential_count > 0 and potential_count < 250:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    y_actual = y & 0x7fff
                                    x_actual = x & 0x7fff
                                    if unknown == 0 and y_actual < 2000 and x_actual < 1000:
                                        # Valid chunk found - pre-read chunk_count
                                        self.pre_read_chunk_count = potential_count
                                        self._io.seek(self._io.pos() - 6)
                                        return
                                    self._io.seek(saved_pos + 1)
                                else:
                                    self._io.seek(saved_pos + 1)
                            continue

                        # Check if reading this entry would go past the known chunk header position
                        if chunk_header_pos is not None and self._io.pos() + low_byte >= chunk_header_pos:
                            if chunk_header_pos >= 1:
                                self._io.seek(chunk_header_pos - 1)
                                self.pre_read_chunk_count = self._io.read_u1()
                                if self.pre_read_chunk_count == 0 and chunk_header_pos >= 2:
                                    self._io.seek(chunk_header_pos - 2)
                                    self.pre_read_chunk_count = self._io.read_u2be()
                                self._io.seek(chunk_header_pos)
                            else:
                                self._io.seek(chunk_header_pos)
                            return

                        entry_raw = self._io.read_bytes(low_byte)
                        entry_text = entry_raw.decode(u"mac_roman")
                        self.additional_entries.append({'text': entry_text, 'raw_bytes': entry_raw})
                        continue

                    # Before treating next_byte as entry length, check if it might be chunk_count
                    # by seeing if valid chunk data follows
                    if next_byte > 0 and self._io.pos() + 6 <= self._io.size():
                        peek_pos = self._io.pos()
                        unknown = self._io.read_u2be()
                        y = self._io.read_u2be()
                        x = self._io.read_u2be()
                        y_actual = y & 0x7fff
                        x_actual = x & 0x7fff
                        if unknown == 0 and y_actual < 2000 and x_actual < 1000:
                            # This is chunk_count, not entry length
                            self.pre_read_chunk_count = next_byte
                            self._io.seek(peek_pos)  # Position at start of first chunk
                            return
                        self._io.seek(peek_pos)

                    # Check if reading this entry would go past the known chunk header position
                    if chunk_header_pos is not None and self._io.pos() + next_byte >= chunk_header_pos:
                        # Use the fallback
                        if chunk_header_pos >= 1:
                            self._io.seek(chunk_header_pos - 1)
                            self.pre_read_chunk_count = self._io.read_u1()
                            if self.pre_read_chunk_count == 0 and chunk_header_pos >= 2:
                                self._io.seek(chunk_header_pos - 2)
                                self.pre_read_chunk_count = self._io.read_u2be()
                            self._io.seek(chunk_header_pos)
                        else:
                            self._io.seek(chunk_header_pos)
                        return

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

                # First, scan for valid chunk headers as a fallback
                scan_start = self._io.pos()
                chunk_header_pos = None
                for scan_pos in range(scan_start, self._io.size() - 8):
                    self._io.seek(scan_pos)
                    unknown = self._io.read_u2be()
                    y = self._io.read_u2be()
                    x = self._io.read_u2be()
                    str_len = self._io.read_u2be()
                    y_actual = y & 0x7fff
                    x_actual = x & 0x7fff
                    if unknown == 0 and y_actual < 2000 and x_actual < 1000 and str_len < 5000:
                        if scan_pos + 8 + str_len <= self._io.size():
                            chunk_header_pos = scan_pos
                            break
                self._io.seek(scan_start)

                # If we found a chunk header, use it directly
                if chunk_header_pos is not None:
                    if chunk_header_pos >= 1:
                        self._io.seek(chunk_header_pos - 1)
                        self.pre_read_chunk_count = self._io.read_u1()
                        if self.pre_read_chunk_count == 0 and chunk_header_pos >= 2:
                            self._io.seek(chunk_header_pos - 2)
                            self.pre_read_chunk_count = self._io.read_u2be()
                        self._io.seek(chunk_header_pos)
                    else:
                        self._io.seek(chunk_header_pos)
                    self.text = ""
                    self.length = 0
                    return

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
                            # Double zero: 00 00 XX - check if XX is chunk_count
                            if self._io.pos() + 7 <= self._io.size():
                                potential_count = self._io.read_u1()
                                if potential_count > 0 and potential_count < 250:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    y_actual = y & 0x7fff
                                    x_actual = x & 0x7fff
                                    if unknown == 0 and y_actual < 2000 and x_actual < 1000:
                                        # Valid chunk found - pre-read chunk_count
                                        self.pre_read_chunk_count = potential_count
                                        self._io.seek(self._io.pos() - 6)
                                        return
                                    self._io.seek(saved_pos + 1)
                                else:
                                    self._io.seek(saved_pos + 1)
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
                # MacTech databases have just 0x00 terminator then chunk_count

                # First, scan for valid chunk headers as a fallback
                scan_start = self._io.pos()
                chunk_header_pos = None
                for scan_pos in range(scan_start, self._io.size() - 8):
                    self._io.seek(scan_pos)
                    unknown = self._io.read_u2be()
                    y = self._io.read_u2be()
                    x = self._io.read_u2be()
                    str_len = self._io.read_u2be()
                    y_actual = y & 0x7fff
                    x_actual = x & 0x7fff
                    if unknown == 0 and y_actual < 2000 and x_actual < 1000 and str_len < 5000:
                        if scan_pos + 8 + str_len <= self._io.size():
                            chunk_header_pos = scan_pos
                            break
                self._io.seek(scan_start)

                # If we found a chunk header, use it directly
                if chunk_header_pos is not None:
                    if chunk_header_pos >= 1:
                        self._io.seek(chunk_header_pos - 1)
                        self.pre_read_chunk_count = self._io.read_u1()
                        if self.pre_read_chunk_count == 0 and chunk_header_pos >= 2:
                            self._io.seek(chunk_header_pos - 2)
                            self.pre_read_chunk_count = self._io.read_u2be()
                        self._io.seek(chunk_header_pos)
                    else:
                        self._io.seek(chunk_header_pos)
                    self.text = ""
                    self.length = 0
                    return

                self.length = self.length_or_zero
                self.text = (self._io.read_bytes(self.length)).decode(u"mac_roman")

                # Check if there are additional entries (Inside Mac style)
                # or just a terminator followed by chunk_count (MacTech style)
                self.additional_entries = []
                while True:
                    next_byte = self._io.read_u1()
                    if next_byte == 0xff:
                        # 0xFF = terminator, chunk_count follows
                        break
                    if next_byte == 0x00:
                        # Could be: (1) 0x00 terminator with chunk_count following
                        #           (2) 0x00 XX entry, or (3) 0x00 FF terminator
                        saved_pos = self._io.pos()

                        # First check for 0x00 0xFF terminator
                        low_byte = self._io.read_u1()
                        if low_byte == 0xff:
                            # 00 FF = terminator
                            break

                        # MacTech style: 0x00 is just a terminator, next 2 bytes are chunk_count
                        # Check if the 2 bytes starting at saved_pos look like chunk_count
                        # and the 8 bytes after that look like a valid chunk header
                        if self._io.pos() + 7 <= self._io.size():
                            # Re-read as chunk_count (2 bytes at saved_pos)
                            self._io.seek(saved_pos)
                            potential_count = self._io.read_u2be()
                            if 0 < potential_count < 5000:
                                # Read potential first chunk header
                                unknown = self._io.read_u2be()
                                y = self._io.read_u2be()
                                x = self._io.read_u2be()
                                # Mask off high bit (0x8000) which can be set for formatting
                                y_actual = y & 0x7fff
                                x_actual = x & 0x7fff
                                if y_actual < 2000 and x_actual < 1000:
                                    # This looks like valid chunk data - 0x00 was terminator
                                    # Seek back to chunk_count position
                                    self._io.seek(saved_pos)
                                    break

                        # Not MacTech style, check other patterns
                        self._io.seek(saved_pos)
                        low_byte = self._io.read_u1()

                        # Check if this is 00 XX pattern where XX is chunk_count high byte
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
                            # Double zero: 00 00 XX - check if XX is chunk_count
                            if self._io.pos() + 7 <= self._io.size():
                                potential_count = self._io.read_u1()
                                if potential_count > 0 and potential_count < 250:
                                    unknown = self._io.read_u2be()
                                    y = self._io.read_u2be()
                                    x = self._io.read_u2be()
                                    y_actual = y & 0x7fff
                                    x_actual = x & 0x7fff
                                    if unknown == 0 and y_actual < 2000 and x_actual < 1000:
                                        # Valid chunk found - pre-read chunk_count
                                        self.pre_read_chunk_count = potential_count
                                        self._io.seek(self._io.pos() - 6)
                                        return
                                    self._io.seek(saved_pos + 1)
                                else:
                                    self._io.seek(saved_pos + 1)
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
