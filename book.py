import kaitaistruct
import os
import html
import page
import assets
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

    def renderPage(self, pageIndex, pathPrefix, debug=False, static=False, crossref=None, crossref_json=None):
        start, end = self.pageOffsets[pageIndex]
        if debug:
            print(f"  Page {pageIndex}: offset {start}-{end} ({end-start} bytes), data fork size: {len(self.data)}")
        pageData = self.data[start:end]
        p = page.Page(kaitaistruct.KaitaiStream(kaitaistruct.BytesIO(pageData)))

        pageTitle = self.pages[pageIndex] if pageIndex < len(self.pages) else f"Page {pageIndex}"

        outputPage = html.HTML(self.fontMapper, self.imageProvider, depth=1,
                               crossref=crossref, current_db=self.name, static=static,
                               crossref_json=crossref_json)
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

        # Pre-process chunks to detect code blocks
        codeBlockChunks = set()

        def is_code_line(text):
            """Check if a line looks like code (function sig, param def, etc.)."""
            text_lower = text.lower()
            # #include line
            if text.startswith('#include'):
                return True
            # Return type keywords at start of line (function signature)
            type_keywords = ('void ', 'ostype ', 'oserr ', 'long ', 'short ', 'boolean ',
                           'handle ', 'ptr ', 'size ', 'fixed ', 'fract ', 'extended ')
            if any(text_lower.startswith(kw) for kw in type_keywords):
                return True
            # Parameter definition: "TypeName paramName ; description" - has " ; "
            if ' ; ' in text or '\t; ' in text:
                return True
            # Returns line with formal syntax: "returns TypeName;" or "Returns: type"
            # But NOT prose like "Returns: a Boolean value indicating..."
            if text_lower.startswith('returns:'):
                # Check what follows the colon
                after_colon = text[8:].strip().lower()
                # Prose patterns: starts with article, long description
                if after_colon.startswith('a ') or after_colon.startswith('an ') or after_colon.startswith('the '):
                    return False
                # Short type name is code
                if len(after_colon.split()[0]) < 20 if after_colon else True:
                    return True
                return False
            if text_lower.startswith('returns '):
                # Formal returns have semicolon: "returns Error Code; 0=no error"
                if ';' in text:
                    return True
            return False

        def is_code_end(text):
            """Check if this line should end a code block."""
            text_lower = text.lower()
            if text_lower.startswith('returns:'):
                # Only end if it's a formal Returns: type (not prose)
                after_colon = text[8:].strip().lower()
                if after_colon.startswith('a ') or after_colon.startswith('an ') or after_colon.startswith('the '):
                    return False
                return True
            if text_lower.startswith('returns ') and ';' in text:
                return True
            return False

        # First pass: mark all code lines
        inCodeBlock = False
        codeBlockStartChunk = -1

        for chunkIndex in range(0, len(p.chunk)):
            chunk = p.chunk[chunkIndex]
            processedAssets = assets.readAssetsFromPascalString(chunk.content.raw_bytes, None, self.compressionTokens)
            text = ''.join([a.get('TEXT', '') for a in processedAssets]).strip()

            if is_code_line(text):
                if not inCodeBlock:
                    inCodeBlock = True
                    codeBlockStartChunk = chunkIndex
                codeBlockChunks.add(chunkIndex)
                # End code block after "returns" line
                if is_code_end(text):
                    inCodeBlock = False
            elif inCodeBlock and len(text) < 20:
                # Short continuation line
                codeBlockChunks.add(chunkIndex)
            else:
                # Non-code line - end current code block
                inCodeBlock = False

        # Reset for actual rendering
        inCodeBlock = False

        for chunkIndex in range(0, len(p.chunk)):
            chunk = p.chunk[chunkIndex]

            # Check if entering/exiting code block
            wasInCodeBlock = inCodeBlock
            if chunkIndex in codeBlockChunks:
                if not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
            else:
                if inCodeBlock:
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
            # Use raw bytes to preserve control codes for compression token expansion
            # Each chunk starts fresh with style 0 - styles don't carry across lines
            processedAssets = assets.readAssetsFromPascalString(chunk.content.raw_bytes, None, self.compressionTokens)

            for asset in processedAssets:
                outputPage.addAsset(chunk.xcoord, chunk.ycoord, asset)
            outputPage.endChunk()

        # Close any remaining code block
        if inCodeBlock:
            outputPage.endCodeBlock()

        return outputPage.generateHTML()

    def renderIndex(self, pathPrefix, static=False, crossref_json=None):
        outputPage = html.HTML(self.fontMapper, self.imageProvider, crossref_json=crossref_json)
        if static:
            outputPage.addStaticNav(self.name)
        else:
            outputPage.addNav(pathPrefix)

        if self.name:
            outputPage.addTitle(self.name)

        listOfLinks = []

        for pageIndex in range(0, len(self.pages)):
            title = self.pages[pageIndex]
            link = {'INDEX': pageIndex, 'TEXT': title}
            listOfLinks.append(link)

        outputPage.addListOfLinks(pathPrefix, listOfLinks, static=static)
        return outputPage.generateHTML()
