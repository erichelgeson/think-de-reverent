#!/usr/bin/env python3
import click
import os
import sys
from machfs import Volume, Folder, File
import book


def walk_volume(node, path=""):
    """Recursively walk an HFS volume, yielding (path, file) for each file."""
    for name, item in node.items():
        if name.isspace():
            continue
        item_path = os.path.join(path, name) if path else name
        if hasattr(item, 'data'):
            # It's a file
            yield (item_path, item)
        else:
            # It's a folder
            yield from walk_volume(item, item_path)


def find_databases(volume):
    """Find all THINK Reference databases in a volume, yielding (path, file, book)."""
    for file_path, file_obj in walk_volume(volume):
        try:
            b = book.Book(file_obj)
            yield (file_path, file_obj, b)
        except Exception:
            # Not a valid THINK Reference database, skip silently
            continue


def get_file_at_path(volume, path):
    """Navigate to a specific path in the volume."""
    segments = path.strip('/').split('/')
    node = volume
    for segment in segments:
        if segment and not segment.isspace():
            node = node[segment]
    return node


def export_database(b, file_path, output, debug=False):
    """Export a single database to the output directory."""
    db_name = os.path.basename(file_path)
    db_output_dir = os.path.join(output, db_name)
    os.makedirs(db_output_dir, exist_ok=True)

    print(f"Exporting: {file_path}")
    if debug:
        print(f"  Data fork size: {len(b.data)} bytes")
        print(f"  Page count: {len(b.pages)}, Offset entries: {len(b.pageOffsets)}")

    # Export index
    try:
        index_html = b.renderIndex("", static=True)
        with open(os.path.join(db_output_dir, 'index.html'), 'w') as f:
            f.write(index_html)
    except Exception as e:
        print(f"  Error exporting index: {e}", file=sys.stderr)

    # Export each page
    for page_index in range(len(b.pages)):
        try:
            page_html = b.renderPage(page_index, "", debug=debug)
            with open(os.path.join(db_output_dir, f'{page_index}.html'), 'w') as f:
                f.write(page_html)
        except Exception as e:
            # On error, print debug info for this page
            start, end = b.pageOffsets[page_index]
            print(f"  Error exporting page {page_index} (offset {start}-{end}, {end-start} bytes): {e}", file=sys.stderr)
            if debug:
                # Hex dump first 64 bytes of the page
                page_data = b.data[start:end]
                hex_preview = page_data[:64].hex(' ')
                print(f"    First 64 bytes: {hex_preview}", file=sys.stderr)


@click.command()
@click.argument('iso', type=click.Path(exists=True))
@click.option('--output', '-o', default='./output', help='Output directory')
@click.option('--list', '-l', 'list_only', is_flag=True, help='List all databases without exporting')
@click.option('--database', '-d', 'db_path', help='Path to specific database to export')
@click.option('--debug', is_flag=True, help='Show debug info for page offsets')
def dump(iso, output, list_only, db_path, debug):
    """Dump THINK Reference databases from an ISO to static HTML files."""
    with open(iso, 'rb') as f:
        flat = f.read()
        volume = Volume()
        volume.read(flat)

    if list_only:
        # List all databases
        print("THINK Reference databases found:")
        for file_path, file_obj, b in find_databases(volume):
            print(f"  {file_path} ({len(b.pages)} pages)")
        return

    if db_path:
        # Export specific database
        try:
            file_obj = get_file_at_path(volume, db_path)
            b = book.Book(file_obj)
        except KeyError:
            print(f"Error: Path not found: {db_path}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"Error: Not a valid THINK Reference database: {e}", file=sys.stderr)
            sys.exit(1)

        os.makedirs(output, exist_ok=True)
        export_database(b, db_path, output, debug=debug)
    else:
        # Export all databases
        os.makedirs(output, exist_ok=True)
        for file_path, file_obj, b in find_databases(volume):
            export_database(b, file_path, output, debug=debug)


if __name__ == '__main__':
    dump()
