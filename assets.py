from io import BytesIO

# Font-specific glyph mapping: MacRoman bytes that were used as decorative
# versions of standard ASCII letters in THINK Reference fonts.
# These only apply when escaped with 0xFF (literal byte marker).
#
# We only map characters that are clearly not legitimate letters:
# - ß (German sharp s) is never used in English text, so it's a stylized B
# - £ (Pound sign) is never a letter, so it's a stylized L
#
# Accented vowels (à, é, î, ö, etc.) are NOT mapped because they could be
# legitimate accents in names like "Benoît" or "André".
FONT_GLYPH_MAP = {
    0xA7: ord('B'),  # ß → B (German sharp s used as stylized B)
    0xA3: ord('L'),  # £ → L (Pound sign used as stylized L)
}


def readAssetsFromPascalString(data, lastStyle, compressionTokens):
    """Parse assets from Pascal string data.

    Args:
        data: Either raw bytes or a string. If string, will be encoded to mac_roman.
        lastStyle: Previous style state to continue from
        compressionTokens: List of compression token strings
    """
    # print('Reading complex string at offset 0x{:02X}'.format(fin.tell()))

    hadImage = False

    output = []

    # Handle both raw bytes and strings
    if isinstance(data, bytes):
        buffer = bytearray(data)
    else:
        # Legacy path: string was decoded from mac_roman, re-encode
        buffer = bytearray(data, 'mac_roman')

    byteLen = len(buffer)

    if byteLen == 0:
        return ''

    f = BytesIO(buffer)

    xOffsetInCharacters = 0

    bytearr = bytearray()

    bytesRead = 0
    currentStyle = 0

    if lastStyle is not None:
        currentStyle = lastStyle

    nextByteIsLiteral = False
    nextTokenModifier = None

    while (bytesRead < byteLen):
        b = f.read(1)
        bytesRead += 1

        if b == b'\xf0':
            # F0 = Image marker - followed by 2-byte image ID and 2-byte width
            # Store whatever we have so far as a string
            if len(bytearr) > 0:
                text = bytearr.decode('mac_roman').replace('\xa0', ' ')
                text = text.rstrip('Ò"\\‹›')
                if text:
                    output.append({'TEXT': text, 'STYLE': currentStyle})
                bytearr = bytearray()

            imageId = int.from_bytes(f.read(2), 'big')
            bytesRead += 2
            width = int.from_bytes(f.read(2), 'big')
            bytesRead += 2
            output.append({'IMAGE': imageId, 'WIDTH': width,
                          'XOFFSETCHARS': xOffsetInCharacters})
            hadImage = True
        elif b >= b'\xfb' and b <= b'\xfe':
            # FB-FE = Compression token modifiers
            # Immediately followed by 2-byte token index (no 0x00 separator)
            # But first, peek to make sure next byte isn't a style marker (0xC0-0xCF)
            # which would indicate this isn't actually a token modifier
            if bytesRead < byteLen:
                saved_pos = f.tell()
                next_byte = int.from_bytes(f.read(1), 'big')
                f.seek(saved_pos)  # Put it back

                # If next byte is a style marker, this isn't a token modifier
                if 0xC0 <= next_byte <= 0xCF:
                    # Treat FB-FE as spacing (like 0x80-0xD8 range)
                    bytearr += b' '
                    xOffsetInCharacters += 1
                    continue

            tokenId = int.from_bytes(f.read(2), 'big')
            bytesRead += 2

            if tokenId < len(compressionTokens):
                tokenString = compressionTokens[tokenId]
                if b == b'\xfb':
                    # Capitalize first letter only (preserve rest), then add space
                    tokenString = tokenString[0].upper() + tokenString[1:] + ' ' if tokenString else ' '
                elif b == b'\xfc':
                    # Capitalize first letter only (preserve rest)
                    tokenString = tokenString[0].upper() + tokenString[1:] if tokenString else ''
                elif b == b'\xfd':
                    tokenString = tokenString + ' '
                elif b == b'\xfe':
                    tokenString = ' ' + tokenString

                token = bytes(tokenString, 'mac_roman')
                bytearr += token
            else:
                # Unknown token - insert placeholder for reverse engineering
                placeholder = '[TOKEN:{}]'.format(tokenId)
                bytearr += placeholder.encode('mac_roman')
        elif b == b'\x01':
            # 0x01 = Tab/column alignment marker
            # Followed by 1 byte indicating column position - skip both and insert tab
            if bytesRead < byteLen:
                f.read(1)  # Skip the column position byte
                bytesRead += 1
                bytearr += b'\t'  # Insert tab character
        elif b == b'\x1c':
            # 0x1C = Box/frame drawing command marker
            # This is followed by frame drawing parameters (f1 86 00 5c pattern)
            # that we can't render, so skip remaining bytes in this chunk.
            # Also reset style to 0 (plain) since box drawing marks end of header.
            if len(bytearr) > 0:
                text = bytearr.decode('mac_roman').replace('\xa0', ' ')
                text = text.rstrip('Ò"\\‹›')
                if text:
                    output.append({'TEXT': text, 'STYLE': currentStyle})
                bytearr = bytearray()
            # Append empty text with style 0 to reset lastStyle for next chunk
            output.append({'TEXT': '', 'STYLE': 0})
            break
        elif b == b'\xf1':
            # 0xF1 = Drawing/separator command (horizontal rule, section divider)
            # Followed by 3 parameter bytes (e.g., 86 00 76)
            # Skip this command and its parameters
            if bytesRead + 3 <= byteLen:
                f.read(3)
                bytesRead += 3
        elif b == b'\x00':
            # 0x00 could be: (1) token marker with 2-byte ID, or (2) null padding
            # If we land on a null don't assume there is more to read
            if bytesRead == byteLen:
                break

            # Peek at next 2 bytes to check if it's a valid token ID
            if bytesRead + 2 <= byteLen:
                saved_pos = f.tell()
                tokenId = int.from_bytes(f.read(2), 'big')

                if tokenId < len(compressionTokens):
                    # Valid token - expand it
                    bytesRead += 2
                    tokenString = compressionTokens[tokenId]
                    token = bytes(tokenString, 'mac_roman')
                    bytearr += token
                else:
                    # Not a valid token - treat 0x00 as null padding and continue
                    f.seek(saved_pos)
            # else: not enough bytes, ignore
        elif b >= b'\xc0' and b <= b'\xcf':
            # Style change: 0xC0 = style 0 (plain), 0xC1 = style 1 (bold), etc.
            if len(bytearr) > 0:
                text = bytearr.decode('mac_roman').replace('\xa0', ' ')
                text = text.rstrip('Ò"\\‹›')
                if text:
                    output.append({'TEXT': text, 'STYLE': currentStyle})
            bytearr = bytearray()
            currentStyle = int.from_bytes(b, 'big') - 192  # 0xC0 = 192
        elif b == b'\xff':
            nextByteIsLiteral = True
        elif b >= b'\x80' and b <= b'\xd8' and not nextByteIsLiteral:
            # Pixel offset for spacing - in flow layout, just use a single space
            bytearr += b' '
            xOffsetInCharacters += 1
            # 0x80 is often followed by 0x00 or 0x01 as a 2-byte spacing sequence
            # If followed by 0x00/0x01 and then a byte < 0x80, consume that too (3-byte sequence)
            if b == b'\x80' and bytesRead < byteLen:
                peek = f.read(1)
                bytesRead += 1
                if peek in (b'\x00', b'\x01'):
                    # Check if there's a third byte that's part of the spacing
                    if bytesRead < byteLen:
                        peek2 = f.read(1)
                        bytesRead += 1
                        peek2_val = int.from_bytes(peek2, 'big')
                        # If third byte is < 0x80 and not a special control code, it's part of spacing
                        if peek2_val < 0x80 and peek2_val not in (0x00, 0x01, 0x09, 0x0A):
                            pass  # Consume it as part of spacing
                        else:
                            # Put it back - it's the start of the next element
                            f.seek(f.tell() - 1)
                            bytesRead -= 1
                else:
                    # Not 0x00 or 0x01 - put the byte back
                    f.seek(f.tell() - 1)
                    bytesRead -= 1
        else:
            # Filter out control characters (0x00-0x1F) except for printable ones
            byteVal = int.from_bytes(b, 'big')
            if byteVal >= 0x20 or byteVal == 0x09 or byteVal == 0x0A:  # printable, tab, or newline
                # Apply font glyph mapping for literal bytes (after 0xFF escape)
                if nextByteIsLiteral and byteVal in FONT_GLYPH_MAP:
                    bytearr += bytes([FONT_GLYPH_MAP[byteVal]])
                else:
                    bytearr += b
                xOffsetInCharacters += 1
            nextByteIsLiteral = False

    if len(bytearr) > 0:
        # Replace nbsp (0xA0) with regular space for cleaner flow layout
        text = bytearr.decode('mac_roman').replace('\xa0', ' ')
        # Strip trailing separator characters (Ò, ", \, ‹, ›, etc.) that mark section headers
        text = text.rstrip('Ò"\\‹›')
        if text:  # Only add if there's content left after stripping
            output.append({'TEXT': text, 'STYLE': currentStyle})

    if hadImage:
        with open("images.txt", "a") as file:
            file.write('Image found in {}\n'.format(buffer.hex()))
        # print('{} : {}'.format(bytearr, bytearr.decode('mac_roman')))
    return output
