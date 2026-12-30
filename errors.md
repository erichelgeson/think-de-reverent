# Parsing Errors

## Status: Resolved (100% Parse Rate)

All 5,646 pages across all 37 databases on `MacTech_CD_v1-17.toast` now parse cleanly with:
- **0 parse exceptions**
- **0 leftover/unconsumed bytes**
- **0 `[TOKEN:...]` expansion misses**
- **5,646 / 5,646 exact inline hyperlink matches**

### Previously Failing Pages (Now Fixed)

All 4 previously failing pages in `Inside Mac - Basic Toolbox` (pages 206, 471, 794, 1302), as well as `Inside Mac - Index` page 0 (`Traps A-Z`, 95,892 bytes) and the 1,490 pages with `chunk_count >= 256` that were previously truncated, were caused by:
1. Misinterpreting the page header's `see_also_count` + `see_also_entries` + `title` + `prototype` + 2-byte alignment pad as multiple "format variants" with a 1-byte `chunk_count` scan fallback.
2. Misreading `hyperlink_list[0]` as `this_page_hyperink_index` and missing the `hotspot_rect_count` + `Rect[]` table after `hyperlink_list`.
3. Treating `0x80 <u2be>` pixel skips as 1- or 2-byte sequences when the low byte was `>= 0x80` (corrupting subsequent bytes into bogus `[TOKEN:...]` or style opcodes).
4. Only handling styles `0xC0`–`0xCF` (16 styles) instead of `0xC0`–`0xEF` (48 styles).

See [format.md](format.md) for the verified binary format specification.
