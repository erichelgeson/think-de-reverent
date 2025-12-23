#!/usr/bin/env python3
"""Debug parser to trace page structure byte-by-byte."""
import click
import struct
from machfs import Volume

def hexdump(data, start=0, length=32):
    """Return hex dump of data."""
    chunk = data[start:start+length]
    hex_str = chunk.hex(' ')
    ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
    return f"{hex_str}  |{ascii_str}|"

def parse_page_debug(data, verbose=False):
    """Parse page structure with verbose output."""
    pos = 0

    # Page marker
    marker = data[pos:pos+2]
    print(f"[{pos:4d}] Page marker: {marker.hex()} = {marker.decode('ascii', errors='replace')!r}")
    pos += 2

    # Hyperlink list size
    hyperlink_list_size = struct.unpack('>H', data[pos:pos+2])[0]
    print(f"[{pos:4d}] hyperlink_list_size: {data[pos:pos+2].hex()} = {hyperlink_list_size}")
    pos += 2

    # This page hyperlink index
    this_page_idx = struct.unpack('>H', data[pos:pos+2])[0]
    print(f"[{pos:4d}] this_page_hyperlink_index: {data[pos:pos+2].hex()} = {this_page_idx}")
    pos += 2

    # Hyperlink list
    print(f"[{pos:4d}] hyperlink_list ({hyperlink_list_size} entries):")
    for i in range(hyperlink_list_size):
        val = struct.unpack('>H', data[pos:pos+2])[0]
        print(f"        [{i}] {data[pos:pos+2].hex()} = {val}")
        pos += 2

    # Title - handle all formats
    print(f"\n[{pos:4d}] Title bytes: {hexdump(data, pos, 48)}")
    format_byte = data[pos]
    length_or_zero = data[pos + 1]

    if format_byte == 1:
        # Format 0x01
        extended_style = data[pos + 2]
        extended_length = data[pos + 3]
        title_text = data[pos + 4:pos + 4 + extended_length].decode('mac_roman', errors='replace')
        print(f"[{pos:4d}] FORMAT 0x01: style={extended_style:#x}, len1={extended_length}, title1={title_text!r}")
        pos += 4 + extended_length
        second_length = data[pos]
        second_text = data[pos + 1:pos + 1 + second_length].decode('mac_roman', errors='replace')
        print(f"[{pos:4d}]   len2={second_length}, title2={second_text!r}")
        pos += 1 + second_length
    elif 3 <= format_byte <= 31:
        # Format 0x03-0x1F: Inside Mac index pages
        # format_byte = number of linked entries
        # length_or_zero = high byte of first entry's index
        num_entries = format_byte
        print(f"[{pos:4d}] FORMAT 0x{format_byte:02x}: {num_entries} linked entries (Inside Mac index)")
        pos += 2  # Skip format_byte and length_or_zero

        # Read linked entries
        for i in range(num_entries):
            if i == 0:
                # First entry: length_or_zero was high byte
                entry_index = (length_or_zero << 8) | data[pos]
                pos += 1
            else:
                entry_index = struct.unpack('>H', data[pos:pos+2])[0]
                pos += 2
            entry_len = data[pos]
            pos += 1
            entry_text = data[pos:pos+entry_len].decode('mac_roman', errors='replace')
            pos += entry_len
            print(f"        Entry {i}: index={entry_index}, len={entry_len}, text={entry_text!r}")

        # Read additional unlinked entries until chunk_count
        print(f"[{pos:4d}] Looking for chunk_count (additional unlinked entries)...")
        additional = 0
        while True:
            saved_pos = pos
            if pos + 8 > len(data):
                print(f"[{pos:4d}] Not enough data for heuristic check")
                break
            maybe_count = struct.unpack('>H', data[pos:pos+2])[0]
            # Check if this looks like chunk_count followed by valid chunk header
            if maybe_count < 1000:
                unknown = struct.unpack('>H', data[pos+2:pos+4])[0]
                y = struct.unpack('>H', data[pos+4:pos+6])[0]
                x = struct.unpack('>H', data[pos+6:pos+8])[0]
                if y < 2000 and x < 1000:
                    print(f"[{pos:4d}] Found chunk_count candidate: {maybe_count}, next chunk: unknown={unknown:#x}, y={y}, x={x}")
                    break
            # Not chunk_count, read as entry
            entry_len = data[pos]
            pos += 1
            if entry_len == 0:
                continue
            if pos + entry_len > len(data):
                print(f"[{pos-1:4d}] Entry len {entry_len} exceeds data, reverting")
                pos = saved_pos
                break
            entry_text = data[pos:pos+entry_len].decode('mac_roman', errors='replace')
            pos += entry_len
            print(f"[{saved_pos:4d}]   Unlinked entry: len={entry_len}, text={entry_text!r}")
            additional += 1
            if additional > 50:
                break

        print(f"[{pos:4d}] Total additional entries: {additional}")
    elif format_byte == 2 and length_or_zero != 0:
        # Format 0x02 Inside Mac variant: 2 index entries
        print(f"[{pos:4d}] FORMAT 0x02 Inside Mac variant: 2 linked entries")
        pos += 2  # Skip format_byte and length_or_zero

        for i in range(2):
            if i == 0:
                entry_index = (length_or_zero << 8) | data[pos]
                pos += 1
            else:
                entry_index = struct.unpack('>H', data[pos:pos+2])[0]
                pos += 2
            entry_len = data[pos]
            pos += 1
            entry_text = data[pos:pos+entry_len].decode('mac_roman', errors='replace')
            pos += entry_len
            print(f"        Entry {i}: index={entry_index}, len={entry_len}, text={entry_text!r}")

        # Look for chunk_count
        print(f"[{pos:4d}] Looking for chunk_count...")
        additional = 0
        while True:
            saved_pos = pos
            if pos + 8 > len(data):
                break
            maybe_count = struct.unpack('>H', data[pos:pos+2])[0]
            if maybe_count < 1000:
                unknown = struct.unpack('>H', data[pos+2:pos+4])[0]
                y = struct.unpack('>H', data[pos+4:pos+6])[0]
                x = struct.unpack('>H', data[pos+6:pos+8])[0]
                if y < 2000 and x < 1000:
                    print(f"[{pos:4d}] Found chunk_count candidate: {maybe_count}")
                    break
            entry_len = data[pos]
            pos += 1
            if entry_len == 0:
                continue
            if pos + entry_len > len(data):
                pos = saved_pos
                break
            entry_text = data[pos:pos+entry_len].decode('mac_roman', errors='replace')
            pos += entry_len
            print(f"[{saved_pos:4d}]   Unlinked entry: len={entry_len}, text={entry_text!r}")
            additional += 1
            if additional > 50:
                break
    elif format_byte == 2:
        # Format 0x02: total_size byte, then multiple titles with style markers
        # total_size is offset from its position (pos+2) to chunk_count
        total_size_pos = pos + 2
        total_size = data[total_size_pos]
        chunk_count_pos = total_size_pos + total_size
        extended_length = data[pos + 3]
        title_text = data[pos + 4:pos + 4 + extended_length].decode('mac_roman', errors='replace')
        print(f"[{pos:4d}] FORMAT 0x02: total_size={total_size}, chunk_count_pos={chunk_count_pos}, len1={extended_length}, title1={title_text!r}")
        pos = pos + 4 + extended_length

        # Read additional titles until end marker or run out of space
        additional_titles = []
        while pos < chunk_count_pos:
            next_byte = data[pos]

            if next_byte == 0x00:
                # Could be: 00 FF (end), 00 XX (style marker)
                following = data[pos + 1]
                if following == 0xff:
                    print(f"[{pos:4d}]   end marker (00 ff)")
                    pos += 2
                    break
                # Style marker - skip and continue
                print(f"[{pos:4d}]   style marker (00 {following:02x})")
                pos += 2
                continue
            elif next_byte == 0xff:
                # Check for FFFF delimiter
                following = data[pos + 1]
                if following == 0xff:
                    print(f"[{pos:4d}]   delimiter (ff ff)")
                    pos += 2
                    continue
                # Unexpected - treat following as title length
                title_len = following
                if title_len == 0:
                    break
                title_text = data[pos + 2:pos + 2 + title_len].decode('mac_roman', errors='replace')
                print(f"[{pos:4d}]   len={title_len}, title={title_text!r}")
                pos += 2 + title_len
                additional_titles.append(title_text)
            else:
                # next_byte is the title length
                title_len = next_byte
                title_text = data[pos + 1:pos + 1 + title_len].decode('mac_roman', errors='replace')
                print(f"[{pos:4d}]   len={title_len}, title={title_text!r}")
                pos += 1 + title_len
                additional_titles.append(title_text)

        # Skip remaining padding to reach chunk_count_pos
        remaining = chunk_count_pos - pos
        if remaining > 0:
            print(f"[{pos:4d}]   skipping {remaining} padding bytes")
            pos += remaining
        # No additional padding for format 0x02 - already aligned
    else:
        # Format 0x00
        title_length = length_or_zero
        title_text = data[pos + 2:pos + 2 + title_length].decode('mac_roman', errors='replace')
        print(f"[{pos:4d}] FORMAT 0x00: length={title_length}, title={title_text!r}")
        pos += 2 + title_length

        # Padding only for format 0x00 (format 0x01 and 0x02 handle their own alignment)
        if pos % 2 == 1:
            pos += 1
            print(f"        (padded to {pos})")

    # Chunk count
    chunk_count = struct.unpack('>H', data[pos:pos+2])[0]
    print(f"\n[{pos:4d}] chunk_count: {data[pos:pos+2].hex()} = {chunk_count}")
    pos += 2

    if chunk_count == 255:
        chunk_count2 = struct.unpack('>H', data[pos:pos+2])[0]
        print(f"[{pos:4d}] chunk_count2: {data[pos:pos+2].hex()} = {chunk_count2}")
        pos += 2
        chunk_count = chunk_count2

    print(f"\n[{pos:4d}] Starting {chunk_count} chunks...")

    # Parse chunks
    for i in range(min(chunk_count, 10)):  # Limit to first 10 for debugging
        if pos + 8 > len(data):
            print(f"[{pos:4d}] ERROR: Not enough data for chunk {i} header")
            break

        unknown = struct.unpack('>H', data[pos:pos+2])[0]
        ycoord = struct.unpack('>H', data[pos+2:pos+4])[0]
        xcoord = struct.unpack('>H', data[pos+4:pos+6])[0]
        content_len = struct.unpack('>H', data[pos+6:pos+8])[0]

        if verbose or i < 3:
            print(f"[{pos:4d}] Chunk {i}: unknown={unknown:#x}, y={ycoord}, x={xcoord}, content_len={content_len}")

        if pos + 8 + content_len > len(data):
            print(f"        ERROR: content_len={content_len} exceeds available data ({len(data) - pos - 8} bytes left)")
            print(f"        Bytes at chunk start: {hexdump(data, pos, 16)}")
            break

        pos += 8 + content_len
        # Padding
        if pos % 2 == 1:
            pos += 1

    print(f"\n[{pos:4d}] Stopped parsing (position {pos} of {len(data)} bytes)")


@click.command()
@click.argument('iso', type=click.Path(exists=True))
@click.argument('db_path')
@click.argument('page_index', type=int)
@click.option('--verbose', '-v', is_flag=True, help='Show all chunks')
def debug_page(iso, db_path, page_index, verbose):
    """Debug parse a specific page from a database."""
    with open(iso, 'rb') as f:
        flat = f.read()
        volume = Volume()
        volume.read(flat)

    # Navigate to database
    segments = db_path.strip('/').split('/')
    node = volume
    for segment in segments:
        if segment and not segment.isspace():
            node = node[segment]

    # Get page offsets from resource fork
    import book
    b = book.Book(node)

    start, end = b.pageOffsets[page_index]
    print(f"Page {page_index}: offset {start}-{end} ({end-start} bytes)")
    print(f"Data fork size: {len(b.data)} bytes")
    print()

    page_data = b.data[start:end]
    parse_page_debug(page_data, verbose)


if __name__ == '__main__':
    debug_page()
