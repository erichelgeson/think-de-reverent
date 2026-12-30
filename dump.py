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
    """Recursively walk an HFS volume, yielding (path, name, file) for each file.

    Note: HFS filenames can contain '/' characters, so we yield the actual
    filename separately rather than using os.path.basename on the path.
    """
    for name, item in node.items():
        if name.isspace():
            continue
        # Use ':' as path separator to avoid confusion with '/' in HFS names
        item_path = f"{path}:{name}" if path else name
        if hasattr(item, 'data'):
            # It's a file - yield path, actual HFS name, and file object
            yield (item_path, name, item)
        else:
            # It's a folder
            yield from walk_volume(item, item_path)


def find_databases(volume):
    """Find all THINK Reference databases in a volume, yielding (path, name, file, book)."""
    for file_path, db_name, file_obj in walk_volume(volume):
        try:
            b = book.Book(file_obj, name=db_name)
            yield (file_path, db_name, file_obj, b)
        except Exception:
            # Not a valid THINK Reference database, skip silently
            continue


def get_file_at_path(volume, path):
    """Navigate to a specific path in the volume.

    Path can use either '/' or ':' as separator. Since HFS filenames can contain
    '/', it's recommended to use ':' (Mac-style) for paths with such names.
    """
    # Support both '/' and ':' as separators
    if ':' in path:
        segments = path.strip(':').split(':')
    else:
        segments = path.strip('/').split('/')
    node = volume
    for segment in segments:
        if segment and not segment.isspace():
            node = node[segment]
    return node, segment  # Return both the file and its actual name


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

    # Copy assets (logo and copyright image)
    assets_dir = os.path.join(os.path.dirname(__file__), 'viewer_picts')
    if os.path.exists(assets_dir):
        import shutil
        import subprocess

        # Generate animated GIF if it doesn't exist
        gif_path = os.path.join(assets_dir, 'think_ref_animated.gif')
        animate_script = os.path.join(os.path.dirname(__file__), 'animate.sh')
        if not os.path.exists(gif_path) and os.path.exists(animate_script):
            print("Generating animated logo...")
            subprocess.run(['bash', animate_script], cwd=os.path.dirname(__file__))

        for asset in ['think_ref_animated.gif', 'pict_2.png']:
            src = os.path.join(assets_dir, asset)
            dst = os.path.join(output_dir, asset)
            if os.path.exists(src):
                shutil.copy(src, dst)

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
.search-row {
    display: flex;
    align-items: flex-start;
    gap: 15px;
    margin-bottom: 20px;
}
.logo-link {
    flex-shrink: 0;
    cursor: pointer;
}
.logo-link img {
    display: block;
    width: 48px;
    height: 65px;
    border: 1px solid #ccc;
    border-radius: 4px;
}
.logo-link:hover img {
    border-color: #0066cc;
}
.search-box {
    flex-grow: 1;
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
.about {
    margin: 20px 0;
    padding: 15px 20px;
    background-color: #f8f9fa;
    border-radius: 6px;
    color: #444;
    line-height: 1.6;
}
.about p {
    margin: 0 0 10px 0;
}
.about p:last-child {
    margin-bottom: 0;
}
h2:first-of-type {
    margin-top: 20px;
    border-top: none;
    padding-top: 0;
}
/* Modal styles */
.modal {
    display: none;
    position: fixed;
    z-index: 1000;
    left: 0;
    top: 0;
    width: 100%;
    height: 100%;
    background-color: rgba(0,0,0,0.7);
}
.modal.visible {
    display: flex;
    align-items: center;
    justify-content: center;
}
.modal-content {
    background: white;
    padding: 20px;
    border-radius: 8px;
    max-width: 90%;
    max-height: 90%;
    position: relative;
}
.modal-content img {
    display: block;
    max-width: 100%;
    height: auto;
}
.modal-close {
    position: absolute;
    top: -10px;
    right: -10px;
    width: 30px;
    height: 30px;
    background: #333;
    color: white;
    border: none;
    border-radius: 50%;
    cursor: pointer;
    font-size: 18px;
    line-height: 30px;
    text-align: center;
}
.modal-close:hover {
    background: #000;
}
</style>
</head>
<body>
<div class="container">
<h1>THINK Reference Databases</h1>

<div class="search-row">
    <a class="logo-link" id="logo-link" title="About THINK Reference">
        <img src="think_ref_animated.gif" alt="THINK Reference">
    </a>
    <div class="search-box">
        <input type="text" id="search-input" placeholder="Search for functions, types, managers, traps..." autocomplete="off">
        <div class="search-results" id="search-results"></div>
    </div>
</div>

<div class="about">
    <p>This is a web-based viewer for <strong>THINK Reference</strong> databases from classic Macintosh.
    THINK Reference was a hyperlinked documentation system published by Symantec in the early 1990s,
    providing developers with searchable access to Inside Macintosh, MacTech Magazine archives,
    and Apple's develop journal.</p>
    <p>Use the search box above to find functions, data types, traps, and managers across all databases.
    Or browse the databases below.</p>
</div>

<!-- Copyright Modal -->
<div class="modal" id="copyright-modal">
    <div class="modal-content">
        <button class="modal-close" id="modal-close">&times;</button>
        <img src="pict_2.png" alt="THINK Reference Copyright">
    </div>
</div>

'''

    # Group databases: Inside Mac first, then others
    inside_mac = [(name, count) for name, count in databases if name.startswith('Inside Mac')]
    other_dbs = [(name, count) for name, count in databases if not name.startswith('Inside Mac')]

    html += '<h2>Inside Macintosh</h2>\n<ul class="directory">\n'
    for db_name, page_count in sorted(inside_mac):
        html += f'<li><a href="{db_name}/index.html">{db_name}</a><span class="page-count">({page_count} pages)</span></li>\n'
    html += '</ul>\n'

    html += '<h2>Other Databases</h2>\n<ul class="directory">\n'
    for db_name, page_count in sorted(other_dbs):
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

// Modal handling for copyright info
const logoLink = document.getElementById('logo-link');
const copyrightModal = document.getElementById('copyright-modal');
const modalClose = document.getElementById('modal-close');

logoLink.addEventListener('click', (e) => {{
    e.preventDefault();
    copyrightModal.classList.add('visible');
}});

modalClose.addEventListener('click', () => {{
    copyrightModal.classList.remove('visible');
}});

copyrightModal.addEventListener('click', (e) => {{
    if (e.target === copyrightModal) {{
        copyrightModal.classList.remove('visible');
    }}
}});

document.addEventListener('keydown', (e) => {{
    if (e.key === 'Escape' && copyrightModal.classList.contains('visible')) {{
        copyrightModal.classList.remove('visible');
    }}
}});
</script>
</body>
</html>'''

    with open(os.path.join(output_dir, 'index.html'), 'w', encoding='utf-8') as f:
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

    with open(os.path.join(output_dir, 'index.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(md_lines))


def export_database_worker(args):
    """Worker function to export a single database in a separate process."""
    file_path, db_name, data_fork, rsrc_fork, output, debug, crossref_data, cross_backlinks_data, output_format = args
    # Sanitize the actual HFS name (not extracted from path, since '/' in names breaks os.path.basename)
    safe_db_name = sanitize_filename(db_name)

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

    # Deserialize cross-database backlinks
    cross_backlinks = None
    if cross_backlinks_data:
        cross_backlinks = CrossRefIndex.cross_backlinks_from_dict(cross_backlinks_data)

    try:
        b = book.Book(file_obj, name=db_name)
        # Build intra-database backlinks
        backlinks = build_backlinks(b)
        result = export_database(b, db_name, output, debug=debug, crossref=crossref,
                                 backlinks=backlinks, cross_backlinks=cross_backlinks,
                                 output_format=output_format)
        return (result, None)
    except Exception as e:
        return (None, f"{db_name}: {e}")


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
                    if target_idx == 0xFFFF:
                        continue
                    if target_idx not in backlinks:
                        backlinks[target_idx] = []
                    # Avoid duplicates
                    entry = (source_idx, source_title)
                    if entry not in backlinks[target_idx]:
                        backlinks[target_idx].append(entry)
        except Exception:
            pass

    return backlinks


def export_database(b, db_name, output, debug=False, crossref=None, backlinks=None, cross_backlinks=None, output_format='html', page_indices=None):
    """Export a single database (or specific page indices) to the output directory. Returns (db_name, page_count)."""
    safe_db_name = sanitize_filename(db_name)
    db_output_dir = os.path.join(output, safe_db_name)
    ext = '.md' if output_format == 'md' else '.html'
    empty_pages = []  # Track pages with no content for logging

    try:
        os.makedirs(db_output_dir, exist_ok=True)
    except OSError as e:
        print(f"  Error creating directory {db_output_dir}: {e}", file=sys.stderr)
        return (safe_db_name, 0)

    if page_indices is not None:
        pages_to_export = list(page_indices)
        print(f"Exporting: {db_name} (page(s) {pages_to_export}) [{output_format}]")
    else:
        pages_to_export = list(range(len(b.pageOffsets)))
        print(f"Exporting: {db_name} ({len(b.pageOffsets)} pages) [{output_format}]")
    if debug:
        print(f"  Data fork size: {len(b.data)} bytes")
        print(f"  Page count: {len(b.pages)}, Offset entries: {len(b.pageOffsets)}")

    # Export index (only when exporting the whole database)
    if page_indices is None:
        try:
            if output_format == 'md':
                index_content = b.renderIndexMarkdown("")
            else:
                index_content = b.renderIndex("", static=True)
            with open(os.path.join(db_output_dir, f'index{ext}'), 'w', encoding='utf-8') as f:
                f.write(index_content)
        except Exception as e:
            print(f"  Error exporting index: {e}", file=sys.stderr)

    # Export each page
    for page_index in pages_to_export:
        try:
            # Get intra-database backlinks for this page
            page_backlinks = backlinks.get(page_index, []) if backlinks else []

            # Get cross-database backlinks for this page and merge
            if cross_backlinks:
                key = (db_name, page_index)
                cross_refs = cross_backlinks.get(key, [])
                # Merge: cross_refs are (source_db, source_page, source_title)
                # We need to pass both types to the renderer
                combined_backlinks = {
                    'internal': page_backlinks,
                    'external': cross_refs
                }
            else:
                combined_backlinks = {
                    'internal': page_backlinks,
                    'external': []
                }

            if output_format == 'md':
                page_content = b.renderPageMarkdown(page_index, "", debug=debug, crossref=crossref, backlinks=combined_backlinks)
            else:
                page_content = b.renderPage(page_index, "", debug=debug, static=True, crossref=crossref, backlinks=combined_backlinks)
            if page_content is None:
                # Skip pages with empty titles (graphical index pages)
                continue

            # Check for empty pages (pages that rendered but have no real content)
            # An empty page typically has just the header/nav but no chunk divs
            if output_format == 'html':
                chunk_count = page_content.count('class="chunk"')
            else:
                # For markdown, count non-empty lines after the title
                lines = [l for l in page_content.split('\n') if l.strip() and not l.startswith('#')]
                chunk_count = len(lines)

            if chunk_count == 0:
                page_title = b.pages.get(page_index, f'Page {page_index}')
                start, end = b.pageOffsets[page_index]
                empty_pages.append({
                    'page_index': page_index,
                    'title': page_title,
                    'offset': start,
                    'size': end - start
                })

            with open(os.path.join(db_output_dir, f'{page_index}{ext}'), 'w', encoding='utf-8') as f:
                f.write(page_content)
        except Exception as e:
            start, end = b.pageOffsets[page_index]
            print(f"  Error exporting page {page_index} (offset {start}-{end}, {end-start} bytes): {e}", file=sys.stderr)
            if debug:
                page_data = b.data[start:end]
                hex_preview = page_data[:64].hex(' ')
                print(f"    First 64 bytes: {hex_preview}", file=sys.stderr)

    # Log empty pages if any were found
    if empty_pages:
        log_file = os.path.join(output, 'empty_pages.log')
        with open(log_file, 'a', encoding='utf-8') as f:
            for page_info in empty_pages:
                f.write(f"{db_name}\t{page_info['page_index']}\t{page_info['title']}\t"
                        f"offset={page_info['offset']}\tsize={page_info['size']}\n")
        print(f"  WARNING: {len(empty_pages)} empty page(s) logged to empty_pages.log")

    return (safe_db_name, len(b.pages))


@click.command()
@click.argument('iso', type=click.Path(exists=True))
@click.option('--output', '-o', default='./output', help='Output directory')
@click.option('--format', '-f', 'output_format', type=click.Choice(['html', 'md']),
              default='html', help='Output format (html or md)')
@click.option('--list', '-l', 'list_only', is_flag=True, help='List all databases without exporting')
@click.option('--database', '-d', 'db_path', help='Path to specific database to export')
@click.option('--page', '-p', 'page_indices', type=int, multiple=True, help='Specific page index(es) to export (requires -d)')
@click.option('--debug', is_flag=True, help='Show debug info for page offsets')
@click.option('--no-crossref', is_flag=True, help='Disable cross-database linking')
@click.option('--workers', '-w', default=8, help='Number of parallel workers for database export')
def dump(iso, output, output_format, list_only, db_path, page_indices, debug, no_crossref, workers):
    """Dump THINK Reference databases from an ISO to static HTML or Markdown files."""
    if page_indices and not db_path:
        print("Error: --page/-p requires --database/-d", file=sys.stderr)
        sys.exit(1)

    with open(iso, 'rb') as f:
        flat = f.read()
        volume = Volume()
        volume.read(flat)

    if list_only:
        # List all databases
        print("THINK Reference databases found:")
        for file_path, db_name, file_obj, b in find_databases(volume):
            print(f"  {file_path} ({len(b.pages)} pages)")
        return

    # Build or load cross-reference index
    crossref = None
    cross_backlinks = None
    cached_crossref_path = os.path.join(output, 'crossref.json')
    if not no_crossref:
        if page_indices and os.path.exists(cached_crossref_path):
            # Fast path for single-page updates: load cached crossref.json
            with open(cached_crossref_path, 'r', encoding='utf-8') as f:
                items = json.load(f)
            crossref = CrossRefIndex.from_dict({
                it['name']: [(it['db'], it['page'])] for it in items
            })
        else:
            print("Building cross-database reference index...")
            crossref = CrossRefIndex()
            crossref.build_from_volume(volume)
            print(f"  Indexed {len(crossref.get_all_names())} cross-reference entries")

            # Build cross-database backlinks
            print("Building cross-database backlinks...")
            cross_backlinks = crossref.build_cross_backlinks()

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
            with open(cached_crossref_path, 'w', encoding='utf-8') as f:
                json.dump(crossref_list, f, ensure_ascii=False)

    exported_databases = []

    if db_path:
        # Export specific database (or specific page(s) within it)
        # Use ':' as separator for paths with '/' in names, e.g.:
        #   "MacTech Archives:Inside Mac - DAM/Ed/PPC/Slot"
        try:
            file_obj, db_name = get_file_at_path(volume, db_path)
            b = book.Book(file_obj, name=db_name)
        except KeyError:
            print(f"Error: Path not found: {db_path}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"Error: Not a valid THINK Reference database: {e}", file=sys.stderr)
            sys.exit(1)

        os.makedirs(output, exist_ok=True)
        backlinks = build_backlinks(b)
        db_info = export_database(b, db_name, output, debug=debug, crossref=crossref,
                                  backlinks=backlinks, cross_backlinks=cross_backlinks,
                                  output_format=output_format,
                                  page_indices=page_indices if page_indices else None)
        if not page_indices:
            exported_databases.append(db_info)
    else:
        # Export all databases in parallel
        os.makedirs(output, exist_ok=True)

        # Serialize crossref and cross_backlinks for worker processes
        crossref_data = crossref.to_dict() if crossref else None
        cross_backlinks_data = crossref.cross_backlinks_to_dict(cross_backlinks) if cross_backlinks else None

        # Collect all database info for parallel processing
        db_work_items = []
        for file_path, db_name, file_obj, b in find_databases(volume):
            # Pass raw fork data - these are bytes and picklable
            # Include db_name separately since file_path may contain '/' in names
            db_work_items.append((
                file_path,
                db_name,
                file_obj.data,
                file_obj.rsrc,
                output,
                debug,
                crossref_data,
                cross_backlinks_data,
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
