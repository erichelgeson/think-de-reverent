#!/usr/bin/env python3
import click
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from machfs import Volume, Folder, File
import book
from resources.crossref import CrossRefIndex


def sanitize_filename(name):
    """Sanitize a filename/directory name for filesystem compatibility."""
    # Replace problematic characters
    replacements = {
        '®': '',
        '™': '',
        '/': '-',
        '\\': '-',
        ':': '-',
        '*': '',
        '?': '',
        '"': '',
        '<': '',
        '>': '',
        '|': '',
    }
    for old, new in replacements.items():
        name = name.replace(old, new)
    # Strip leading/trailing whitespace and dots
    name = name.strip(' .')
    return name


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
            db_name = os.path.basename(file_path)
            b = book.Book(file_obj, name=db_name)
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


def generate_root_index(databases, output_dir, crossref=None):
    """Generate a root index.html listing all exported databases with type-ahead search."""
    # Build cross-reference JSON data
    crossref_json = "[]"
    if crossref:
        crossref_data = []
        for name in sorted(crossref.get_all_names()):
            locations = crossref.lookup(name)
            if locations:
                db_name, page_idx = locations[0]
                crossref_data.append({
                    "name": name,
                    "db": db_name,
                    "page": page_idx
                })
        crossref_json = json.dumps(crossref_data)

    html = '''<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>THINK Reference Databases</title>
<style>
body {
    background-color: #555;
    margin: 0;
    padding: 20px;
}
.container {
    background-color: white;
    max-width: 700px;
    margin: 0 auto;
    padding: 20px 30px;
    font-family: Arial, sans-serif;
}
h1 {
    margin-top: 0;
    color: #333;
}
.search-box {
    margin-bottom: 20px;
    position: relative;
}
.search-box input {
    width: 100%;
    padding: 12px 15px;
    font-size: 16px;
    border: 2px solid #ddd;
    border-radius: 6px;
    box-sizing: border-box;
}
.search-box input:focus {
    outline: none;
    border-color: #0066cc;
}
.search-results {
    position: absolute;
    top: 100%;
    left: 0;
    right: 0;
    background: white;
    border: 1px solid #ddd;
    border-top: none;
    border-radius: 0 0 6px 6px;
    max-height: 400px;
    overflow-y: auto;
    z-index: 100;
    box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    display: none;
}
.search-results.visible {
    display: block;
}
.search-result {
    padding: 10px 15px;
    cursor: pointer;
    border-bottom: 1px solid #eee;
}
.search-result:last-child {
    border-bottom: none;
}
.search-result:hover, .search-result.selected {
    background-color: #f0f7ff;
}
.search-result .name {
    color: #0066cc;
    font-weight: 500;
}
.search-result .location {
    color: #666;
    font-size: 12px;
    margin-top: 2px;
}
.search-result .highlight {
    background-color: #fff3cd;
    font-weight: bold;
}
h2 {
    color: #333;
    margin-top: 30px;
    padding-top: 20px;
    border-top: 1px solid #eee;
}
ul.directory {
    list-style: none;
    padding: 0;
    margin: 0;
}
ul.directory li {
    padding: 10px 0;
    border-bottom: 1px solid #eee;
}
ul.directory li:last-child {
    border-bottom: none;
}
ul.directory a {
    color: #0066cc;
    text-decoration: none;
    font-size: 16px;
}
ul.directory a:hover {
    text-decoration: underline;
}
.page-count {
    color: #666;
    font-size: 14px;
    margin-left: 10px;
}
.stats {
    margin-top: 30px;
    padding-top: 20px;
    border-top: 1px solid #ddd;
    color: #666;
    font-size: 14px;
    text-align: center;
}
</style>
</head>
<body>
<div class="container">
<h1>THINK Reference Databases</h1>

<div class="search-box">
    <input type="text" id="search-input" placeholder="Search for functions, types, managers, traps..." autocomplete="off">
    <div class="search-results" id="search-results"></div>
</div>

<h2>Databases</h2>
<ul class="directory">
'''
    for db_name, page_count in sorted(databases):
        html += f'<li><a href="{db_name}/index.html">{db_name}</a><span class="page-count">({page_count} pages)</span></li>\n'

    # Calculate totals
    total_pages = sum(page_count for _, page_count in databases)
    total_xrefs = len(crossref.get_all_names()) if crossref else 0

    html += f'''</ul>

<div class="stats">
    <p><strong>{len(databases)}</strong> databases &bull; <strong>{total_pages:,}</strong> pages &bull; <strong>{total_xrefs:,}</strong> cross-references</p>
</div>
</div>

<script>
const crossrefData = {crossref_json};

const searchInput = document.getElementById('search-input');
const searchResults = document.getElementById('search-results');
let selectedIndex = -1;
let currentResults = [];

function escapeHtml(text) {{
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}}

function highlightMatch(text, query) {{
    if (!query) return escapeHtml(text);
    const escaped = escapeHtml(text);
    const regex = new RegExp('(' + query.replace(/[.*+?^${{}}()|[\\]\\\\]/g, '\\\\$&') + ')', 'gi');
    return escaped.replace(regex, '<span class="highlight">$1</span>');
}}

function search(query) {{
    if (!query || query.length < 2) {{
        searchResults.classList.remove('visible');
        currentResults = [];
        return;
    }}

    const lowerQuery = query.toLowerCase();
    currentResults = crossrefData.filter(item =>
        item.name.toLowerCase().includes(lowerQuery)
    ).slice(0, 50);

    // Sort: exact matches first, then starts-with, then contains
    currentResults.sort((a, b) => {{
        const aLower = a.name.toLowerCase();
        const bLower = b.name.toLowerCase();
        const aExact = aLower === lowerQuery;
        const bExact = bLower === lowerQuery;
        const aStarts = aLower.startsWith(lowerQuery);
        const bStarts = bLower.startsWith(lowerQuery);

        if (aExact && !bExact) return -1;
        if (bExact && !aExact) return 1;
        if (aStarts && !bStarts) return -1;
        if (bStarts && !aStarts) return 1;
        return a.name.localeCompare(b.name);
    }});

    if (currentResults.length === 0) {{
        searchResults.innerHTML = '<div class="search-result"><span class="name">No results found</span></div>';
    }} else {{
        searchResults.innerHTML = currentResults.map((item, idx) => `
            <div class="search-result${{idx === selectedIndex ? ' selected' : ''}}" data-index="${{idx}}">
                <div class="name">${{highlightMatch(item.name, query)}}</div>
                <div class="location">${{escapeHtml(item.db)}}</div>
            </div>
        `).join('');
    }}

    searchResults.classList.add('visible');
    selectedIndex = -1;
}}

function navigateToResult(index) {{
    if (index >= 0 && index < currentResults.length) {{
        const item = currentResults[index];
        window.location.href = encodeURIComponent(item.db) + '/' + item.page + '.html';
    }}
}}

function updateSelection() {{
    const items = searchResults.querySelectorAll('.search-result');
    items.forEach((item, idx) => {{
        item.classList.toggle('selected', idx === selectedIndex);
    }});
    if (selectedIndex >= 0 && items[selectedIndex]) {{
        items[selectedIndex].scrollIntoView({{ block: 'nearest' }});
    }}
}}

searchInput.addEventListener('input', (e) => {{
    search(e.target.value);
}});

searchInput.addEventListener('keydown', (e) => {{
    if (e.key === 'ArrowDown') {{
        e.preventDefault();
        if (selectedIndex < currentResults.length - 1) {{
            selectedIndex++;
            updateSelection();
        }}
    }} else if (e.key === 'ArrowUp') {{
        e.preventDefault();
        if (selectedIndex > 0) {{
            selectedIndex--;
            updateSelection();
        }}
    }} else if (e.key === 'Enter') {{
        e.preventDefault();
        if (selectedIndex >= 0) {{
            navigateToResult(selectedIndex);
        }} else if (currentResults.length > 0) {{
            navigateToResult(0);
        }}
    }} else if (e.key === 'Escape') {{
        searchResults.classList.remove('visible');
        selectedIndex = -1;
    }}
}});

searchResults.addEventListener('click', (e) => {{
    const result = e.target.closest('.search-result');
    if (result && result.dataset.index !== undefined) {{
        navigateToResult(parseInt(result.dataset.index));
    }}
}});

document.addEventListener('click', (e) => {{
    if (!e.target.closest('.search-box')) {{
        searchResults.classList.remove('visible');
    }}
}});

searchInput.addEventListener('focus', () => {{
    if (searchInput.value.length >= 2) {{
        search(searchInput.value);
    }}
}});
</script>
</body>
</html>'''

    with open(os.path.join(output_dir, 'index.html'), 'w') as f:
        f.write(html)


