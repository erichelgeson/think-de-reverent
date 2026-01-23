## THINK Reference

_Best guess at the format_

## Glossary

Where possible original terminology has been used to keep consistent.

- Volume
- Issue
- Page - An article which a hyperlink can lead to (PgDr/PageDirectory Resource Type)

## WIP Notes

- Develop 1991 - SYSTEM 7.0 Q & AMACINTOSH DEVELOPER TECHNICAL SUPPORT

There are lines in the same paragraph receiving different styles (second one font is crazy big) which indicates that parsing the style from the string is not working correctly.


If a db is moved to its own directory away from the index db then none of the buttons which normally go to the index work. So the index db individually stores all the indices and files must either cross reference or follow a filename convention.

Packbits compression (an apple run-length encoding) could be used. The hex 80 (128) always appears to be followed by 00 or 01 which would indicate runlength encodings of 1 or 2. After trying packbits at various offsets into the page it appears to not be the compression used. Many cases of string which appear complete being correupted by the 'decoding'.

80 - No operation, treat next byte as header byte
0 - 7F - 1 + n literal bytes of data
FF to 81 - one byte of data repeated 1 - N times



PgDr page offsets get us to the start of pages, which are marked with `0x4452000000` followed by a string.

Its been suggested that the strings are probably using style runs, but they don't immediately appear to match those structs.

## Resource Fork

### BInf : Button Information

The viewer has four buttons on the left-hand side which change based on the database file being used. This contains the text for them.

### FInf

Numbers are too low to be offsets or size of articles, however the size of this resource indicates it may be a U16 for each article

### Prfs/132 : db Version - 0x07F9

### GInf : Guide Info

`00` <- SAME
`7B 00 00 CA 06 00 16` <- Diff
`00 00 00 04` <- same

### CpTk : Cmprs Tokens

Compression Tokens are text strings which appear often enough to be stored in this resource and referenced. Strings in the data fork are in MacRoman encoding, they have a 2 byte length followed by the string which can contain zero bytes followed by the index into CpTk to reference the token to be inserted as part of the string. There are also some special codes which modify the token as it is inserted, e.g. 0xFC = Capitalise token 0xFB = Capitalise token and add a space

### lmXr : Empty

### PgDr : Page Directory

List<U32> - Byte Offsets of Pages in the Data Fork
Appears to match file offsets for the article starting markers

### xdef

A common type, based on WDEF

An alphabetically sorted (possibly coincidentally) list of article link names (the names of the hyperlinks rather than the test preceding them)

Possible an index?

### WTxt

**Not Sure what this is for**

Each resource ID appears to be a list of words starting with a certain letter, e.g. 139 = a, 140 = c, etc 164 = z
but missing that letter.

Presumably the resource IDs starting at 128 begin with a numerical digit.

When indexing into this, the first byte is the length of the string (string misses off the first character)

### WDat

Pairs of 32bit Uints. The first in the pair is the byte offset in WTxt of a string. The second in the pair is a sorted number which appears to increase to around the size of the data fork, indicating it is the location to insert the string.

Resource IDs and rough sizes match the WTxT
Corresponding byte offsets for the WTxt entries?

## Data Fork

Articles appear in order, offsets are indexed using PgDr (Page Directory) in the resource fork.

### File Marker

`0x4E474D43` (NGMC)

### File Sub Marker

`0x005D`

### Page Marker

`0x4452` ("DR")

### Page Header

After the marker:
- UInt16 - hyperlink_list_size
- UInt16 - this_page_hyperlink_index (0xFFFF if unused)
- UInt16[hyperlink_list_size] - hyperlink indices

### Page Title

Multiple format variants identified based on the first two bytes:

#### Format 0x00 (Simple)
- First byte is 0x00
- Second byte is title length
- Title text follows
- Inside Mac databases may have additional unlinked entries after the title
- Additional entries: len(1) + text(len) until terminator
- Terminators:
  - 0xFF = explicit end marker
  - 0x00 0x00 XX pattern (chunk_count)
  - Scan-based fallback to find chunk boundary

#### Format 0x01 (Extended)
- 0x01 0x00 marker
- 1-byte style
- 1-byte title1 length
- Title1 text
- 1-byte title2 length
- Title2 text
- Inside Mac databases may have additional unlinked entries after the two titles
- Additional entries: len(1) + text(len) until terminator
- Terminators:
  - 0xFF = explicit end marker
  - 0x00 0xFF = end marker
  - 0x00 0x00 XX pattern (chunk_count)
  - Scan-based fallback to find chunk boundary

#### Format 0x02 (MacTech Multi-title)
When second byte = 0x00:
- 0x02 0x00 marker
- 1-byte total_size (not used for positioning)
- 1-byte title1 length
- Title1 text
- Then repeating until end marker:
  - 0x00 XX = style marker (skip 2 bytes, continue reading titles)
  - 0xFF 0xFF = delimiter (skip 2 bytes, continue reading titles)
  - Otherwise: 1-byte titleN length + titleN text
- Terminators:
  - 0xFF 0x00 = end marker
  - 0x00 0xFF = end marker
  - 0x00 0x00 XX pattern (chunk_count)
  - Scan-based fallback to find chunk boundary

Example hex for 3 titles:
```
02 00 40                     # format=0x02, 0x00, total_size=64
10 "May 94 Challenge"        # len=16, title1
00 76                        # style marker
10 "Sep 94 Challenge"        # len=16, title2
10 "Jul 94 Challenge"        # len=16, title3
00 FF                        # end marker
02 AA                        # chunk_count=682 (immediately after)
```

