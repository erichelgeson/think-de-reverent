import kaitaistruct
import os
import re
import html
import markdown as md_module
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
        processed = assets.readAssetsFromPascalString(data, None, self.compressionTokens)
        return ''.join(asset['TEXT'] for asset in processed if 'TEXT' in asset)

    def _parsePage(self, pageIndex, debug=False):
        start, end = self.pageOffsets[pageIndex]
        if debug:
            print(f"  Page {pageIndex}: offset {start}-{end} ({end-start} bytes), data fork size: {len(self.data)}")
        pageData = self.data[start:end]
        return page.Page(kaitaistruct.KaitaiStream(kaitaistruct.BytesIO(pageData)))

    def _getEffectivePageTitle(self, pageIndex, p):
        pageTitle = self.pages.get(pageIndex, '') if isinstance(self.pages, dict) else (
            self.pages[pageIndex] if pageIndex < len(self.pages) else '')
        if not pageTitle and hasattr(p, 'title') and getattr(p.title, 'raw_bytes', b''):
            pageTitle = self._expandTokensInText(p.title.raw_bytes).strip()
        return pageTitle or f"Page {pageIndex}"

    def _isChunkMonospace(self, processedAssets):
        """Return True if all non-whitespace text assets in the chunk use a monospace font."""
        has_text = False
        for a in processedAssets:
            if 'TEXT' in a and a['TEXT'].strip():
                has_text = True
                if not self.fontMapper.isMonospaceStyle(a.get('STYLE', 0)):
                    return False
        return has_text

    def _renderChunks(self, p, outputPage, pathPrefix):
        """Shared chunk rendering loop for both HTML and Markdown outputs."""
        hyperlinks = p.hyperlink_list if hasattr(p, 'hyperlink_list') else []
        link_iter = iter(hyperlinks)

        inCodeBlock = False
        inExplicitCode = False  # 0xF3 00 ... 0xF5 00 explicit code example block

        for chunk in p.chunk:
            processedAssets = assets.readAssetsFromPascalString(
                chunk.content.raw_bytes,
                None,
                self.compressionTokens,
                fontMapper=self.fontMapper,
                linkIterator=link_iter,
                hasLinks=getattr(chunk, 'has_links', False),
            )

            # Check for explicit 0xF3 / 0xF5 code example delimiters
            has_code_start = any(a.get('CODE_START') for a in processedAssets)
            has_code_end = any(a.get('CODE_END') for a in processedAssets)
            content_assets = [a for a in processedAssets if not a.get('CODE_START') and not a.get('CODE_END')]

            if has_code_start:
                if not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
                inExplicitCode = True

            if has_code_end and not content_assets:
                inExplicitCode = False
                if inCodeBlock:
                    outputPage.endCodeBlock()
                    inCodeBlock = False
                continue

            if not content_assets:
                # Pure delimiter chunk (e.g., standalone 0xF3 00)
                continue

            if not inExplicitCode:
                # Outside explicit 0xF3..0xF5 blocks, use monospace font (Monaco/Courier)
                # from FInf as the authoritative signal for code lines.
                is_mono = self._isChunkMonospace(content_assets)
                if is_mono and not inCodeBlock:
                    outputPage.startCodeBlock()
                    inCodeBlock = True
                elif not is_mono and inCodeBlock:
                    outputPage.endCodeBlock()
                    inCodeBlock = False

            outputPage.startChunk(None, inCodeBlock=inCodeBlock)
            for asset in content_assets:
                outputPage.addAsset(chunk.xcoord, chunk.ycoord, asset, pathPrefix=pathPrefix)
            outputPage.endChunk()

            if has_code_end:
                inExplicitCode = False
                if inCodeBlock:
                    outputPage.endCodeBlock()
                    inCodeBlock = False

        if inCodeBlock:
            outputPage.endCodeBlock()

    def _buildIndexLinks(self, p):
        indexLinks = []
        if hasattr(p.title, 'index_entries') and p.title.index_entries:
            for entry in p.title.index_entries:
                raw_data = entry.get('raw_bytes', entry['text'])
                expandedText = self._expandTokensInText(raw_data)
                if expandedText.strip() == '/':
                    continue
                indexLinks.append({
                    'INDEX': entry['index'] if entry['index'] != 0xFFFF else None,
                    'TEXT': expandedText,
                })
        return indexLinks

    def renderPage(self, pageIndex, pathPrefix, debug=False, static=False, crossref=None, backlinks=None):
        p = self._parsePage(pageIndex, debug=debug)
        pageTitle = self._getEffectivePageTitle(pageIndex, p)

        outputPage = html.HTML(self.fontMapper, self.imageProvider, depth=1,
                               crossref=crossref, current_db=self.name, static=static,
                               backlinks=backlinks)
        if static:
            outputPage.addStaticNav(self.name)
            outputPage.addPageTitle(pageTitle)
        else:
            outputPage.addNav(pathPrefix, pageTitle)

        indexLinks = self._buildIndexLinks(p)
        if indexLinks:
            outputPage.addIndexEntries(pathPrefix, indexLinks, static=static)

        self._renderChunks(p, outputPage, pathPrefix)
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
        for pageIndex in range(0, len(self.pageOffsets)):
            title = self.pages.get(pageIndex, '') if isinstance(self.pages, dict) else (
                self.pages[pageIndex] if pageIndex < len(self.pages) else '')
            if not title:
                # Fall back to page header title (e.g. "Traps A-Z" on page 0)
                try:
                    p = self._parsePage(pageIndex)
                    title = self._expandTokensInText(p.title.raw_bytes).strip()
                except Exception:
                    title = ''
            if not title:
                continue
            listOfLinks.append({'INDEX': pageIndex, 'TEXT': title})

        outputPage.addListOfLinks(pathPrefix, listOfLinks, static=static)
        return outputPage.generateHTML()

    def renderPageMarkdown(self, pageIndex, pathPrefix, debug=False, crossref=None, backlinks=None):
        """Render a page as Markdown for LLM consumption."""
        p = self._parsePage(pageIndex, debug=debug)
        pageTitle = self._getEffectivePageTitle(pageIndex, p)

        outputPage = md_module.Markdown(self.fontMapper, self.imageProvider,
                                        crossref=crossref, current_db=self.name,
                                        backlinks=backlinks)
        outputPage.addPageTitle(pageTitle)

        indexLinks = self._buildIndexLinks(p)
        if indexLinks:
            outputPage.addIndexEntries(pathPrefix, indexLinks, static=True)

        self._renderChunks(p, outputPage, pathPrefix)
        return outputPage.generateMarkdown()

    def renderIndexMarkdown(self, pathPrefix):
        """Render the database index page as Markdown."""
        outputPage = md_module.Markdown(self.fontMapper, self.imageProvider)

        if self.name:
            outputPage.addTitle(self.name)

        listOfLinks = []
        for pageIndex in range(0, len(self.pageOffsets)):
            title = self.pages.get(pageIndex, '') if isinstance(self.pages, dict) else (
                self.pages[pageIndex] if pageIndex < len(self.pages) else '')
            if not title:
                try:
                    p = self._parsePage(pageIndex)
                    title = self._expandTokensInText(p.title.raw_bytes).strip()
                except Exception:
                    title = ''
            if not title:
                continue
            listOfLinks.append({'INDEX': pageIndex, 'TEXT': title})

        outputPage.addListOfLinks(pathPrefix, listOfLinks, static=True)
        return outputPage.generateMarkdown()