def generate_root_index_markdown(databases, output_dir, crossref=None):
    """Generate a root index.md listing all exported databases."""
    md_lines = [
        "# THINK Reference Databases",
        "",
        "## Databases",
        ""
    ]

    for db_name, page_count in sorted(databases):
        md_lines.append(f"- [{db_name}]({db_name}/index.md) ({page_count} pages)")

    # Calculate totals
    total_pages = sum(page_count for _, page_count in databases)
    total_xrefs = len(crossref.get_all_names()) if crossref else 0

    md_lines.append("")
    md_lines.append("---")
    md_lines.append("")
    md_lines.append(f"**{len(databases)}** databases | **{total_pages:,}** pages | **{total_xrefs:,}** cross-references")

    with open(os.path.join(output_dir, 'index.md'), 'w') as f:
        f.write('\n'.join(md_lines))


def export_database_worker(args):
    """Worker function to export a single database in a separate process."""
    file_path, data_fork, rsrc_fork, output, debug, crossref_data, output_format = args
    db_name = sanitize_filename(os.path.basename(file_path))

    # Recreate a file-like object for Book
    class FakeFile:
        def __init__(self, data, rsrc):
            self.data = data
            self.rsrc = rsrc

    file_obj = FakeFile(data_fork, rsrc_fork)

    # Recreate crossref index from serialized data
    crossref = None
    if crossref_data:
        crossref = CrossRefIndex.from_dict(crossref_data)

    try:
        b = book.Book(file_obj, name=db_name)
        # Build backlinks for this database
        backlinks = build_backlinks(b)
        result = export_database(b, file_path, output, debug=debug, crossref=crossref, backlinks=backlinks, output_format=output_format)
        return (result, None)
    except Exception as e:
        return (None, f"{file_path}: {e}")


