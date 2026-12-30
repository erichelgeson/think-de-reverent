meta:
  id: page
  endian: be
seq:
  - id: page_marker
    contents: "DR"
  - id: hyperlink_list_size
    type: u2
  - id: hyperlink_list
    type: u2
    repeat: expr
    repeat-expr: hyperlink_list_size
  - id: hotspot_rect_count
    type: u2
  - id: hotspot_rects
    type: rect
    repeat: expr
    repeat-expr: hotspot_rect_count
  - id: title
    type: title_string
  - id: chunk_count
    type: u2
  - id: chunk
    type: chunk
    repeat: expr
    repeat-expr: chunk_count
types:
  rect:
    seq:
      - id: top
        type: u2
      - id: left
        type: u2
      - id: bottom
        type: u2
      - id: right
        type: u2
  see_also_entry:
    seq:
      - id: index
        type: u2
      - id: length
        type: u1
      - id: raw_bytes
        size: length
  title_string:
    seq:
      - id: see_also_count
        type: u1
      - id: index_entries
        type: see_also_entry
        repeat: expr
        repeat-expr: see_also_count
      - id: length
        type: u1
      - id: raw_bytes
        size: length
      - id: prototype_length
        type: u1
      - id: prototype_raw
        size: prototype_length
      - id: pad
        size: (2 - _io.pos) % 2
  pascal_string:
    seq:
      - id: length
        type: u2
      - id: raw_bytes
        size: length
      - id: pad
        size: (2 - _io.pos) % 2
  chunk:
    seq:
      - id: ycoord_raw
        type: s4
      - id: xcoord
        type: u2
      - id: content
        type: pascal_string
