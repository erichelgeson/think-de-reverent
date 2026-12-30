## THINK Reference Binary Format

_Verified against all 37 databases / 5,646 pages on `MacTech_CD_v1-17.toast` (100% exact byte-for-byte parse with 0 leftover bytes and 5,646/5,646 exact inline hyperlink matches)._

All multi-byte integers are big-endian. Structures are 2-byte aligned (68k Mac alignment).

---

## Resource Fork

### `PgDr` (ID 128) — Page Directory
Array of `u4be` byte offsets into the data fork. Each page `i` spans `offsets[i] .. offsets[i+1]`.

### `FInf` (ID 128) — Font / Style Table
Array of 10-byte records (up to 48 styles, indexed by rich-text opcodes `0xC0`–`0xEF`):

| Offset | Type | Meaning |
|--------|------|---------|
| 0 | `u2be` | Classic Mac Font ID (`0`=Chicago, `2`=New York, `3`=Geneva, `4`=Monaco, `20`=Times, `21`=Helvetica, `22`=Courier, `23`=Symbol) |
| 2 | `u2be` | Font size in points |
| 4 | `u2be` | Style flags: QuickDraw `Style` bits (`0x01`=Bold, `0x02`=Italic, `0x04`=Underline, `0x08`=Outline, `0x10`=Shadow, `0x20`=Condense, `0x40`=Extend) + THINK Reference flags (`0x0080`=Hyperlink style, `0x0200`=External/cross-DB hyperlink) |
| 6 | `u2be` | Ascent / line height (px) |
| 8 | `u2be` | Descent (px) |

### `CpTk` (ID 128) — Compression Tokens
- `u2be` token count
- Fixed-size 32-byte records: 1-byte length followed by MacRoman token text (padded to 32 bytes).

### `xdef` (IDs 128+) — Page Titles
Each resource begins with a 2-byte header followed by repeating entries:
- `u2be` page number
- `u1` title length + MacRoman bytes (padded by 1 byte if length is even, so each entry stays 2-byte aligned)

### `PICT` — Inline Images
Standard classic Macintosh QuickDraw PICT resources referenced by resource ID from rich-text opcode `0xF0`.

### Other Resources
- `BInf` (ID 128): Top button panel definitions (page index + button label + shortcut).
- `GInf` (ID 128): Guide metadata (12 bytes).
- `Prfs` (ID 132): Database version (`0x07F9`).
- `HypX` (ID 0, in `Inside Mac - Index`): Cross-database hyperlink name table.
- `WTxt` / `WDat` / `PNam`: Full-text search word index and page name offsets.

---

## Data Fork

### File Header
- `0x4E474D43` (`"NGMC"`) — 4-byte file marker
- `u2be` (`0x005D`) — 2-byte sub-marker

### Page Record (at each `PgDr` offset)

Every page uses one uniform binary structure (no format variants or heuristics needed):

```
Page:
  page_marker:         bytes[2]      ("DR", 0x4452)
  hyperlink_list_size: u2be
  hyperlink_list:      u2be[hyperlink_list_size]   # Target page indices (0xFFFF = external/cross-DB)
  hotspot_rect_count:  u2be                        # 0 on normal pages; 1557 on Inside Mac - Index p0
  hotspot_rects:       Rect[hotspot_rect_count]    # QuickDraw Rect: u2be top, left, bottom, right
  see_also_count:      u1                          # Number of "See Also" popup menu items
  see_also_entries:    repeat see_also_count:
                         page_index: u2be          # 0xFFFF = separator "/" or external link
                         length:     u1
                         raw_bytes:  bytes[length] # MacRoman, may contain CpTk tokens
  title_length:        u1
  title_raw:           bytes[title_length]         # Page title (MacRoman, may contain CpTk tokens)
  prototype_length:    u1
  prototype_raw:       bytes[prototype_length]     # C/Pascal prototype snippet for Copy button (or len 0)
  pad:                 0 or 1 byte                 # Align stream offset to even (2-byte boundary)
  chunk_count:         u2be
  chunks:              Chunk[chunk_count]
```

### Chunk Structure

```
Chunk:
  ycoord_raw:  s4be          # Signed 32-bit Y coordinate:
                             #   - If < 0 (0xFFFF8000 | y): line contains inline hyperlink(s); actual y = ycoord_raw & 0x7FFF
                             #   - If >= 0: normal line at pixel y (can exceed 65535 on very long pages)
  xcoord:      u2be          # Horizontal start position (px)
  str_len:     u2be          # Byte length of rich-text payload
  raw_bytes:   bytes[str_len]
  pad:         0 or 1 byte   # Align stream offset to even (2-byte boundary)
```

### Inline Hyperlink Resolution
When a chunk has `ycoord_raw < 0`, each run of text styled with a hyperlink style (`FInf[style].face & 0x0080 != 0`) consumes the next entry from `hyperlink_list` in sequential order. A new hyperlink starts when:
- Transitioning from a non-link style into a link style, or
- A horizontal pixel skip (`0x80`–`0xBF`) separates two adjacent link-styled spans on the same line.
(Consecutive link styles without an intervening pixel skip, e.g., italic + regular within one link, share the same hyperlink entry.)

---

## Rich-Text Stream Opcodes (`Chunk.raw_bytes`)

| Byte(s) | Length | Meaning |
|---------|--------|---------|
| `0x00` | 1 or 3 | Null padding at end of string, or raw `CpTk` token `0x00 <u2be id>` |
| `0x09`, `0x0A` | 1 | Tab / newline |
| `0x11`–`0x14` | 1 | Classic Mac Chicago UI glyphs (`0x11`=⌘, `0x12`=✓, `0x13`=◆, `0x14`=) |
| `0x20`–`0x7E` | 1 | Literal ASCII character |
| `0x7F` | 1 | Non-printing filler byte (ignored) |
| `0x80 <u2be>` | 3 | Absolute horizontal tab stop (`MoveTo(x, y)` in pixels) |
| `0x81`–`0xBF` | 1 | Relative horizontal pixel advance (`Move(byte - 0x80, 0)`, 1–63 pixels) |
| `0xC0`–`0xEF` | 1 | Switch `FInf` text style (`style_id = byte - 0xC0`, 0–47) |
| `0xF0 <u2be id> <u2be width>` | 5 | Inline `PICT` image resource ID and display width |
| `0xF1 <u1 flags> <u2be width>` | 4 | Horizontal rule / section divider |
| `0xF2` | 1 | Subscript start (e.g., `II<sub>GS</sub>`) |
| `0xF3 <u1>` | 2 | Explicit copyable code block start (param is `0x00`) |
| `0xF4` | 1 | Subscript end |
| `0xF5 <u1>` | 2 | Explicit copyable code block end (param is `0x00`) |
| `0xFB <u2be id>` | 3 | Insert `CpTk[id]` with first letter capitalized + trailing space |
| `0xFC <u2be id>` | 3 | Insert `CpTk[id]` with first letter capitalized |
| `0xFD <u2be id>` | 3 | Insert `CpTk[id]` + trailing space |
| `0xFE <u2be id>` | 3 | Insert `CpTk[id]` as-is (no capitalization, no extra space) |
| `0xFF <u1 byte>` | 2 | Escaped literal MacRoman byte |