def build_backlinks(b):
    """Build a reverse index of all hyperlinks in a database.

    Returns: dict mapping target_page_index -> [(source_page_index, source_title), ...]
    """
    import kaitaistruct
    import page as page_module
    from io import BytesIO

    backlinks = {}

    for source_idx in range(len(b.pages)):
        try:
            start, end = b.pageOffsets[source_idx]
            pageData = b.data[start:end]
            p = page_module.Page(kaitaistruct.KaitaiStream(BytesIO(pageData)))

            source_title = b.pages[source_idx] if source_idx < len(b.pages) else f"Page {source_idx}"

            # Get hyperlinks from this page
            if hasattr(p, 'hyperlink_list'):
                for target_idx in p.hyperlink_list:
                    if target_idx not in backlinks:
                        backlinks[target_idx] = []
                    # Avoid duplicates
                    entry = (source_idx, source_title)
                    if entry not in backlinks[target_idx]:
                        backlinks[target_idx].append(entry)
        except Exception:
            pass

    return backlinks


def export_database(b, file_path, output, debug=False, crossref=None, backlinks=None, output_format='html'):
    """Export a single database to the output directory. Returns (db_name, page_count)."""
    db_name = sanitize_filename(os.path.basename(file_path))
    db_output_dir = os.path.join(output, db_name)
    ext = '.md' if output_format == 'md' else '.html'

    try:
        os.makedirs(db_output_dir, exist_ok=True)
    except OSError as e:
        print(f"  Error creating directory {db_output_dir}: {e}", file=sys.stderr)
        return (db_name, 0)

    print(f"Exporting: {file_path} ({len(b.pages)} pages) [{output_format}]")
    if debug:
        print(f"  Data fork size: {len(b.data)} bytes")
        print(f"  Page count: {len(b.pages)}, Offset entries: {len(b.pageOffsets)}")

    # Export index
    try:
        if output_format == 'md':
            index_content = b.renderIndexMarkdown("")
        else:
            index_content = b.renderIndex("", static=True)
        with open(os.path.join(db_output_dir, f'index{ext}'), 'w') as f:
            f.write(index_content)
    except Exception as e:
        print(f"  Error exporting index: {e}", file=sys.stderr)

    # Export each page
    for page_index in range(len(b.pages)):
        try:
            # Get backlinks for this page
            page_backlinks = backlinks.get(page_index, []) if backlinks else []
            if output_format == 'md':
                page_content = b.renderPageMarkdown(page_index, "", debug=debug, crossref=crossref, backlinks=page_backlinks)
            else:
                page_content = b.renderPage(page_index, "", debug=debug, static=True, crossref=crossref, backlinks=page_backlinks)
            if page_content is None:
                # Skip pages with empty titles (graphical index pages)
                continue
            with open(os.path.join(db_output_dir, f'{page_index}{ext}'), 'w') as f:
                f.write(page_content)
        except Exception as e:
            start, end = b.pageOffsets[page_index]
            print(f"  Error exporting page {page_index} (offset {start}-{end}, {end-start} bytes): {e}", file=sys.stderr)
            if debug:
                page_data = b.data[start:end]
                hex_preview = page_data[:64].hex(' ')
                print(f"    First 64 bytes: {hex_preview}", file=sys.stderr)

    return (db_name, len(b.pages))


