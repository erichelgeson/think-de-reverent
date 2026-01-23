#!/usr/bin/env python3
"""Parse graphical index pages (page 0 style) that contain trap/function lists.

These pages use a specialized format mixing text with positioning data.
Entry format: 8X/9X YY 00 09 00 ZZ c1 [function_name...] 8X/9X 00 a2 c0 [description...]

Where:
- 8X = left column entry marker (X = high nibble of link index)
- 9X = right column entry marker (X = high nibble of link index)
- YY = low byte of hyperlink index
- 00 09 = tab separator
- 00 ZZ = width/column info
- c1 = style code for function name (underlined/linked)
- 8X/9X 00 a2 = end of function name, start description marker
- c0 = style code for description (normal text)
"""

import struct


def expand_token(modifier, token_id, tokens):
    """Expand a compression token with proper modifier handling.

    Modifiers:
    - 0xfb = Capitalize first letter + add space after
    - 0xfc = Capitalize first letter only
    - 0xfd = token + space after
    - 0xfe = space before + token
    """
    if tokens and token_id < len(tokens):
        text = tokens[token_id]
        if modifier == 0xfb:
            return text[0].upper() + text[1:] + ' ' if text else ' '
        elif modifier == 0xfc:
            return text[0].upper() + text[1:] if text else ''
        elif modifier == 0xfd:
            return text + ' '
        elif modifier == 0xfe:
            return ' ' + text
        return text
    return f"[TOKEN:{token_id}]"


def parse_graphical_index_entries(raw, tokens, hyperlinks):
    """Parse entries from a graphical index chunk.

    Args:
        raw: Raw bytes of the chunk content
        tokens: List of compression tokens for text expansion
        hyperlinks: List of hyperlink page indices

    Returns:
        List of entry dicts with keys: name, description, link_index, page, column
    """
    entries = []
    i = 0

    # Valid entry marker high nibbles: 0x80 (left column), 0x90 (right column)
    ENTRY_MARKERS = (0x80, 0x90)

    while i < len(raw) - 10:
        # Skip ff ff if present
        if raw[i] == 0xff and i + 1 < len(raw) and raw[i+1] == 0xff:
            i += 2
            continue

        # Entry marker is 8X YY or 9X YY where X is high nibble of link index
        first_byte = raw[i]
        high_nibble = first_byte & 0xF0

        if (high_nibble in ENTRY_MARKERS and
            i + 6 < len(raw) and
            raw[i+2] == 0x00 and raw[i+3] == 0x09 and
            raw[i+4] == 0x00 and
            raw[i+6] == 0xc1):

            # Link index combines high nibble of first byte with second byte
            link_index = ((first_byte & 0x0F) << 8) | raw[i+1]
            column = 0 if high_nibble == 0x80 else 1  # 0=left, 1=right

            i += 7  # Skip past 8X/9X YY 00 09 00 ZZ c1

            # Read function name until we hit end marker
            func_name = ""
            while i < len(raw):
                b = raw[i]
                b_high = b & 0xF0
                # Check for description marker: 8X/9X 00 a2
                if b_high in ENTRY_MARKERS and i + 2 < len(raw) and raw[i+1] == 0x00 and raw[i+2] == 0xa2:
                    break
                # Check for next entry: 8X/9X YY 00 09
                if b_high in ENTRY_MARKERS and i + 3 < len(raw) and raw[i+2] == 0x00 and raw[i+3] == 0x09:
                    break
                # Check for spacing byte followed by style change
                if 0x80 <= b <= 0x9F and i + 1 < len(raw) and raw[i+1] == 0xc0:
                    break
                # Style change marks end of name
                if b == 0xc0:
                    break
                elif b >= 0x20 and b < 0x7f:  # Printable ASCII
                    func_name += chr(b)
                    i += 1
                elif b in (0xfc, 0xfd, 0xfe, 0xfb):  # Compression token
                    if i + 2 < len(raw):
                        modifier = b
                        token_id = struct.unpack('>H', raw[i+1:i+3])[0]
                        func_name += expand_token(modifier, token_id, tokens)
                        i += 3
                    else:
                        i += 1
                else:
                    i += 1

            # Parse description based on what marker we found
            description = ""

            # Check for 8X/9X 00 a2 c0 pattern
            if i + 3 < len(raw) and (raw[i] & 0xF0) in ENTRY_MARKERS and raw[i+1] == 0x00 and raw[i+2] == 0xa2:
                i += 3  # Skip 8X/9X 00 a2
                if i < len(raw) and raw[i] == 0xc0:
                    i += 1  # Skip c0 style code
            # Check for spacing byte + c0 pattern (like 9b c0)
            elif i + 1 < len(raw) and 0x80 <= raw[i] <= 0x9F and raw[i+1] == 0xc0:
                i += 2  # Skip spacing + c0
            # Check for just c0 style change
            elif i < len(raw) and raw[i] == 0xc0:
                i += 1  # Skip c0

            # Read description until next entry marker
            if i < len(raw):
                while i < len(raw):
                    b = raw[i]
                    b_high = b & 0xF0
                    # Check for next entry: 8X/9X YY 00 09
                    if b_high in ENTRY_MARKERS and i + 3 < len(raw) and raw[i+2] == 0x00 and raw[i+3] == 0x09:
                        break
                    # Check for ff ff separator
                    if b == 0xff and i + 1 < len(raw) and raw[i+1] == 0xff:
                        i += 2
                        continue
                    elif b >= 0x20 and b < 0x7f:  # Printable ASCII
                        description += chr(b)
                        i += 1
                    elif b in (0xfc, 0xfd, 0xfe, 0xfb):  # Compression token
                        if i + 2 < len(raw):
                            modifier = b
                            token_id = struct.unpack('>H', raw[i+1:i+3])[0]
                            description += expand_token(modifier, token_id, tokens)
                            i += 3
                        else:
                            i += 1
                    elif b == 0x00:  # Null
                        i += 1
                    else:
                        i += 1

            # Get actual page link from hyperlink list
            page_link = None
            if link_index < len(hyperlinks):
                page_link = hyperlinks[link_index]
                if page_link == 65535:
                    page_link = None

            if func_name.strip():
                entries.append({
                    'name': func_name.strip(),
                    'description': description.strip(),
                    'link_index': link_index,
                    'page': page_link,
                    'column': column
                })
        else:
            i += 1

    return entries


def parse_graphical_index_page(page_struct, tokens):
    """Parse all entries from a graphical index page.

    Args:
        page_struct: Parsed page.Page Kaitai struct
        tokens: List of compression tokens

    Returns:
        List of entry dicts sorted by name
    """
    all_entries = []
    hyperlinks = page_struct.hyperlink_list if hasattr(page_struct, 'hyperlink_list') else []

    # Parse all chunks for index entries
    for chunk in page_struct.chunk:
        raw = chunk.content.raw_bytes
        entries = parse_graphical_index_entries(raw, tokens, hyperlinks)
        all_entries.extend(entries)

    # Sort entries by name
    all_entries.sort(key=lambda e: e['name'].lower())

    return all_entries
