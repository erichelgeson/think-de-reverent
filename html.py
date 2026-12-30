import domonic
import os
import json


class HTML:

    def __init__(self, fontMapper, imageProvider, depth=0, crossref=None, current_db=None, static=False, backlinks=None):
        self.fontMapper = fontMapper
        self.imageProvider = imageProvider
        self.crossref = crossref  # Cross-database reference index
        self.current_db = current_db  # Current database name
        self.static = static  # Static HTML mode
        self.backlinks = backlinks or []  # List of (page_index, title) linking to this page
        self.site = domonic.html()
        self.currentChunk = None
        self.currentChunkIsSeparator = True

        head = self.site.createElement('head')
        # Use standard HTML5 charset declaration
        meta_charset = self.site.createElement('meta')
        meta_charset.setAttribute('charset', 'utf-8')
        head.append(meta_charset)
        # Viewport meta tag for mobile responsiveness
        meta_viewport = self.site.createElement('meta')
        meta_viewport.setAttribute('name', 'viewport')
        meta_viewport.setAttribute('content', 'width=device-width, initial-scale=1')
        head.append(meta_viewport)
        self.site.append(head)

        style = self.site.createElement('style')
        head.append(style)

        styleText = self.site.createTextNode(self.generateCSS())
        style.append(styleText)

        self.body = self.site.createElement('body')
        self.site.append(self.body)

        self.container = self.site.createElement('div')
        self.container.setAttribute('class', 'container')
        self.body.append(self.container)

    def generateCSS(self):
        s = '''
body {
    background-color: #555;
    margin: 0;
    padding: 20px;
}
.container {
    background-color: white;
    max-width: 800px;
    margin: 0 auto;
    padding: 20px 30px;
    font-family: Arial, sans-serif;
    font-size: 16px;
    line-height: 1.5;
}
.chunk {
    margin-bottom: 0;
    white-space: pre-wrap;
    tab-size: 20;
    -moz-tab-size: 20;
}
table.aligned-table {
    border-collapse: collapse;
    margin: 0.25em 0 0.5em 0;
}
table.aligned-table td {
    padding: 1px 16px 1px 0;
    vertical-align: top;
}
table.aligned-table td.col-right {
    text-align: right;
    white-space: nowrap;
}
table.aligned-table td.col-left {
    text-align: left;
    white-space: nowrap;
}
table.aligned-table td.col-mid {
    white-space: nowrap;
}
table.aligned-table td.col-last {
    padding-right: 0;
}
.code-block {
    background-color: #f5f5f5;
    border: 1px solid #ddd;
    border-radius: 4px;
    padding: 12px 15px;
    margin: 15px 0;
    font-family: 'Monaco', 'Menlo', 'Consolas', monospace;
    font-size: 13px;
    line-height: 1.5;
    overflow-x: auto;
}
.code-block .chunk {
    margin-bottom: 0.25em;
}
h1 {
    margin-top: 0;
    margin-bottom: 20px;
    color: #333;
    font-size: 24px;
}
.nav {
    background-color: #f0f0f0;
    padding: 10px 15px;
    margin: -20px -30px 20px -30px;
    border-bottom: 1px solid #ccc;
}
.nav a {
    color: #0066cc;
    text-decoration: none;
    margin-right: 5px;
}
.nav a:hover {
    text-decoration: underline;
}
.breadcrumb {
    font-size: 14px;
}
.breadcrumb a {
    color: #0066cc;
}
.breadcrumb .separator {
    color: #666;
    margin: 0 5px;
}
ul.directory {
    list-style: none;
    padding: 0;
}
ul.directory li {
    padding: 8px 0;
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
ul.index {
    list-style: none;
    padding: 0;
    column-count: 2;
    column-gap: 30px;
}
ul.index li {
    padding: 4px 0;
    break-inside: avoid;
}
ul.index a {
    color: #0066cc;
    text-decoration: none;
}
ul.index a:hover {
    text-decoration: underline;
}
a.pagelink {
    color: #0066cc;
    text-decoration: none;
}
a.pagelink:hover {
    text-decoration: underline;
}
a.crossref {
    color: inherit;
    text-decoration: inherit;
}
a.crossref:hover {
    background-color: #e8f4ff;
}
.static-nav {
    background-color: #f0f0f0;
    padding: 10px 15px;
    margin: -20px -30px 20px -30px;
    border-bottom: 1px solid #ccc;
    display: flex;
    justify-content: space-between;
    align-items: center;
}
.static-nav .nav-links {
    font-size: 14px;
}
.static-nav .nav-links a {
    color: #0066cc;
    text-decoration: none;
    margin-right: 15px;
}
.static-nav .nav-links a:hover {
    text-decoration: underline;
}
.static-nav .search-link {
    font-size: 14px;
}
.static-nav .search-link a {
    color: #0066cc;
    text-decoration: none;
}
.page-title {
    font-size: 20px;
    font-weight: bold;
    margin-bottom: 15px;
    color: #333;
}
.search-box {
    position: relative;
    flex-grow: 1;
    max-width: 400px;
    margin: 0 20px;
}
.search-box input {
    width: 100%;
    padding: 8px 12px;
    font-size: 14px;
    border: 1px solid #ccc;
    border-radius: 4px;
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
    border-radius: 0 0 4px 4px;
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
    padding: 8px 12px;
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
    font-size: 11px;
    margin-top: 2px;
}
.search-result .highlight {
    background-color: #fff3cd;
    font-weight: bold;
}
ul.index-entries {
    list-style: none;
    padding: 0;
    margin: 0 0 20px 0;
    background-color: #f8f8f8;
    border: 1px solid #ddd;
    padding: 10px 15px;
}
ul.index-entries li {
    padding: 4px 0;
}
ul.index-entries a {
    color: #0066cc;
    text-decoration: none;
}
ul.index-entries a:hover {
    text-decoration: underline;
}
img {
    max-width: 100%;
    height: auto;
    display: block;
    margin: 10px 0;
}
.backlinks {
    margin-top: 30px;
    padding-top: 15px;
    border-top: 1px solid #ddd;
    font-size: 13px;
    color: #666;
}
.backlinks-title {
    font-weight: bold;
    margin-bottom: 8px;
    color: #444;
}
.backlinks-list {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 16px;
    list-style: none;
    padding: 0;
    margin: 0;
}
.backlinks-list a {
    color: #0066cc;
    text-decoration: none;
}
.backlinks-list a:hover {
    text-decoration: underline;
}
.trap-index {
    column-count: 2;
    column-gap: 30px;
    margin: 0;
    padding: 0;
}
.trap-index dt {
    font-family: Monaco, "Courier New", monospace;
    font-weight: bold;
    margin-top: 12px;
    break-inside: avoid;
}
.trap-index dt a {
    color: #0066cc;
    text-decoration: none;
}
.trap-index dt a:hover {
    text-decoration: underline;
}
.trap-index dd {
    margin: 2px 0 0 0;
    color: #666;
    font-size: 0.9em;
    break-inside: avoid;
}
/* Tablet styles */
@media (max-width: 800px) {
    .trap-index {
        column-count: 1;
    }
    ul.index {
        column-count: 1;
    }
    .static-nav {
        flex-wrap: wrap;
        gap: 10px;
    }
    .search-box {
        order: 3;
        max-width: 100%;
        width: 100%;
        margin: 10px 0 0 0;
    }
}

/* Mobile styles */
@media (max-width: 600px) {
    body {
        padding: 0;
    }
    .container {
        padding: 15px;
        border-radius: 0;
    }
    h1 {
        font-size: 20px;
    }
    .nav {
        margin: -15px -15px 15px -15px;
        padding: 10px;
    }
    .static-nav {
        margin: -15px -15px 15px -15px;
        padding: 10px;
        flex-direction: column;
        align-items: stretch;
    }
    .static-nav .nav-links {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
    }
    .static-nav .nav-links a {
        margin-right: 0;
    }
    .search-box {
        margin: 10px 0 0 0;
    }
    .search-results {
        max-height: 300px;
    }
    .breadcrumb {
        font-size: 13px;
        word-break: break-word;
    }
    .page-title {
        font-size: 18px;
    }
    ul.directory li {
        padding: 12px 0;
    }
    ul.directory a {
        font-size: 15px;
    }
    ul.index-entries {
        padding: 8px 12px;
    }
    .code-block {
        padding: 10px;
        font-size: 12px;
        margin: 10px -15px;
        border-radius: 0;
        border-left: none;
        border-right: none;
    }
    .backlinks {
        font-size: 12px;
    }
    .backlinks-list {
        gap: 6px 12px;
    }
    .chunk {
        word-wrap: break-word;
        overflow-wrap: break-word;
        margin-left: 0 !important;
    }
    table.aligned-table {
        margin-left: 0 !important;
    }
}

/* Very small screens */
@media (max-width: 400px) {
    .container {
        padding: 10px;
    }
    h1 {
        font-size: 18px;
    }
    .nav, .static-nav {
        margin: -10px -10px 10px -10px;
    }
    .code-block {
        margin: 10px -10px;
        font-size: 11px;
    }
}
'''
        for id in range(0, self.fontMapper.count()):
            style = self.fontMapper.get(id)
            s += '.style{} {{\n'.format(id)
            s += '\tfont-family: {};\n'.format(style['FONT'])
            # Scale up font sizes from original Mac 72dpi to modern screens
            scaled_size = max(11, round(style['SIZE'] * 1.4, 1))
            s += '\tfont-size: {}px;\n'.format(scaled_size)

            if 'BOLD' in style:
                s += '\tfont-weight: bold;\n'

            if 'ITALIC' in style:
                s += '\tfont-style: italic;\n'

            if 'UNDERLINED' in style:
                s += '\ttext-decoration: underline;\n'

            if 'OUTLINED' in style:
                s += '\t-webkit-text-stroke: 0.5px currentColor;\n'

            if 'SHADOWED' in style:
                s += '\ttext-shadow: 1px 1px 1px #999;\n'

            if 'CONDENSED' in style:
                s += '\tletter-spacing: -0.04em;\n'

            if 'EXTENDED' in style:
                s += '\tletter-spacing: 0.08em;\n'

            s += '}\n'
        return s

    def getTextElementFromAsset(self, asset, pathPrefix=''):
        text_content = asset['TEXT']
        styleIndex = asset['STYLE']

        # Relative horizontal pixel skip (0x81-0xBF): render exact scaled width
        if 'PIXELS' in asset:
            px = max(4, int(asset['PIXELS'] * 1.4))
            span = domonic.span(_class='pskip', _style=f'display:inline-block;width:{px}px;')
            span.append(self.site.createTextNode(' '))
            return span

        span = domonic.span(_class="style{}".format(styleIndex))

        def make_node(txt):
            if asset.get('SUBSCRIPT'):
                sub = self.site.createElement('sub')
                sub.append(self.site.createTextNode(txt))
                return sub
            return self.site.createTextNode(txt)

        # 1. Explicit intra-database hyperlink from Page.hyperlink_list
        link_page = asset.get('LINK')
        if link_page is not None and link_page != 0xFFFF:
            href = f'{link_page}.html' if self.static else f'{pathPrefix}/{link_page}'
            link = domonic.a(_href=href, _class='pagelink')
            link.append(make_node(text_content))
            span.append(link)
            return span

        # 2. Cross-reference lookup (for 0xFFFF external links or known API names)
        lookup_text = text_content.strip()
        crossref_url = None
        if self.crossref and lookup_text:
            crossref_url = self.crossref.get_link_url(lookup_text, self.current_db, self.static)

        if crossref_url:
            link = domonic.a(_href=crossref_url, _class='crossref')
            link.append(make_node(text_content))
            span.append(link)
        else:
            span.append(make_node(text_content))

        return span

    def getImageElement(self, asset):
        imageIndex = asset['IMAGE']
        width = asset['WIDTH']

        im = self.imageProvider.getImageData(imageIndex)

        if im is None:
            span = domonic.span()
            span.append(self.site.createTextNode('[Missing image]'))
            return span

        # Handle vector PICT with extracted text
        if im.get('type') == 'vector_text':
            pre = self.site.createElement('pre')
            pre.setAttribute('style', 'background-color: #f5f5f5; padding: 10px; border: 1px solid #ddd; font-size: 11px; overflow-x: auto; white-space: pre-wrap;')
            pre.append(self.site.createTextNode(im['text']))
            return pre

        imageNode = domonic.img(_src=f'data:image/png;base64,{im["base64"]}')
        if width > 0:
            imageNode.setAttribute('width', str(width))

        return imageNode

    def addNav(self, pathPrefix, title=None):
        nav = self.site.createElement('div')
        nav.setAttribute('class', 'nav')

        breadcrumb = self.site.createElement('div')
        breadcrumb.setAttribute('class', 'breadcrumb')

        segments = [s for s in pathPrefix.split('/') if s]

        rootLink = domonic.a(_href='/')
        rootLink.append(self.site.createTextNode('Root'))
        breadcrumb.append(rootLink)

        currentPath = ''
        for i, segment in enumerate(segments):
            sep = domonic.span(_class='separator')
            sep.append(self.site.createTextNode('/'))
            breadcrumb.append(sep)

            currentPath += '/' + segment
            if i < len(segments) - 1 or title is None:
                link = domonic.a(_href=currentPath)
                link.append(self.site.createTextNode(segment))
                breadcrumb.append(link)
            else:
                span = domonic.span()
                span.append(self.site.createTextNode(segment))
                breadcrumb.append(span)

        if title:
            sep = domonic.span(_class='separator')
            sep.append(self.site.createTextNode('/'))
            breadcrumb.append(sep)
            span = domonic.span()
            span.append(self.site.createTextNode(title))
            breadcrumb.append(span)

        nav.append(breadcrumb)
        self.container.append(nav)

    def addTitle(self, title):
        """Add a title heading to the page."""
        h1 = self.site.createElement('h1')
        h1.append(self.site.createTextNode(title))
        self.container.append(h1)

    def addStaticNav(self, db_name):
        """Add navigation bar for static HTML pages with search box."""
        nav = self.site.createElement('div')
        nav.setAttribute('class', 'static-nav')

        # Left side: navigation links
        navLinks = self.site.createElement('div')
        navLinks.setAttribute('class', 'nav-links')

        # Link to all databases
        allDbLink = domonic.a(_href='../index.html')
        allDbLink.append(self.site.createTextNode('All Databases'))
        navLinks.append(allDbLink)

        # Link to database index
        dbIndexLink = domonic.a(_href='index.html')
        dbIndexLink.append(self.site.createTextNode(db_name))
        navLinks.append(dbIndexLink)

        nav.append(navLinks)

        # Center: search box
        searchBox = self.site.createElement('div')
        searchBox.setAttribute('class', 'search-box')
        searchInput = self.site.createElement('input')
        searchInput.setAttribute('type', 'text')
        searchInput.setAttribute('id', 'search-input')
        searchInput.setAttribute('placeholder', 'Search functions, types, managers...')
        searchInput.setAttribute('autocomplete', 'off')
        searchBox.append(searchInput)
        searchResults = self.site.createElement('div')
        searchResults.setAttribute('class', 'search-results')
        searchResults.setAttribute('id', 'search-results')
        searchBox.append(searchResults)
        nav.append(searchBox)

        # Right side: empty for balance
        spacer = self.site.createElement('div')
        spacer.setAttribute('class', 'nav-links')
        nav.append(spacer)

        self.container.append(nav)

    def addPageTitle(self, title):
        """Add a page title (styled first line)."""
        titleDiv = self.site.createElement('div')
        titleDiv.setAttribute('class', 'page-title')
        titleDiv.append(self.site.createTextNode(title))
        self.container.append(titleDiv)

    def addListOfLinks(self, prefix, listOfLinks, static=False):
        ul = domonic.ul(_class='index')

        for index in range(0, len(listOfLinks)):
            link = listOfLinks[index]

            li = domonic.li()
            if static:
                path = '{}.html'.format(link['INDEX'])
            else:
                path = '{}/{}'.format(prefix, link['INDEX'])
            container = domonic.a(_href=path)
            text = self.site.createTextNode(link['TEXT'])
            container.append(text)
            li.append(container)
            ul.append(li)

        self.container.append(ul)

    def addIndexEntries(self, prefix, entries, static=False):
        """Add index entries at the top of a page (for Inside Mac style index pages)."""
        ul = domonic.ul(_class='index-entries')

        for entry in entries:
            li = domonic.li()
            if entry['INDEX'] is not None:
                # This entry links to another page in this database
                if static:
                    path = f"{entry['INDEX']}.html"
                else:
                    path = f"{prefix}/{entry['INDEX']}"
                link = domonic.a(_href=path)
                link.append(self.site.createTextNode(entry['TEXT']))
                li.append(link)
            else:
                # Unlinked entry - try crossref lookup
                crossref_url = None
                if self.crossref:
                    crossref_url = self.crossref.get_link_url(entry['TEXT'], self.current_db, self.static)

                if crossref_url:
                    link = domonic.a(_href=crossref_url, _class='crossref')
                    link.append(self.site.createTextNode(entry['TEXT']))
                    li.append(link)
                else:
                    li.append(self.site.createTextNode(entry['TEXT']))
            ul.append(li)

        self.container.append(ul)

    def startCodeBlock(self):
        """Start a code block wrapper."""
        if not hasattr(self, 'inCodeBlock') or not self.inCodeBlock:
            self.codeBlock = self.site.createElement('div')
            self.codeBlock.setAttribute('class', 'code-block')
            self.container.append(self.codeBlock)
            self.inCodeBlock = True

    def endCodeBlock(self):
        """End the current code block wrapper."""
        if hasattr(self, 'inCodeBlock') and self.inCodeBlock:
            self.inCodeBlock = False
            self.codeBlock = None

    def startChunk(self, linkTarget=None, inCodeBlock=False, xcoord=0, gap_px=0):
        self.currentChunk = self.site.createElement('div')
        self.currentChunk.setAttribute('class', 'chunk')
        styles = []
        if not inCodeBlock and xcoord and xcoord > 10:
            indent_px = int((xcoord - 4) * 1.4)
            styles.append(f'margin-left: {indent_px}px;')
        if not inCodeBlock and gap_px and gap_px > 0:
            styles.append(f'margin-top: {gap_px}px;')
        if styles:
            self.currentChunk.setAttribute('style', ' '.join(styles))
        self.currentLinkTarget = linkTarget
        self.currentChunkIsSeparator = True  # Assume separator until we see non-separator content
        self.chunkInCodeBlock = inCodeBlock

    def _isSeparatorText(self, text):
        """Check if text contains only separator characters (Ò) and whitespace."""
        # Ò is Mac Roman 0xF1, which decodes to Unicode 'Ò' (U+00D2)
        # Also treat " (Mac Roman 0xD2) as separator
        separator_chars = {'Ò', '"', ' ', '\t', '\n', '\r'}
        return all(c in separator_chars for c in text)

    def endChunk(self):
        if self.currentChunk:
            # Determine which container to append to
            target_container = self.container
            if getattr(self, 'chunkInCodeBlock', False) and getattr(self, 'codeBlock', None) is not None:
                target_container = self.codeBlock

            # If chunk contains only separator characters, replace with <hr>
            if self.currentChunkIsSeparator and not self.currentLinkTarget:
                hr = self.site.createElement('hr')
                target_container.append(hr)
            else:
                if self.currentLinkTarget:
                    # Wrap chunk content in an anchor tag
                    link = domonic.a(_href=self.currentLinkTarget, _class='pagelink')
                    # Move all children from chunk to link
                    while self.currentChunk.childNodes:
                        child = self.currentChunk.childNodes[0]
                        self.currentChunk.removeChild(child)
                        link.append(child)
                    self.currentChunk.append(link)
                target_container.append(self.currentChunk)
            self.currentChunk = None
            self.currentLinkTarget = None
            self.currentChunkIsSeparator = True

    def addAlignedTable(self, rows, min_xcoord=0, pathPrefix='', col0_align='right', gap_px=0):
        """Render consecutive tabular chunks as a clean HTML table."""
        table = self.site.createElement('table')
        table.setAttribute('class', 'aligned-table')
        styles = []
        if min_xcoord and min_xcoord > 10:
            indent_px = int((min_xcoord - 4) * 1.4)
            styles.append(f'margin-left: {indent_px}px;')
        if gap_px and gap_px > 0:
            styles.append(f'margin-top: {gap_px}px;')
        if styles:
            table.setAttribute('style', ' '.join(styles))

        max_cols = max(len(r) for r in rows)
        for cols in rows:
            tr = self.site.createElement('tr')
            for ci in range(max_cols):
                td = self.site.createElement('td')
                if ci == 0:
                    td.setAttribute('class', 'col-right' if col0_align == 'right' else 'col-left')
                elif ci < max_cols - 1:
                    td.setAttribute('class', 'col-mid')
                else:
                    td.setAttribute('class', 'col-last')
                if ci < len(cols):
                    for asset in cols[ci]:
                        if 'TEXT' in asset and asset['TEXT']:
                            td.append(self.getTextElementFromAsset(asset, pathPrefix=pathPrefix))
                        elif 'IMAGE' in asset:
                            td.append(self.getImageElement(asset))
                tr.append(td)
            table.append(tr)

        self.container.append(table)

    def addAsset(self, x, y, asset, pathPrefix=''):
        if self.currentChunk is None:
            self.startChunk()

        if asset.get('HR'):
            # Horizontal rule (0xF1 opcode): if chunk already has content, append <hr>
            if not self.currentChunkIsSeparator:
                self.currentChunk.append(self.site.createElement('hr'))
            return

        if 'TEXT' in asset:
            # Skip empty text assets
            if not asset['TEXT']:
                return
            self.currentChunkIsSeparator = False
            self.currentChunk.append(self.getTextElementFromAsset(asset, pathPrefix=pathPrefix))

        if 'IMAGE' in asset:
            self.currentChunkIsSeparator = False
            self.currentChunk.append(self.getImageElement(asset))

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

        footer = self.site.createElement('div')
        footer.setAttribute('class', 'backlinks')

        title = self.site.createElement('div')
        title.setAttribute('class', 'backlinks-title')
        title.append(self.site.createTextNode(f'Referenced by ({total_count}):'))
        footer.append(title)

        ul = self.site.createElement('ul')
        ul.setAttribute('class', 'backlinks-list')

        # Add internal backlinks (same database)
        for page_idx, page_title in sorted(internal, key=lambda x: x[1]):
            li = self.site.createElement('li')
            if self.static:
                href = f'{page_idx}.html'
            else:
                href = f'/{self.current_db}/{page_idx}'
            link = domonic.a(_href=href)
            link.append(self.site.createTextNode(page_title))
            li.append(link)
            ul.append(li)

        # Add external backlinks (cross-database)
        from dump import sanitize_filename
        for source_db, source_page, source_title in sorted(external, key=lambda x: (x[0], x[2])):
            li = self.site.createElement('li')
            safe_db_name = sanitize_filename(source_db)
            if self.static:
                href = f'../{safe_db_name}/{source_page}.html'
            else:
                href = f'/{source_db}/{source_page}'
            link = domonic.a(_href=href)
            # Show sanitized database name for external refs
            display_text = f'{source_title} ({safe_db_name})'
            link.append(self.site.createTextNode(display_text))
            li.append(link)
            ul.append(li)

        footer.append(ul)
        self.container.append(footer)

    def startDefinitionList(self):
        """Start a definition list for trap/function index entries."""
        self.defList = self.site.createElement('dl')
        self.defList.setAttribute('class', 'trap-index')
        self.container.append(self.defList)

    def endDefinitionList(self):
        """End the current definition list."""
        self.defList = None

    def addDefinitionEntry(self, name, description, link_url=None):
        """Add a definition entry (dt/dd pair) to the definition list.

        Args:
            name: The term name (trap/function name)
            description: Description of the function
            link_url: Optional URL to link the name to
        """
        if not hasattr(self, 'defList') or self.defList is None:
            return

        # Create dt (term) element
        dt = self.site.createElement('dt')
        if link_url:
            link = domonic.a(_href=link_url)
            link.append(self.site.createTextNode(name))
            dt.append(link)
        else:
            dt.append(self.site.createTextNode(name))
        self.defList.append(dt)

        # Create dd (definition) element
        if description:
            dd = self.site.createElement('dd')
            dd.append(self.site.createTextNode(description))
            self.defList.append(dd)

    def generateHTML(self):
        self.endChunk()

        # Add backlinks footer
        self.addBacklinks()

        # Add search JavaScript for static mode
        if self.static:
            script = self.site.createElement('script')
            script.append(self.site.createTextNode(self._generateSearchJS()))
            self.body.append(script)

        return '<!DOCTYPE html>\n' + self.site.toString()

    def _generateSearchJS(self):
        """Generate JavaScript for the search functionality."""
        return '''
let crossrefData = null;

const searchInput = document.getElementById('search-input');
const searchResults = document.getElementById('search-results');
let selectedIndex = -1;
let currentResults = [];

// Load crossref data on first search
async function loadCrossrefData() {
    if (crossrefData !== null) return;
    try {
        const response = await fetch('../crossref.json');
        crossrefData = await response.json();
    } catch (e) {
        crossrefData = [];
        console.error('Failed to load crossref.json:', e);
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function highlightMatch(text, query) {
    if (!query) return escapeHtml(text);
    const escaped = escapeHtml(text);
    const regex = new RegExp('(' + query.replace(/[.*+?^${}()|[\\]\\\\]/g, '\\\\$&') + ')', 'gi');
    return escaped.replace(regex, '<span class="highlight">$1</span>');
}

async function search(query) {
    if (!query || query.length < 2) {
        searchResults.classList.remove('visible');
        currentResults = [];
        return;
    }

    await loadCrossrefData();

    const lowerQuery = query.toLowerCase();
    currentResults = crossrefData.filter(item =>
        item.name.toLowerCase().includes(lowerQuery)
    ).slice(0, 50);

    currentResults.sort((a, b) => {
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
    });

    if (currentResults.length === 0) {
        searchResults.innerHTML = '<div class="search-result"><span class="name">No results found</span></div>';
    } else {
        searchResults.innerHTML = currentResults.map((item, idx) => `
            <div class="search-result${idx === selectedIndex ? ' selected' : ''}" data-index="${idx}">
                <div class="name">${highlightMatch(item.name, query)}</div>
                <div class="location">${escapeHtml(item.db)}</div>
            </div>
        `).join('');
    }

    searchResults.classList.add('visible');
    selectedIndex = -1;
}

function navigateToResult(index) {
    if (index >= 0 && index < currentResults.length) {
        const item = currentResults[index];
        window.location.href = '../' + encodeURIComponent(item.db) + '/' + item.page + '.html';
    }
}

function updateSelection() {
    const items = searchResults.querySelectorAll('.search-result');
    items.forEach((item, idx) => {
        item.classList.toggle('selected', idx === selectedIndex);
    });
    if (selectedIndex >= 0 && items[selectedIndex]) {
        items[selectedIndex].scrollIntoView({ block: 'nearest' });
    }
}

searchInput.addEventListener('input', (e) => {
    search(e.target.value);
});

searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (selectedIndex < currentResults.length - 1) {
            selectedIndex++;
            updateSelection();
        }
    } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (selectedIndex > 0) {
            selectedIndex--;
            updateSelection();
        }
    } else if (e.key === 'Enter') {
        e.preventDefault();
        if (selectedIndex >= 0) {
            navigateToResult(selectedIndex);
        } else if (currentResults.length > 0) {
            navigateToResult(0);
        }
    } else if (e.key === 'Escape') {
        searchResults.classList.remove('visible');
        selectedIndex = -1;
    }
});

searchResults.addEventListener('click', (e) => {
    const result = e.target.closest('.search-result');
    if (result && result.dataset.index !== undefined) {
        navigateToResult(parseInt(result.dataset.index));
    }
});

document.addEventListener('click', (e) => {
    if (!e.target.closest('.search-box')) {
        searchResults.classList.remove('visible');
    }
});

searchInput.addEventListener('focus', () => {
    if (searchInput.value.length >= 2) {
        search(searchInput.value);
    }
});
'''