@click.command()
@click.argument('iso', type=click.Path(exists=True))
@click.option('--output', '-o', default='./output', help='Output directory')
@click.option('--format', '-f', 'output_format', type=click.Choice(['html', 'md']),
              default='html', help='Output format (html or md)')
@click.option('--list', '-l', 'list_only', is_flag=True, help='List all databases without exporting')
@click.option('--database', '-d', 'db_path', help='Path to specific database to export')
@click.option('--debug', is_flag=True, help='Show debug info for page offsets')
@click.option('--no-crossref', is_flag=True, help='Disable cross-database linking')
@click.option('--workers', '-w', default=8, help='Number of parallel workers for database export')
def dump(iso, output, output_format, list_only, db_path, debug, no_crossref, workers):
    """Dump THINK Reference databases from an ISO to static HTML or Markdown files."""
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

    # Build cross-reference index
    crossref = None
    crossref_json = None
    if not no_crossref:
        print("Building cross-database reference index...")
        crossref = CrossRefIndex()
        crossref.build_from_volume(volume)
        print(f"  Indexed {len(crossref.get_all_names())} cross-reference entries")

        # Build JSON for search functionality and write to file
        crossref_list = []
        for name in sorted(crossref.get_all_names()):
            locations = crossref.lookup(name)
            if locations:
                db_name, page_idx = locations[0]
                crossref_list.append({
                    "name": name,
                    "db": sanitize_filename(db_name),
                    "page": page_idx
                })
        os.makedirs(output, exist_ok=True)
        with open(os.path.join(output, 'crossref.json'), 'w') as f:
            json.dump(crossref_list, f)

    exported_databases = []

    if db_path:
        # Export specific database
        db_name = os.path.basename(db_path)
        try:
            file_obj = get_file_at_path(volume, db_path)
            b = book.Book(file_obj, name=db_name)
        except KeyError:
            print(f"Error: Path not found: {db_path}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"Error: Not a valid THINK Reference database: {e}", file=sys.stderr)
            sys.exit(1)

        os.makedirs(output, exist_ok=True)
        backlinks = build_backlinks(b)
        db_info = export_database(b, db_path, output, debug=debug, crossref=crossref, backlinks=backlinks, output_format=output_format)
        exported_databases.append(db_info)
    else:
        # Export all databases in parallel
        os.makedirs(output, exist_ok=True)

        # Serialize crossref for worker processes
        crossref_data = crossref.to_dict() if crossref else None

        # Collect all database info for parallel processing
        db_work_items = []
        for file_path, file_obj, b in find_databases(volume):
            # Pass raw fork data - these are bytes and picklable
            db_work_items.append((
                file_path,
                file_obj.data,
                file_obj.rsrc,
                output,
                debug,
                crossref_data,
                output_format
            ))

        print(f"Exporting {len(db_work_items)} databases with {workers} workers...")

        with ProcessPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(export_database_worker, item) for item in db_work_items]
            for future in as_completed(futures):
                result, error = future.result()
                if error:
                    print(f"  Error: {error}", file=sys.stderr)
                elif result:
                    exported_databases.append(result)

    # Generate root index
    if exported_databases:
        if output_format == 'md':
            generate_root_index_markdown(exported_databases, output, crossref=crossref)
            print(f"\nGenerated index.md with {len(exported_databases)} database(s)")
        else:
            generate_root_index(exported_databases, output, crossref=crossref)
            print(f"\nGenerated index.html with {len(exported_databases)} database(s)")


if __name__ == '__main__':
    dump()
