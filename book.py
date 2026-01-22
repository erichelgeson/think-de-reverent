import kaitaistruct
import os
import html
import markdown as md_module
import page
import assets
import graphical_index
from resources import compressiontokens, pagedirectory, font, images, xdef

class Book:

    def __init__(self, bookFile, name=None):
        self.data = bookFile.data
        self.name = name  # Database name for cross-references
        self.processResourceFork(bookFile.rsrc)

    def processResourceFork(self, resourceBytes):
        pagedir = pagedirectory.PageDirectory()
        self.pageOffsets = pagedir.getFromByteArray(resourceBytes)
        self.compressionTokens = compressiontokens.CompressionTokens().getFromByteArray(resourceBytes)
        self.fontMapper = font.FontMapper(resourceBytes)
        self.imageProvider = images.ImageProvider(resourceBytes)
        self.pages = xdef.XDef().get(resourceBytes)

    def getPageTitles(self):
        return self.pages

    def _expandTokensInText(self, data):
        """Expand compression tokens in raw bytes or text and return plain text."""
        # Accept raw bytes (preferred) or text string
        processed = assets.readAssetsFromPascalString(data, None, self.compressionTokens)
        # Concatenate all TEXT assets
        result = ''
        for asset in processed:
            if 'TEXT' in asset:
                result += asset['TEXT']
        return result

    def renderPage(self, pageIndex, pathPrefix, debug=False, static=False, crossref=None, backlinks=None):
        # Get the page title from xdef
        pageTitle = self.pages.get(pageIndex, '') if isinstance(self.pages, dict) else (
            self.pages[pageIndex] if pageIndex < len(self.pages) else '')
        # Pages with empty titles (usually page 0) are graphical index pages
        # that use a specialized format mixing text with positioning data.
        if not pageTitle:
            return self.renderGraphicalIndexPage(pageIndex, pathPrefix, debug=debug,
                                                  static=static, crossref=crossref)

        start, end = self.pageOffsets[pageIndex]
        if debug:
            print(f"  Page {pageIndex}: offset {start}-{end} ({end-start} bytes), data fork size: {len(self.data)}")
        pageData = self.data[start:end]
        p = page.Page(kaitaistruct.KaitaiStream(kaitaistruct.BytesIO(pageData)))

        outputPage = html.HTML(self.fontMapper, self.imageProvider, depth=1,
                               crossref=crossref, current_db=self.name, static=static,
                               backlinks=backlinks)
        if static:
            outputPage.addStaticNav(self.name)
            outputPage.addPageTitle(pageTitle)
        else:
            outputPage.addNav(pathPrefix, pageTitle)

        # Check if this page has index entries (Inside Mac style index pages)
        if hasattr(p.title, 'index_entries') and p.title.index_entries:
            indexLinks = []
            for entry in p.title.index_entries:
                # Use raw_bytes if available for better token expansion
                raw_data = entry.get('raw_bytes', entry['text'])
                expandedText = self._expandTokensInText(raw_data)

                # Skip separator entries (just "/" or whitespace)
                if expandedText.strip() == '/':
                    continue

                # index 0xFFFF means unlinked
                if entry['index'] != 0xFFFF:
                    indexLinks.append({
                        'INDEX': entry['index'],
                        'TEXT': expandedText
                    })
                else:
                    indexLinks.append({
                        'INDEX': None,
                        'TEXT': expandedText
                    })
            # Note: additional_entries are metadata (like function signatures)
            # and should not be displayed in the index header
            if indexLinks:
                outputPage.addIndexEntries(pathPrefix, indexLinks, static=static)

        # Get hyperlink list for this page
        hyperlinks = p.hyperlink_list if hasattr(p, 'hyperlink_list') else []

        # Code block detection uses multiple signals:
        # 1. Explicit delimiters: Û starts code example, ı ends it
        # 2. The ycoord 0x8000 flag indicates "formatted reference content"
        # 3. unknown=65535 (0xFFFF) marks reference/definition lines
        # 4. Text patterns help distinguish code from prose
        CODE_FLAG = 0x8000

        def is_definite_code(text):
            """Check if text is definitely code (regardless of flags)."""
            text = text.strip()
            if not text:
                return False
            # Obvious code markers - these are always code
            if text.startswith('#include') or text.startswith('typedef'):
                return True
            # Struct/function braces
            if '{' in text or ('}' in text and ';' in text):
                return True
            return False

        def looks_like_code(text):
            """Check if text has code-like patterns (needs flag confirmation)."""
            text = text.strip()
            if not text:
                return False
            # Ends with semicolon (field/statement)
            if text.rstrip().endswith(';'):
                return True
            # Struct field pattern: semicolon followed by space and digit (e.g., "; 50 description")
            import re
            if re.search(r';\s+\d', text):
                return True
            # Function parameter/return pattern: "Type name ; description" or "Type name; description"
            # The semicolon separates the declaration from its description
            if ';' in text and len(text) < 80:
                return True
            # Short definition line (constant = value pattern)
            if len(text) < 60 and '=' in text:
                return True
            # Type declaration pattern: starts with common Mac type keyword
            words = text.split()
            if len(words) >= 2 and words[0] in ('short', 'long', 'char', 'unsigned', 'int', 'void',
                                                  'Ptr', 'Handle', 'OSErr', 'OSType', 'Boolean',
                                                  'Str255', 'Str63', 'Str31', 'Str15', 'StringPtr',
                                                  'Fixed', 'Fract', 'Size', 'returns'):
                return True
            # Identifier names (camelCase or PascalCase with internal caps)
            if words:
                first_word = words[0]
                # camelCase: starts lowercase, has uppercase letter somewhere after (scInc, scNoInc)
                is_camel = first_word[0].islower() and any(c.isupper() for c in first_word[1:])
                # PascalCase: starts uppercase, has another uppercase after first char (HIOParam, HFileParam)
                is_pascal = first_word[0].isupper() and len(first_word) > 2 and any(c.isupper() for c in first_word[2:])
                # snake_case with letters
                is_snake = '_' in first_word and any(c.isalpha() for c in first_word)

                # But if the text has no code markers, it's probably a list entry
                # like "SCSIInstr  Instructions that make up..." or "AppleTalk Mgr  Font Manager"
                has_code_markers = (';' in text or '=' in text or '(' in text or
                                   ')' in text or '{' in text or '}' in text)
                rest_of_text = ' '.join(words[1:]) if len(words) > 1 else ''
                # If no code markers and significant text after identifier, it's a list entry
                looks_like_list_entry = not has_code_markers and len(rest_of_text) >= 20

                if (is_camel or is_pascal or is_snake) and not looks_like_list_entry:
                    return True
            return False

        inCodeBlock = False
        inCodeExample = False  # Explicit Û...ı delimited section

        for chunkIndex in range(0, len(p.chunk)):
            chunk = p.chunk[chunkIndex]

            # Get text for pattern matching
            processedAssets = assets.readAssetsFromPascalString(chunk.content.raw_bytes, None, self.compressionTokens)
            text = ''.join([a.get('TEXT', '') for a in processedAssets])
            stripped = text.strip()

            # Check for explicit code example delimiters (Û starts, ı ends)
            if stripped == 'Û':
                if not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
                inCodeExample = True
                continue  # Don't render the delimiter itself
            elif stripped == 'ı':
                inCodeExample = False
                if inCodeBlock:
                    outputPage.endCodeBlock()
                    inCodeBlock = False
                continue  # Don't render the delimiter itself

            # Inside explicit code example - everything is code
            if inCodeExample:
                if not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
            else:
                # Outside explicit examples, use heuristics
                has_ref_flag = (chunk.ycoord & CODE_FLAG) != 0 or chunk.unknown == 65535
                isCodeChunk = is_definite_code(stripped) or (has_ref_flag and looks_like_code(stripped))

                if isCodeChunk and not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
                elif not isCodeChunk and inCodeBlock:
                    # Only keep very short text wraps in code block
                    # These are continuations like "ID's", "file systems", "union structure)"
                    # Criteria: short AND (starts lowercase OR single word OR no sentence punctuation)
                    is_tiny_wrap = False
                    if stripped and len(stripped) < 20:
                        no_spaces = ' ' not in stripped  # Single word like "ID's", "convention"
                        starts_lower = stripped[0].islower()
                        no_sentence_end = stripped[-1] not in '.?!'
                        is_tiny_wrap = no_spaces or starts_lower or (no_sentence_end and len(stripped) < 15)
                    if not is_tiny_wrap:
                        outputPage.endCodeBlock()
                        inCodeBlock = False

            # Check if this chunk is a hyperlink (unknown field is index into hyperlink_list)
            linkTarget = None
            if chunk.unknown > 0 and chunk.unknown <= len(hyperlinks):
                targetPageIndex = hyperlinks[chunk.unknown - 1]  # 1-indexed
                if static:
                    linkTarget = f"{targetPageIndex}.html"
                else:
                    linkTarget = f"{pathPrefix}/{targetPageIndex}"

            outputPage.startChunk(linkTarget, inCodeBlock=inCodeBlock)
            # processedAssets already computed above for code detection
            for asset in processedAssets:
                outputPage.addAsset(chunk.xcoord, chunk.ycoord & ~CODE_FLAG, asset)
            outputPage.endChunk()

        # Close any remaining code block
        if inCodeBlock:
            outputPage.endCodeBlock()

        return outputPage.generateHTML()

    def renderGraphicalIndexPage(self, pageIndex, pathPrefix, debug=False, static=False, crossref=None):
        """Render a graphical index page (like 'Traps A-Z') as HTML.

        These pages have empty titles in xdef but contain function/trap lists
        in a specialized format with positioning data.
        """
        start, end = self.pageOffsets[pageIndex]
        if debug:
            print(f"  Page {pageIndex} (graphical index): offset {start}-{end} ({end-start} bytes)")
        pageData = self.data[start:end]
        p = page.Page(kaitaistruct.KaitaiStream(kaitaistruct.BytesIO(pageData)))

        # Parse the graphical index entries
        entries = graphical_index.parse_graphical_index_page(p, self.compressionTokens)

        if not entries:
            return None

        # Create HTML output
        outputPage = html.HTML(self.fontMapper, self.imageProvider, depth=1,
                               crossref=crossref, current_db=self.name, static=static)

        # Use "Traps A-Z" as a reasonable title for the index page
        page_title = "Traps A-Z"
        if static:
            outputPage.addStaticNav(self.name)
            outputPage.addPageTitle(page_title)
        else:
            outputPage.addNav(pathPrefix, page_title)

        # Render entries as a definition list
        outputPage.startDefinitionList()

        for entry in entries:
            name = entry['name']
            description = entry['description']
            page_link = entry['page']

            # Try to resolve unlinked entries via cross-reference
            link_url = None
            if page_link is not None:
                if static:
                    link_url = f"{page_link}.html"
                else:
                    link_url = f"{pathPrefix}/{page_link}"
            elif crossref:
                # Try cross-reference lookup for unlinked entries
                link_url = crossref.get_link_url(name, self.name, static=static)

            outputPage.addDefinitionEntry(name, description, link_url)

        outputPage.endDefinitionList()

        return outputPage.generateHTML()

    def renderIndex(self, pathPrefix, static=False):
        outputPage = html.HTML(self.fontMapper, self.imageProvider, static=static)
        if static:
            outputPage.addStaticNav(self.name)
        else:
            outputPage.addNav(pathPrefix)

        if self.name:
            outputPage.addTitle(self.name)

        listOfLinks = []

        for pageIndex in range(0, len(self.pages)):
            title = self.pages.get(pageIndex, '') if isinstance(self.pages, dict) else (
                self.pages[pageIndex] if pageIndex < len(self.pages) else '')
            # Skip pages with empty titles (graphical index pages)
            if not title:
                continue
            link = {'INDEX': pageIndex, 'TEXT': title}
            listOfLinks.append(link)

        outputPage.addListOfLinks(pathPrefix, listOfLinks, static=static)
        return outputPage.generateHTML()

    def renderPageMarkdown(self, pageIndex, pathPrefix, debug=False, crossref=None, backlinks=None):
        """Render a page as Markdown for LLM consumption.

        This preserves semantic information available at render time that would
        be lost in HTML post-processing:
        - Explicit code block delimiters (Û/ı) vs heuristic detection
        - Chunk flags (ycoord & 0x8000, unknown == 65535)
        - Compression token boundaries
        - Link confidence (hyperlink vs heuristic crossref)
        """
        # Get the page title from xdef
        pageTitle = self.pages.get(pageIndex, '') if isinstance(self.pages, dict) else (
            self.pages[pageIndex] if pageIndex < len(self.pages) else '')
        # Skip graphical index pages with empty titles
        if not pageTitle:
            return None

        start, end = self.pageOffsets[pageIndex]
        if debug:
            print(f"  Page {pageIndex}: offset {start}-{end} ({end-start} bytes), data fork size: {len(self.data)}")
        pageData = self.data[start:end]
        p = page.Page(kaitaistruct.KaitaiStream(kaitaistruct.BytesIO(pageData)))

        outputPage = md_module.Markdown(self.fontMapper, self.imageProvider,
                                        crossref=crossref, current_db=self.name,
                                        backlinks=backlinks)
        outputPage.addPageTitle(pageTitle)

        # Check if this page has index entries (Inside Mac style index pages)
        if hasattr(p.title, 'index_entries') and p.title.index_entries:
            indexLinks = []
            for entry in p.title.index_entries:
                raw_data = entry.get('raw_bytes', entry['text'])
                expandedText = self._expandTokensInText(raw_data)

                # Skip separator entries
                if expandedText.strip() == '/':
                    continue

                if entry['index'] != 0xFFFF:
                    indexLinks.append({
                        'INDEX': entry['index'],
                        'TEXT': expandedText
                    })
                else:
                    indexLinks.append({
                        'INDEX': None,
                        'TEXT': expandedText
                    })
            if indexLinks:
                outputPage.addIndexEntries(pathPrefix, indexLinks, static=True)

        # Get hyperlink list for this page
        hyperlinks = p.hyperlink_list if hasattr(p, 'hyperlink_list') else []

        # Code block detection (same logic as renderPage)
        CODE_FLAG = 0x8000

        def is_definite_code(text):
            text = text.strip()
            if not text:
                return False
            if text.startswith('#include') or text.startswith('typedef'):
                return True
            if '{' in text or ('}' in text and ';' in text):
                return True
            return False

        def looks_like_code(text):
            text = text.strip()
            if not text:
                return False
            if text.rstrip().endswith(';'):
                return True
            import re
            if re.search(r';\s+\d', text):
                return True
            if ';' in text and len(text) < 80:
                return True
            if len(text) < 60 and '=' in text:
                return True
            words = text.split()
            if len(words) >= 2 and words[0] in ('short', 'long', 'char', 'unsigned', 'int', 'void',
                                                  'Ptr', 'Handle', 'OSErr', 'OSType', 'Boolean',
                                                  'Str255', 'Str63', 'Str31', 'Str15', 'StringPtr',
                                                  'Fixed', 'Fract', 'Size', 'returns'):
                return True
            if words:
                first_word = words[0]
                is_camel = first_word[0].islower() and any(c.isupper() for c in first_word[1:])
                is_pascal = first_word[0].isupper() and len(first_word) > 2 and any(c.isupper() for c in first_word[2:])
                is_snake = '_' in first_word and any(c.isalpha() for c in first_word)

                has_code_markers = (';' in text or '=' in text or '(' in text or
                                   ')' in text or '{' in text or '}' in text)
                rest_of_text = ' '.join(words[1:]) if len(words) > 1 else ''
                looks_like_list_entry = not has_code_markers and len(rest_of_text) >= 20

                if (is_camel or is_pascal or is_snake) and not looks_like_list_entry:
                    return True
            return False

        inCodeBlock = False
        inCodeExample = False

        for chunkIndex in range(0, len(p.chunk)):
            chunk = p.chunk[chunkIndex]

            # Get text for pattern matching
            processedAssets = assets.readAssetsFromPascalString(chunk.content.raw_bytes, None, self.compressionTokens)
            text = ''.join([a.get('TEXT', '') for a in processedAssets])
            stripped = text.strip()

            # Check for explicit code example delimiters
            if stripped == 'Û':
                if not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
                inCodeExample = True
                continue
            elif stripped == 'ı':
                inCodeExample = False
                if inCodeBlock:
                    outputPage.endCodeBlock()
                    inCodeBlock = False
                continue

            # Inside explicit code example
            if inCodeExample:
                if not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
            else:
                # Outside explicit examples, use heuristics
                has_ref_flag = (chunk.ycoord & CODE_FLAG) != 0 or chunk.unknown == 65535
                isCodeChunk = is_definite_code(stripped) or (has_ref_flag and looks_like_code(stripped))

                if isCodeChunk and not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
                elif not isCodeChunk and inCodeBlock:
                    is_tiny_wrap = False
                    if stripped and len(stripped) < 20:
                        no_spaces = ' ' not in stripped
                        starts_lower = stripped[0].islower()
                        no_sentence_end = stripped[-1] not in '.?!'
                        is_tiny_wrap = no_spaces or starts_lower or (no_sentence_end and len(stripped) < 15)
                    if not is_tiny_wrap:
                        outputPage.endCodeBlock()
                        inCodeBlock = False

            # Check if this chunk is a hyperlink
            linkTarget = None
            if chunk.unknown > 0 and chunk.unknown <= len(hyperlinks):
                targetPageIndex = hyperlinks[chunk.unknown - 1]
                linkTarget = f"{targetPageIndex}.md"

            outputPage.startChunk(linkTarget, inCodeBlock=inCodeBlock)
            for asset in processedAssets:
                outputPage.addAsset(chunk.xcoord, chunk.ycoord & ~CODE_FLAG, asset)
            outputPage.endChunk()

        # Close any remaining code block
        if inCodeBlock:
            outputPage.endCodeBlock()

        return outputPage.generateMarkdown()

    def renderIndexMarkdown(self, pathPrefix):
        """Render the database index page as Markdown."""
        outputPage = md_module.Markdown(self.fontMapper, self.imageProvider)

        if self.name:
            outputPage.addTitle(self.name)

        listOfLinks = []

        for pageIndex in range(0, len(self.pages)):
            title = self.pages.get(pageIndex, '') if isinstance(self.pages, dict) else (
                self.pages[pageIndex] if pageIndex < len(self.pages) else '')
            # Skip pages with empty titles (graphical index pages)
            if not title:
                continue
            link = {'INDEX': pageIndex, 'TEXT': title}
            listOfLinks.append(link)

        outputPage.addListOfLinks(pathPrefix, listOfLinks, static=True)
        return outputPage.generateMarkdown()
