"""Markdown renderer for THINK Reference pages.

Mirrors the HTML class interface but outputs markdown for LLM consumption.
Preserves semantic information available at render time that would be lost
in HTML post-processing.
"""


class Markdown:

    def __init__(self, fontMapper, imageProvider, crossref=None, current_db=None, backlinks=None):
        self.fontMapper = fontMapper
        self.imageProvider = imageProvider
        self.crossref = crossref
        self.current_db = current_db
        self.backlinks = backlinks or []
        self.lines = []
        self.in_code_block = False
        self.current_line = ""
        self.chunk_link = None
        self.chunk_is_separator = True

    def _flush_line(self):
        """Flush current line to output."""
        if self.current_line:
            self.lines.append(self.current_line)
            self.current_line = ""

    def _escape_markdown(self, text):
        """Escape markdown special characters in regular text."""
        if self.in_code_block:
            return text  # No escaping inside code blocks
        # Escape characters that have special meaning in markdown
        for char in ['\\', '`', '*', '_', '[', ']', '(', ')', '#', '+', '-', '.', '!', '|']:
            text = text.replace(char, '\\' + char)
        return text

    def addNav(self, pathPrefix, title=None):
        """Add navigation breadcrumb (not needed for markdown export)."""
        pass

    def addTitle(self, title):
        """Add a title heading."""
        self.lines.append(f"# {title}")
        self.lines.append("")

    def addStaticNav(self, db_name):
        """Add navigation bar (simplified for markdown)."""
        self.lines.append(f"*Database: {db_name}*")
        self.lines.append("")

    def addPageTitle(self, title):
        """Add a page title."""
        self.lines.append(f"# {title}")
        self.lines.append("")

    def addListOfLinks(self, prefix, listOfLinks, static=False):
        """Add a list of links (index page style)."""
        for link in listOfLinks:
            if static:
                path = f"{link['INDEX']}.md"
            else:
                path = f"{prefix}/{link['INDEX']}"
            self.lines.append(f"- [{link['TEXT']}]({path})")
        self.lines.append("")

    def addIndexEntries(self, prefix, entries, static=False):
        """Add index entries at the top of a page."""
        for entry in entries:
            if entry['INDEX'] is not None:
                if static:
                    path = f"{entry['INDEX']}.md"
                else:
                    path = f"{prefix}/{entry['INDEX']}"
                self.lines.append(f"- [{entry['TEXT']}]({path})")
            else:
                # Unlinked entry - try crossref lookup
                crossref_url = None
                if self.crossref:
                    crossref_url = self.crossref.get_link_url(entry['TEXT'], self.current_db, static, ext='.md')

                if crossref_url:
                    self.lines.append(f"- [{entry['TEXT']}]({crossref_url})")
                else:
                    self.lines.append(f"- {entry['TEXT']}")
        self.lines.append("")

    def startCodeBlock(self):
        """Start a code block."""
        if not self.in_code_block:
            self._flush_line()
            self.lines.append("```c")
            self.in_code_block = True

    def endCodeBlock(self):
        """End the current code block."""
        if self.in_code_block:
            self._flush_line()
            self.lines.append("```")
            self.lines.append("")
            self.in_code_block = False

    def _isSeparatorText(self, text):
        """Check if text contains only separator characters."""
        separator_chars = {'Ò', '"', ' ', '\t', '\n', '\r'}
        return all(c in separator_chars for c in text)

    def startChunk(self, linkTarget=None, inCodeBlock=False):
        """Start a new chunk."""
        self.chunk_link = linkTarget
        self.chunk_is_separator = True
        # Note: inCodeBlock is tracked globally, not per-chunk

    def endChunk(self):
        """End the current chunk."""
        if self.current_line.strip():
            line = self.current_line

            # Apply link wrapping if this chunk has a link target
            if self.chunk_link and not self.in_code_block:
                # Convert link to markdown format
                link_path = self.chunk_link
                if link_path.endswith('.html'):
                    link_path = link_path[:-5] + '.md'
                line = f"[{line.strip()}]({link_path})"

            self.lines.append(line)
        elif self.chunk_is_separator and not self.in_code_block:
            # Separator line
            self.lines.append("---")

        self.current_line = ""
        self.chunk_link = None
        self.chunk_is_separator = True

    def _get_crossref_url(self, text):
        """Look up cross-reference URL for text."""
        if not self.crossref:
            return None
        lookup_text = text.strip()
        if not lookup_text:
            return None
        url = self.crossref.get_link_url(lookup_text, self.current_db, True, ext='.md')
        return url

    def addAsset(self, x, y, asset):
        """Add an asset (text or image) to the current chunk."""
        if 'TEXT' in asset:
            text = asset['TEXT']
            if not text:
                return

            # Check if this breaks the separator pattern
            if not self._isSeparatorText(text):
                self.chunk_is_separator = False

            if self.in_code_block:
                # In code blocks, preserve text as-is
                self.current_line += text
            else:
                # Check for separator-delimited text (column layout)
                if self.crossref and ('⁄' in text or 'Ó' in text):
                    import re
                    parts = re.split(r'([⁄Ó])', text)
                    for part in parts:
                        if part in ('⁄', 'Ó'):
                            self.current_line += ' | '
                        elif part.strip():
                            crossref_url = self._get_crossref_url(part.strip())
                            if crossref_url:
                                self.current_line += f"[{part}]({crossref_url})"
                            else:
                                self.current_line += part
                        else:
                            self.current_line += part
                else:
                    # Normal text - try crossref lookup
                    crossref_url = self._get_crossref_url(text)
                    if crossref_url:
                        self.current_line += f"[{text}]({crossref_url})"
                    else:
                        self.current_line += text

        elif 'IMAGE' in asset:
            self.chunk_is_separator = False
            image_index = asset['IMAGE']
            im = self.imageProvider.getImageData(image_index)

            if im is None:
                self.current_line += f"[Missing image: PICT {image_index}]"
            elif im.get('type') == 'vector_text':
                # Vector PICT with extracted text - include inline
                self._flush_line()
                if not self.in_code_block:
                    self.lines.append("```")
                self.lines.append(im['text'])
                if not self.in_code_block:
                    self.lines.append("```")
            else:
                # Bitmap image - just note its presence
                self.current_line += f"[Image: PICT {image_index}]"

    def addBacklinks(self):
        """Add a footer showing pages that link to this page.

        Supports both old format (list of tuples) and new format (dict with
        'internal' and 'external' keys).
        """
        # Handle both old and new backlinks formats
        if isinstance(self.backlinks, dict):
            internal = self.backlinks.get('internal', [])
            external = self.backlinks.get('external', [])
        else:
            # Old format: just a list of internal backlinks
            internal = self.backlinks or []
            external = []

        total_count = len(internal) + len(external)
        if total_count == 0:
            return

        self.lines.append("")
        self.lines.append("---")
        self.lines.append("")
        self.lines.append(f"**Referenced by ({total_count}):**")

        # Add internal backlinks (same database)
        for page_idx, page_title in sorted(internal, key=lambda x: x[1]):
            href = f'{page_idx}.md'
            self.lines.append(f"- [{page_title}]({href})")

        # Add external backlinks (cross-database)
        from resources.crossref import sanitize_filename
        for source_db, source_page, source_title in sorted(external, key=lambda x: (x[0], x[2])):
            safe_db_name = sanitize_filename(source_db)
            href = f'../{safe_db_name}/{source_page}.md'
            # Show database name for external refs
            self.lines.append(f"- [{source_title} ({source_db})]({href})")

    def generateMarkdown(self):
        """Generate final markdown output."""
        # End any open chunk
        if self.current_line:
            self.lines.append(self.current_line)
            self.current_line = ""

        # Close any open code block
        if self.in_code_block:
            self.lines.append("```")
            self.in_code_block = False

        # Add backlinks
        self.addBacklinks()

        return '\n'.join(self.lines)
