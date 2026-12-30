from io import BytesIO

# Classic Mac Chicago/System UI glyph bytes (0x11-0x14) that appear literally
# in documentation text (e.g., keyboard shortcuts like ⌘O).
MAC_UI_GLYPHS = {
    0x11: '⌘',  # Command key
    0x12: '✓',  # Checkmark
    0x13: '◆',  # Diamond
    0x14: '',  # Apple logo
}

# Font-specific glyph mapping: MacRoman bytes used as decorative versions of
# standard ASCII letters in THINK Reference fonts (when escaped with 0xFF).
FONT_GLYPH_MAP = {
    0xA7: ord('B'),  # ß → B
    0xA3: ord('L'),  # £ → L
}


def readAssetsFromPascalString(data, lastStyle, compressionTokens,
                               fontMapper=None, linkIterator=None, hasLinks=False):
    """Parse rich-text assets from a THINK Reference Pascal string.

    Args:
        data: Raw bytes (preferred) or a MacRoman-decoded string.
        lastStyle: Initial style index (defaults to 0 if None).
        compressionTokens: List of CpTk compression token strings.
        fontMapper: Optional FontMapper used to detect hyperlink styles (face & 0x0080).
        linkIterator: Optional iterator yielding page indices from Page.hyperlink_list.
        hasLinks: Whether the containing chunk has the hyperlink flag (ycoord_raw < 0).

    Returns:
        List of asset dicts, each with one of:
          - {'TEXT': str, 'STYLE': int, 'LINK': int|None, 'SUBSCRIPT': bool}
          - {'IMAGE': int, 'WIDTH': int, 'XOFFSETCHARS': int}
          - {'HR': True}
          - {'CODE_START': True}
          - {'CODE_END': True}
    """
    if isinstance(data, bytes):
        buffer = data
    elif isinstance(data, bytearray):
        buffer = bytes(data)
    else:
        buffer = data.encode('mac_roman')

    byteLen = len(buffer)
    if byteLen == 0:
        return []

    output = []
    bytearr = bytearray()
    xOffsetInCharacters = 0
    currentStyle = lastStyle if lastStyle is not None else 0
    currentLink = None
    inLinkStyle = False
    inSubscript = False
    sawPixelSkip = False

    def flush_text():
        nonlocal bytearr
        if bytearr:
            text = bytearr.decode('mac_roman', errors='replace').replace('\xa0', ' ')
            if text:
                asset = {'TEXT': text, 'STYLE': currentStyle}
                if currentLink is not None:
                    asset['LINK'] = currentLink
                if inSubscript:
                    asset['SUBSCRIPT'] = True
                output.append(asset)
            bytearr = bytearray()

    i = 0
    while i < byteLen:
        b = buffer[i]
        i += 1

        if b == 0xF0:
            # 0xF0 <u16be img_id> <u16be width>: Inline PICT image
            flush_text()
            if i + 4 <= byteLen:
                imageId = (buffer[i] << 8) | buffer[i + 1]
                width = (buffer[i + 2] << 8) | buffer[i + 3]
                i += 4
                # Valid Mac PICT resource IDs are positive (< 0x8000)
                if imageId < 0x8000:
                    output.append({
                        'IMAGE': imageId,
                        'WIDTH': width,
                        'XOFFSETCHARS': xOffsetInCharacters,
                    })
            else:
                i = byteLen

        elif b == 0xF1:
            # 0xF1 <u8 flags> <u16be width>: Horizontal rule / divider
            flush_text()
            i = min(byteLen, i + 3)
            output.append({'HR': True})

        elif b == 0xF2:
            # 0xF2: Subscript start (e.g. Apple II<sub>GS</sub>)
            flush_text()
            inSubscript = True

        elif b == 0xF4:
            # 0xF4: Subscript end
            flush_text()
            inSubscript = False

        elif b == 0xF3:
            # 0xF3 <u8>: Start explicit code example block
            flush_text()
            if i < byteLen:
                i += 1
            output.append({'CODE_START': True})

        elif b == 0xF5:
            # 0xF5 <u8>: End explicit code example block
            flush_text()
            if i < byteLen:
                i += 1
            output.append({'CODE_END': True})

        elif 0xFB <= b <= 0xFE:
            # 0xFB-0xFE <u16be token_id>: Compression token with modifier
            if i + 2 <= byteLen:
                tokenId = (buffer[i] << 8) | buffer[i + 1]
                i += 2
                if compressionTokens and tokenId < len(compressionTokens):
                    tokenString = compressionTokens[tokenId]
                    if b == 0xFB:
                        tokenString = (tokenString[0].upper() + tokenString[1:] + ' ') if tokenString else ' '
                    elif b == 0xFC:
                        tokenString = (tokenString[0].upper() + tokenString[1:]) if tokenString else ''
                    elif b == 0xFD:
                        tokenString = tokenString + ' '
                    elif b == 0xFE:
                        tokenString = ' ' + tokenString
                    tokenBytes = tokenString.encode('mac_roman', errors='replace')
                    bytearr += tokenBytes
                    xOffsetInCharacters += len(tokenBytes)
                else:
                    placeholder = f'[TOKEN:{tokenId}]'.encode('mac_roman')
                    bytearr += placeholder
                    xOffsetInCharacters += len(placeholder)
            else:
                i = byteLen

        elif b == 0xFF:
            # 0xFF <u8>: Escaped literal MacRoman byte
            if i < byteLen:
                lit = buffer[i]
                i += 1
                if lit in FONT_GLYPH_MAP:
                    bytearr.append(FONT_GLYPH_MAP[lit])
                else:
                    bytearr.append(lit)
                xOffsetInCharacters += 1

        elif 0xC0 <= b <= 0xEF:
            # 0xC0-0xEF: Switch to FInf style (0..47)
            flush_text()
            newStyle = b - 0xC0
            isLink = bool(hasLinks and fontMapper is not None and fontMapper.isLinkStyle(newStyle))
            if isLink:
                # Start a new hyperlink when entering link style from non-link style,
                # or when a pixel skip separated two adjacent links on the same line.
                if (not inLinkStyle) or sawPixelSkip:
                    currentLink = next(linkIterator, None) if linkIterator is not None else None
                inLinkStyle = True
            else:
                inLinkStyle = False
                currentLink = None
            sawPixelSkip = False
            currentStyle = newStyle

        elif b == 0x80:
            # 0x80 <u16be pixels>: 2-byte horizontal pixel skip / column positioning
            if i + 2 <= byteLen:
                pixels = (buffer[i] << 8) | buffer[i + 1]
                i += 2
            else:
                pixels = 0
                i = byteLen
            # Pixel skips are cursor moves (Move(dx, 0)), never underlined or linked
            flush_text()
            if inLinkStyle:
                currentLink = None
                inLinkStyle = False
            sawPixelSkip = True
            output.append({'TEXT': '\t' if pixels >= 24 else ' ', 'STYLE': 0})
            xOffsetInCharacters += 1

        elif 0x81 <= b <= 0xBF:
            # 0x81-0xBF: 1-byte horizontal pixel skip (1..63 pixels)
            pixels = b - 0x80
            flush_text()
            if inLinkStyle:
                currentLink = None
                inLinkStyle = False
            sawPixelSkip = True
            output.append({'TEXT': '\t' if pixels >= 24 else ' ', 'STYLE': 0})
            xOffsetInCharacters += 1

        elif b == 0x00:
            # 0x00: Either raw compression token (rare) or null padding
            if i == byteLen:
                break
            if i + 2 <= byteLen and compressionTokens:
                tokenId = (buffer[i] << 8) | buffer[i + 1]
                if tokenId < len(compressionTokens):
                    i += 2
                    tokenBytes = compressionTokens[tokenId].encode('mac_roman', errors='replace')
                    bytearr += tokenBytes
                    xOffsetInCharacters += len(tokenBytes)

        elif b in MAC_UI_GLYPHS:
            # Classic Mac UI symbols (⌘, ✓, ◆, )
            flush_text()
            asset = {'TEXT': MAC_UI_GLYPHS[b], 'STYLE': currentStyle}
            if currentLink is not None:
                asset['LINK'] = currentLink
            output.append(asset)
            xOffsetInCharacters += 1

        elif b == 0x7F:
            # Non-printing filler byte (e.g., trailing 0x7F in index entries)
            pass

        elif b >= 0x20 or b in (0x09, 0x0A):
            bytearr.append(b)
            xOffsetInCharacters += 1

    flush_text()
    return output
