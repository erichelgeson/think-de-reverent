#!/usr/bin/env python3
"""Debug script to analyze failing pages in THINK Reference databases."""

import click
import sys
from machfs import Volume
from resources import pagedirectory, compressiontokens
import rez


def hexdump(data, offset=0, length=256):
    """Print a hex dump of data."""
    for i in range(0, min(len(data), length), 16):
        hex_part = ' '.join(f'{b:02x}' for b in data[i:i+16])
        ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in data[i:i+16])
        print(f'{offset+i:08x}  {hex_part:<48}  {ascii_part}')


def get_file_at_path(volume, path):
    """Navigate to a specific path in the volume."""
    segments = path.strip('/').split('/')
    node = volume
    for segment in segments:
        if segment and not segment.isspace():
            node = node[segment]
    return node


def analyze_page(page_data, page_index):
    """Analyze a single page's structure."""
    print(f"\n{'='*60}")
    print(f"Page {page_index} Analysis")
    print(f"{'='*60}")
    print(f"Total page size: {len(page_data)} bytes")

    if len(page_data) < 2:
        print("ERROR: Page too small")
        return

    marker = page_data[0:2]
    print(f"Page marker: {marker.hex()} ({'DR' if marker == b'DR' else 'UNEXPECTED'})")

    if marker != b'DR':
        print("ERROR: Invalid page marker")
        return

    offset = 2

    hyperlink_list_size = int.from_bytes(page_data[offset:offset+2], 'big')
    offset += 2
    this_page_index = int.from_bytes(page_data[offset:offset+2], 'big')
    offset += 2

    print(f"Hyperlink list size: {hyperlink_list_size}")
    print(f"This page hyperlink index: {this_page_index} (0x{this_page_index:04x})")

    hyperlinks = []
    for i in range(hyperlink_list_size):
        hl = int.from_bytes(page_data[offset:offset+2], 'big')
        hyperlinks.append(hl)
        offset += 2
    if hyperlinks:
        print(f"Hyperlinks: {hyperlinks[:10]}{'...' if len(hyperlinks) > 10 else ''}")

    print(f"\nTitle section starts at offset: 0x{offset:04x} ({offset})")

    format_byte = page_data[offset]
    second_byte = page_data[offset+1] if offset+1 < len(page_data) else 0

    print(f"Format byte: 0x{format_byte:02x}")
    print(f"Second byte: 0x{second_byte:02x}")

    print(f"\nHex dump from title start (offset 0x{offset:04x}):")
    hexdump(page_data[offset:], offset, 128)

    print(f"\nSearching for potential chunk_count patterns...")

    for search_offset in range(offset, min(offset + 512, len(page_data) - 10)):
        potential_count = int.from_bytes(page_data[search_offset:search_offset+2], 'big')
        if 1 <= potential_count <= 500:
            if search_offset + 8 < len(page_data):
                unknown = int.from_bytes(page_data[search_offset+2:search_offset+4], 'big')
                y = int.from_bytes(page_data[search_offset+4:search_offset+6], 'big')
                x = int.from_bytes(page_data[search_offset+6:search_offset+8], 'big')
                str_len = int.from_bytes(page_data[search_offset+8:search_offset+10], 'big')

                if y < 2000 and x < 1000 and str_len < 5000:
                    remaining = len(page_data) - search_offset - 2
                    estimated_chunks = remaining // 20
                    print(f"  Candidate at 0x{search_offset:04x}: count={potential_count}, "
                          f"chunk0: unknown=0x{unknown:04x}, y={y}, x={x}, strlen={str_len} "
                          f"(~{estimated_chunks} chunks could fit)")


def try_parse_page(page_data, page_index):
    """Try to parse the page and show where it fails."""
    import kaitaistruct
    import page as page_module

    print(f"\n--- Attempting to parse page {page_index} ---")
    try:
        p = page_module.Page(kaitaistruct.KaitaiStream(kaitaistruct.BytesIO(page_data)))
        print(f"SUCCESS: Parsed {len(p.chunk)} chunks")
        print(f"  Title: {p.title.text[:50] if hasattr(p.title, 'text') else 'N/A'}...")

        # Show chunk details
        for i, chunk in enumerate(p.chunk[:5]):
            print(f"  Chunk {i}: y={chunk.ycoord}, x={chunk.xcoord}, "
                  f"strlen={len(chunk.content.text)}, unknown=0x{chunk.unknown:04x}")
        if len(p.chunk) > 5:
            print(f"  ... and {len(p.chunk) - 5} more chunks")
    except Exception as e:
        print(f"FAILED: {e}")
        # Try to get more details
        import traceback
        traceback.print_exc()


@click.command()
@click.argument('iso', type=click.Path(exists=True))
@click.argument('db_path')
@click.argument('page_index', type=int)
@click.option('--all-pages', '-a', is_flag=True, help='Analyze all pages briefly')
@click.option('--parse', '-p', is_flag=True, help='Try to parse the page')
def debug(iso, db_path, page_index, all_pages, parse):
    """Debug a specific page in a THINK Reference database."""
    with open(iso, 'rb') as f:
        flat = f.read()
        volume = Volume()
        volume.read(flat)

    try:
        file_obj = get_file_at_path(volume, db_path)
    except KeyError:
        print(f"Error: Path not found: {db_path}")
        sys.exit(1)

    if not hasattr(file_obj, 'data'):
        print(f"Error: Path is not a file: {db_path}")
        sys.exit(1)

    print(f"Database: {db_path}")
    print(f"Data fork size: {len(file_obj.data)} bytes")
    print(f"Resource fork size: {len(file_obj.rsrc)} bytes")

    pagedir = pagedirectory.PageDirectory()
    page_offsets = pagedir.getFromByteArray(file_obj.rsrc)
    print(f"Total pages: {len(page_offsets)}")

    if all_pages:
        print("\nAll pages summary:")
        for idx, (start, end) in enumerate(page_offsets):
            size = end - start
            marker = file_obj.data[start:start+2]
            format_byte = file_obj.data[start+6] if start+6 < len(file_obj.data) else 0
            print(f"  Page {idx:4d}: offset {start:8d}-{end:8d} ({size:6d} bytes) "
                  f"marker={marker.hex()} format=0x{format_byte:02x}")
    else:
        if page_index >= len(page_offsets):
            print(f"Error: Page {page_index} out of range (max {len(page_offsets)-1})")
            sys.exit(1)

        start, end = page_offsets[page_index]
        page_data = file_obj.data[start:end]

        analyze_page(page_data, page_index)

        if parse:
            try_parse_page(page_data, page_index)


if __name__ == '__main__':
    debug()
