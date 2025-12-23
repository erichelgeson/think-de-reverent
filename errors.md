# Parsing Errors

## Inside Mac - Basic Toolbox

**ISO Path:** `MacTech Archives/Inside Mac - Basic Toolbox`

4 pages fail to parse out of 1551 total (99.7% success rate).

| Page | Title | Offset | Size |
|------|-------|--------|------|
| 206 | Modal Dialog Hints | 518534-527446 | 8,912 bytes |
| 471 | PBGetCatInfoSync | 1226812-1238212 | 11,400 bytes |
| 794 | Custom Menus | 1981324-1992650 | 11,326 bytes |
| 1302 | About the Serial Drivers | 2881920-2893458 | 11,538 bytes |

### Root Cause

All failing pages are relatively large (8-11KB) and use Inside Mac index formats (0x03-0x1F). The chunk_count detection heuristic fails because the byte patterns after the index entries don't match expected chunk header signatures.

The heuristic checks for `00 XX` where XX is small (<200) followed by bytes that look like a valid chunk header (y < 50000, x < 1000). In these pages, the bytes don't align correctly for this check to succeed.

### Debug Commands

```bash
# Debug a specific failing page
python debug_page.py ~/Downloads/MacTech_CD_v1-17.toast "MacTech Archives/Inside Mac - Basic Toolbox" 206

# Export with debug info
python dump.py ~/Downloads/MacTech_CD_v1-17.toast -d "MacTech Archives/Inside Mac - Basic Toolbox" --debug
```
