"""Cross-database reference index for THINK Reference.

Parses the HypX resource from the Index database and builds a mapping
from function/API names to their database and page locations.
"""

import rsrcfork


def sanitize_filename(name):
    """Sanitize a filename/directory name for filesystem compatibility."""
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
    return name.strip(' .')


import io
from resources import xdef, pagedirectory, compressiontokens
from kaitaistruct import KaitaiStream
from io import BytesIO


class CrossRefIndex:
    """Index for cross-database hyperlinks."""

    def __init__(self):
        self._name_to_location = {}  # name -> [(database_name, page_index), ...]
        self._databases = {}  # database_name -> machfs file object

    def _add_entry(self, name, db_name, page_idx):
        """Add an entry to the index."""
        if name and isinstance(name, str) and name.strip():
            name = name.strip()
            if name not in self._name_to_location:
                self._name_to_location[name] = []
            # Avoid duplicates
            loc = (db_name, page_idx)
            if loc not in self._name_to_location[name]:
                self._name_to_location[name].append(loc)

    def build_from_volume(self, vol, index_db_path=None):
        """Build the cross-reference index from a machfs volume.

        Args:
            vol: machfs Volume object
            index_db_path: Path to the Index database (e.g., 'MacTech Archives:Inside Mac -  Index')
                          If None, will try to auto-detect
        """
        # Import here to avoid circular imports
        import page as page_module
        import assets

        archives = vol['MacTech Archives']

        # Track which names come from page titles (these are authoritative)
        title_names = set()

        # PASS 1: Index all page titles from all databases
        # These are the authoritative source - a page titled "SCSISelAtn" IS the
        # documentation for SCSISelAtn
        index_databases = []
        for db_name in archives.keys():
            try:
                item = archives[db_name]
                if not hasattr(item, 'rsrc') or not item.rsrc:
                    continue
                if not hasattr(item, 'data') or not item.data:
                    continue

                # Store reference to database
                self._databases[db_name] = item

                # Get page titles from xdef
                pages = xdef.XDef().get(item.rsrc)
                for page_idx, title in pages.items():
                    if title and title.strip():
                        self._add_entry(title, db_name, page_idx)
                        title_names.add(title.strip())

                # Remember Index databases for pass 2
                if 'Index' in db_name:
                    index_databases.append((item, db_name, pages))

            except Exception:
                pass  # Skip databases that can't be parsed

        # PASS 2: Scan Index database content for additional type/struct definitions
        # Only add entries for names that DON'T already exist as page titles
        # This avoids the problem of overview pages listing function names that
        # have their own dedicated documentation pages elsewhere
        for item, db_name, pages in index_databases:
            self._scan_index_pages(item, db_name, pages, title_names)

    def _scan_index_pages(self, item, db_name, pages, existing_titles):
        """Scan Index database pages for additional cross-references like type names.

        Args:
            item: The database file object
            db_name: Name of the database
            pages: Dict of page_idx -> title
            existing_titles: Set of names that already exist as page titles
                            (we won't add duplicates for these)
        """
        import page as page_module
        import assets

        try:
            tokens = compressiontokens.CompressionTokens().getFromByteArray(item.rsrc)
            pagedir = pagedirectory.PageDirectory()
            offsets = pagedir.getFromByteArray(item.rsrc)

            for page_idx in pages.keys():
                try:
                    start, end = offsets[page_idx]
                    data = item.data[start:end]
                    pg = page_module.Page(KaitaiStream(BytesIO(data)), None, None)

                    # Check first chunk for display title (often different from xdef title)
                    if pg.chunk and len(pg.chunk) > 0:
                        raw = pg.chunk[0].content.raw_bytes
                        expanded = assets.readAssetsFromPascalString(raw, None, tokens)
                        if expanded:
                            text = ''.join([a.get('TEXT', '') for a in expanded])
                            # First word(s) before tab or double space is often the display title
                            parts = text.split('\t')
                            if parts:
                                display_title = parts[0].strip()
                                if display_title and display_title != pages.get(page_idx):
                                    # Only add if not already a page title elsewhere
                                    if display_title not in existing_titles:
                                        self._add_entry(display_title, db_name, page_idx)

                    # Scan chunks for type definitions (bold text at start of line)
                    for chunk in pg.chunk[1:20]:  # First 20 chunks
                        raw = chunk.content.raw_bytes
                        expanded = assets.readAssetsFromPascalString(raw, None, tokens)
                        if expanded and len(expanded) > 0:
                            first_asset = expanded[0]
                            # Type names are typically bold (style with BOLD flag)
                            if 'TEXT' in first_asset:
                                text = first_asset['TEXT'].strip()
                                # Get first word only
                                first_word = text.split()[0] if text.split() else ''
                                # Single word, starts with capital, not too long, alphanumeric
                                # Also filter out very short words (likely false positives)
                                if (first_word and 3 <= len(first_word) < 25 and
                                    first_word[0].isupper() and first_word.isalnum()):
                                    # Only add if not already a page title elsewhere
                                    if first_word not in existing_titles:
                                        self._add_entry(first_word, db_name, page_idx)
                except Exception:
                    pass  # Skip problematic pages
        except Exception:
            pass

    def lookup(self, name):
        """Look up a name and return its location(s).

        Args:
            name: Function/API name to look up

        Returns:
            List of (database_name, page_index) tuples, or empty list if not found
        """
        # Common synonyms - map alternate names to canonical names
        synonyms = {
            'Error Code': 'OSErr',
            'Result Code': 'OSErr',
            'error code': 'OSErr',
            'result code': 'OSErr',
        }
        if name in synonyms:
            return self.lookup(synonyms[name])

        # Try exact match first
        if name in self._name_to_location:
            return self._name_to_location[name]

        # Try partial match - find entries that start with the name
        # This handles cases like "File Manager" matching "File Manager (High Level)"
        for indexed_name in self._name_to_location:
            if indexed_name.startswith(name + ' ') or indexed_name.startswith(name + '('):
                return self._name_to_location[indexed_name]

        # Try abbreviation match: "Alias Manager" -> "Alias Mgr"
        if name.endswith(' Manager'):
            abbrev_name = name.replace(' Manager', ' Mgr')
            if abbrev_name in self._name_to_location:
                return self._name_to_location[abbrev_name]

        # Try "About the X" pattern: "Alias Manager" -> "About the Alias Manager"
        about_name = 'About the ' + name
        if about_name in self._name_to_location:
            return self._name_to_location[about_name]

        # Try stripping " Data" suffix: "Font Mgr Data" -> "Font Mgr"
        if name.endswith(' Data'):
            base_name = name[:-5]  # Remove " Data"

            # Try variations of the base name
            variations = [base_name]

            # Try without trailing period: "Alias Mgr." -> "Alias Mgr"
            if base_name.endswith('.'):
                variations.append(base_name[:-1])

            # Strip trailing suffix words to get shorter base names
            # "International Utils Pkg" -> "International Utils"
            # "OS Utilities" -> "OS Utilities" (keep as-is, also try "OS Utils")
            suffix_words = [' Pkg', ' Package', ' Utilities', ' Utils']
            for var in list(variations):
                for suffix in suffix_words:
                    if var.endswith(suffix):
                        shorter = var[:-len(suffix)]
                        if shorter and shorter not in variations:
                            variations.append(shorter)

            # Generate variations iteratively to allow combinations
            expanded_variations = set(variations)

            # Multiple passes to generate combined variations
            for _ in range(3):
                new_vars = set()
                for var in expanded_variations:
                    new_vars.add(var)
                    # "X Mgr" -> "X Manager"
                    if ' Mgr' in var:
                        new_vars.add(var.replace(' Mgr', ' Manager'))
                    # "X Manager" -> "X Mgr"
                    if ' Manager' in var:
                        new_vars.add(var.replace(' Manager', ' Mgr'))
                    # "X Utils" -> "X Utilities"
                    if ' Utils' in var:
                        new_vars.add(var.replace(' Utils', ' Utilities'))
                    # "X Ldr" -> "X Loader"
                    if ' Ldr' in var:
                        new_vars.add(var.replace(' Ldr', ' Loader'))
                    # "X Pkg" -> "X Package"
                    if ' Pkg' in var:
                        new_vars.add(var.replace(' Pkg', ' Package'))
                    # "X Driver" -> "X Drivers" (plural)
                    if ' Driver' in var and not var.endswith('s'):
                        new_vars.add(var + 's')
                    # "Print X" -> "Printing X"
                    if var.startswith('Print '):
                        new_vars.add('Printing ' + var[6:])
                    # "Start X" -> "Startup X"
                    if var.startswith('Start '):
                        new_vars.add('Startup ' + var[6:])
                    # "Graphics Devices" -> "Graphics Devices Manager"
                    if var == 'Graphics Devices':
                        new_vars.add('Graphics Devices Manager')
                    # "File Manager" -> "File Manager (High Level)" and "Low-Level File Manager"
                    if var == 'File Manager':
                        new_vars.add('File Manager (High Level)')
                        new_vars.add('Low-Level File Manager')
                    # "Event Mgr" / "Event Manager" -> "Operating System Event Manager"
                    if var in ('Event Mgr', 'Event Manager'):
                        new_vars.add('Operating System Event Manager')
                expanded_variations = new_vars

            # Also try adding "Package" suffix
            for var in list(expanded_variations):
                expanded_variations.add(var + ' Package')

            # Try all variations
            for var in expanded_variations:
                if var in self._name_to_location:
                    return self._name_to_location[var]

        return []

    def get_link_url(self, name, current_db, static=False, ext='.html'):
        """Get a URL for linking to a name.

        Args:
            name: Function/API name to link to
            current_db: Name of the current database (for relative links)
            static: If True, generate static file links
            ext: File extension for static links (default: '.html')

        Returns:
            URL string, or None if name not found
        """
        locations = self.lookup(name)
        if not locations:
            return None

        def make_url(db_name, page_idx):
            if static:
                if db_name == current_db:
                    return f"{page_idx}{ext}"
                safe_db_name = sanitize_filename(db_name)
                return f"../{safe_db_name}/{page_idx}{ext}"
            else:
                return f"/{db_name}/{page_idx}"

        # If we're in an Index database, prefer links to non-Index databases
        # since Index databases have overview pages, not detailed API docs
        is_index_db = 'Index' in current_db

        if is_index_db and len(locations) > 1:
            # Prefer non-Index databases for actual API documentation
            for db_name, page_idx in locations:
                if 'Index' not in db_name:
                    return make_url(db_name, page_idx)

        # Prefer link in same database if available (for non-Index databases)
        if not is_index_db:
            for db_name, page_idx in locations:
                if db_name == current_db:
                    return make_url(db_name, page_idx)

        # Use first available location
        db_name, page_idx = locations[0]
        return make_url(db_name, page_idx)

    def has_entry(self, name):
        """Check if a name exists in the index."""
        return name in self._name_to_location

    def to_dict(self):
        """Serialize the index to a picklable dict."""
        return dict(self._name_to_location)

    @classmethod
    def from_dict(cls, data):
        """Create a CrossRefIndex from serialized data."""
        instance = cls()
        instance._name_to_location = data
        return instance

    def get_all_names(self):
        """Get all indexed names."""
        return list(self._name_to_location.keys())

    def get_databases(self):
        """Get list of indexed database names."""
        return list(self._databases.keys())

    def build_cross_backlinks(self):
        """Build cross-database backlinks by scanning all page content.

        Only scans for exact page TITLES (not all crossref lookup variations).
        This is more precise - a page titled "SCSISelAtn" will get backlinks
        from pages that mention "SCSISelAtn", not from pages that mention
        any term that happens to resolve to SCSISelAtn via fuzzy lookup.

        Returns:
            dict mapping (target_db, target_page) -> [(source_db, source_page, source_title), ...]
        """
        import page as page_module
        import assets

        # Build mapping of page titles -> (db_name, page_idx)
        # Only use exact page titles, not all the crossref lookup variations
        title_to_location = {}
        for db_name, item in self._databases.items():
            try:
                pages = xdef.XDef().get(item.rsrc)
                for page_idx, title in pages.items():
                    if title and title.strip():
                        title = title.strip()
                        # Skip very short titles (< 4 chars) - too likely to cause false matches
                        if len(title) >= 4:
                            if title not in title_to_location:
                                title_to_location[title] = []
                            title_to_location[title].append((db_name, page_idx))
            except Exception:
                pass

        # Sort titles by length descending (match longer names first)
        searchable_titles = sorted(title_to_location.keys(), key=len, reverse=True)
        print(f"  Scanning for {len(searchable_titles)} unique page titles...")

        # Build backlinks dict: (target_db, target_page) -> [(source_db, source_page, source_title), ...]
        cross_backlinks = {}

        for db_name, item in self._databases.items():
            try:
                tokens = compressiontokens.CompressionTokens().getFromByteArray(item.rsrc)
                pagedir = pagedirectory.PageDirectory()
                offsets = pagedir.getFromByteArray(item.rsrc)
                pages = xdef.XDef().get(item.rsrc)

                for page_idx in pages.keys():
                    try:
                        source_title = pages.get(page_idx, '')
                        if not source_title:
                            continue  # Skip graphical index pages

                        start, end = offsets[page_idx]
                        data = item.data[start:end]
                        pg = page_module.Page(KaitaiStream(BytesIO(data)), None, None)

                        # Extract all text from the page
                        page_text = []
                        for chunk in pg.chunk:
                            raw = chunk.content.raw_bytes
                            expanded = assets.readAssetsFromPascalString(raw, None, tokens)
                            if expanded:
                                for asset in expanded:
                                    if 'TEXT' in asset:
                                        page_text.append(asset['TEXT'])

                        full_text = ' '.join(page_text)

                        # Find page titles that appear in this page's text
                        for title in searchable_titles:
                            if title in full_text:
                                # Verify it's a word boundary match
                                idx = full_text.find(title)
                                while idx != -1:
                                    before_ok = (idx == 0 or not full_text[idx-1].isalnum())
                                    after_idx = idx + len(title)
                                    after_ok = (after_idx >= len(full_text) or
                                               not full_text[after_idx].isalnum())

                                    if before_ok and after_ok:
                                        # Found a valid reference - add backlinks to pages with this title
                                        for target_db, target_page in title_to_location[title]:
                                            # Don't add self-references
                                            if target_db == db_name and target_page == page_idx:
                                                continue

                                            key = (target_db, target_page)
                                            if key not in cross_backlinks:
                                                cross_backlinks[key] = []

                                            entry = (db_name, page_idx, source_title)
                                            if entry not in cross_backlinks[key]:
                                                cross_backlinks[key].append(entry)
                                        break  # Only need to find the title once per page
                                    idx = full_text.find(title, idx + 1)

                    except Exception:
                        pass  # Skip problematic pages
            except Exception:
                pass  # Skip databases that can't be parsed

        total_backlinks = sum(len(v) for v in cross_backlinks.values())
        print(f"  Found {total_backlinks} cross-database references to {len(cross_backlinks)} pages")

        return cross_backlinks

    def cross_backlinks_to_dict(self, cross_backlinks):
        """Convert cross_backlinks to a serializable dict.

        Converts tuple keys to strings for JSON/pickle serialization.
        """
        return {f"{db}|{page}": refs for (db, page), refs in cross_backlinks.items()}

    @classmethod
    def cross_backlinks_from_dict(cls, data):
        """Deserialize cross_backlinks from dict.

        Converts string keys back to tuples.
        """
        result = {}
        for key, refs in data.items():
            db, page = key.split('|', 1)
            result[(db, int(page))] = [tuple(r) for r in refs]
        return result