#### Format 0x02 (Inside Mac variant)
When second byte != 0x00:
- 0x02 XX marker where XX = high byte of first entry's index
- 2 indexed entries (same structure as Format 0x03-0x1F)
- Additional unlinked entries until terminator
- Terminators:
  - 0xFF = explicit end marker
  - 0x00 0xFF = end marker
  - 0x00 0x00 XX pattern (chunk_count)
  - Scan-based fallback to find chunk boundary

#### Format 0x03-0x1F (Inside Mac Index Pages)
These formats are used by Inside Mac databases for index/table of contents pages.
- format_byte = number of indexed entries (3-31)
- length_or_zero = high byte of first entry's index

Structure:
1. Indexed entries (format_byte count):
   - First entry: index_low(1) + len(1) + text(len) - uses length_or_zero as index high byte
   - Subsequent entries: index(2) + len(1) + text(len)
   - Index 0xFFFF = unlinked entry (appears in index list but has no page link)

2. Additional unlinked entries (no index prefix):
   - len(1) + text(len) until terminator

3. Terminators:
   - 0xFF = explicit end marker
   - 0x00 0xFF = end marker
   - 0x00 0x00 XX where XX > 0 and followed by valid chunk header (chunk_count pattern)
   - Scan-based fallback: find first valid chunk header, chunk_count is 1-2 bytes before it

4. chunk_count follows terminator

Example hex for format 0x05 (5 entries):
```
05 00 02 09 "ADBReInit"      # entry0: index=2, len=9
00 01 05 "ADBOp"             # entry1: index=1, len=5
00 04 09 "GetIndADB"         # entry2: index=4, len=9
00 05 0a "GetADBInfo"        # entry3: index=5, len=10
00 06 0a "SetADBInfo"        # entry4: index=6, len=10
07 "<token>-ADBs"            # unlinked entry: len=7
12 "iDev = <token>..."       # unlinked entry: len=18
00 07                        # chunk_count=7
```

#### Format 0x01-0x1F with length_or_zero=0xFF (FFFF-Delimited Entries)
When format_byte is 0x01-0x1F and length_or_zero=0xFF, entries are FFFF-delimited strings instead of indexed entries.

Structure:
1. 0xFF 0xFF delimiter precedes each entry
2. Each entry: len(1) + text(len)
3. Continues reading until:
   - 0x00 0xFF = end marker
   - 0x00 0x00 XX pattern (chunk_count)
   - Scan-based fallback to find chunk boundary

Example hex:
```
03 FF                        # format=0x03, length_or_zero=0xFF
FF FF 0C "First Entry"       # FFFF delimiter + entry
FF FF 0D "Second Entry"      # FFFF delimiter + entry
00 FF                        # end marker
05                           # chunk_count=5
```

### Chunk Count

The chunk_count value indicates how many content chunks follow the title section.

Reading chunk_count:
1. Read first byte as chunk_count
2. If chunk_count == 0xFF (255), read another UInt16 for actual count (extended mode)

**Important**: The extended mode (chunk_count=255) can cause issues if the parser has not correctly found the title/chunk boundary. When the parser incorrectly positions at a chunk header byte sequence `00 00 XX YY ...`, it may interpret this as:
- First byte 0x00 = chunk_count=0 (no chunks), or
- The byte value 255 triggering extended mode, consuming valid chunk header bytes

This is why the scan-based fallback is critical - it finds the actual chunk boundary regardless of title format complexity.

### Chunk Header Structure

Each content chunk begins with an 8-byte header:

```
Offset  Size  Field
0       2     unknown (always 0x0000 for text chunks)
2       2     ycoord (vertical position, high bit = reference flag)
4       2     xcoord (horizontal position, high bit may be set)
6       2     str_len (string length in bytes)
```

Validation criteria for valid chunk headers:
- unknown == 0
- (ycoord & 0x7FFF) < 2000 (reasonable screen coordinate)
- (xcoord & 0x7FFF) < 1000 (reasonable screen coordinate)
- str_len < 5000 (reasonable string length)

### Scan-Based Fallback for Title/Chunk Boundary

When normal title parsing fails to find the chunk boundary (e.g., complex entry sequences without clear terminators), the parser uses a scan-based fallback:

1. Start scanning from current position
2. For each position, read 8 bytes as a potential chunk header
3. Validate using chunk header criteria above
4. If valid, the chunk_count is found 1-2 bytes before this position:
   - Try 1 byte before: if non-zero, this is chunk_count
   - If 1 byte before is 0, try 2 bytes before as UInt16

This approach works because chunk headers have a distinctive byte pattern that is unlikely to occur randomly in title entry data.

### String

- UInt16 - Byte Length
- MacRoman Characters

Mode Switches (within string)
- 01 XX - Tab/column alignment (skip 01 and XX, insert tab)
- C0-CF - Style change (style index = byte - 0xC0)
- F0 XX XX YY YY - Image (XX=image ID, YY=width)
- F1 - Visual separator character (often rendered as Ò, usually indicates section break)
- FB XX XX - CpTk - insert capitalised token XX, then a space character
- FC XX XX - CpTk - insert capitalised token XX
- FD XX XX - CpTk - insert token XX and insert space after
- FE XX XX - CpTk - insert space and then insert token XX
- FF - Next byte is literal (escape sequence)
- 80-D8 - Pixel spacing (converted to space in flow layout)

Note: Token IDs after FB-FE modifiers are 2 bytes big-endian.

I believe that is the byte length is odd then you should read one additional padding zero byte at the end

