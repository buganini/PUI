"""Convert a BDF bitmap font to an LVGL 9 font source (1 bpp, fmt_txt).

    python csrc/fonts/bdf_to_lvgl.py csrc/fonts/tom-thumb.bdf pui_font_tom_thumb \
        "Tom Thumb by Robey Pointer, MIT licence: https://robey.lag.net/2010/01/23/tiny-monospace-font.html" \
        > csrc/fonts/pui_font_tom_thumb.c

lv_font_conv only reads outline fonts; pixel fonts are kept exactly as drawn.
"""
import sys


def parse(path):
    glyphs, props = [], {}
    with open(path) as f:
        lines = iter(f.read().splitlines())
    for line in lines:
        key, _, value = line.partition(" ")
        if key in ("FONT_ASCENT", "FONT_DESCENT"):
            props[key] = int(value)
        elif key == "COPYRIGHT":
            props[key] = value.strip('"')
        elif key == "STARTCHAR":
            glyph = {"name": value}
            for line in lines:
                key, _, value = line.partition(" ")
                if key == "ENCODING":
                    glyph["code"] = int(value)
                elif key == "DWIDTH":
                    glyph["advance"] = int(value.split()[0])
                elif key == "BBX":
                    glyph["w"], glyph["h"], glyph["x"], glyph["y"] = map(int, value.split())
                elif key == "BITMAP":
                    glyph["rows"] = []
                    for line in lines:
                        if line == "ENDCHAR":
                            break
                        glyph["rows"].append(line)
                    break
            if glyph.get("code", -1) >= 0:
                glyphs.append(glyph)
    glyphs.sort(key=lambda g: g["code"])
    return glyphs, props


def bits(glyph):
    """The glyph's pixels row by row, left to right."""
    for row in glyph["rows"]:
        value = int(row, 16)
        width = 4 * len(row)
        for x in range(glyph["w"]):
            yield (value >> (width - 1 - x)) & 1


def pack(pixels):
    out, byte, n = [], 0, 0
    for p in pixels:
        byte = byte << 1 | p
        n += 1
        if n == 8:
            out.append(byte)
            byte, n = 0, 0
    if n:
        out.append(byte << (8 - n))
    return out


def ranges(codes):
    """Runs of consecutive code points: (start, length, first glyph id)."""
    result = []
    for gid, code in enumerate(codes, 1):
        if result and result[-1][0] + result[-1][1] == code:
            result[-1][1] += 1
        else:
            result.append([code, 1, gid])
    return result


def main(path, name, credit=None):
    glyphs, props = parse(path)
    ascent, descent = props["FONT_ASCENT"], props["FONT_DESCENT"]
    out = []
    w = out.append
    w("/*******************************************************************************")
    w(f" * {name}: generated from {path.rsplit('/', 1)[-1]} by csrc/fonts/bdf_to_lvgl.py")
    w(f" * Size: {ascent + descent} px, Bpp: 1. Copyright: {props.get('COPYRIGHT', '?')}")
    if credit:
        w(f" * {credit}")
    w(" ******************************************************************************/")
    w("")
    w('#include "lvgl.h"')
    w("")
    w("static LV_ATTRIBUTE_LARGE_CONST const uint8_t glyph_bitmap[] = {")
    dscs, index = [], 0
    for g in glyphs:
        data = pack(bits(g)) if g["w"] and g["h"] else []
        label = chr(g["code"]) if 32 < g["code"] < 127 and chr(g["code"]) not in "\\*/" else g["name"]
        w(f"    /* U+{g['code']:04X} {label} */")
        if data:
            w("    " + ", ".join(f"0x{b:02x}" for b in data) + ",")
        dscs.append((index, g))
        index += len(data)
    w("};")
    w("")
    w("static const lv_font_fmt_txt_glyph_dsc_t glyph_dsc[] = {")
    w("    {.bitmap_index = 0, .adv_w = 0, .box_w = 0, .box_h = 0, .ofs_x = 0, .ofs_y = 0} /* id = 0 reserved */,")
    for index, g in dscs:
        w(f"    {{.bitmap_index = {index}, .adv_w = {g['advance'] * 16}, .box_w = {g['w']}, "
          f".box_h = {g['h']}, .ofs_x = {g['x']}, .ofs_y = {g['y']}}},")
    w("};")
    w("")
    runs = ranges([g["code"] for g in glyphs])
    w("static const lv_font_fmt_txt_cmap_t cmaps[] = {")
    for start, length, gid in runs:
        w(f"    {{.range_start = {start}, .range_length = {length}, .glyph_id_start = {gid}, "
          ".unicode_list = NULL, .glyph_id_ofs_list = NULL, .list_length = 0, "
          ".type = LV_FONT_FMT_TXT_CMAP_FORMAT0_TINY},")
    w("};")
    w("")
    w("static const lv_font_fmt_txt_dsc_t font_dsc = {")
    w("    .glyph_bitmap = glyph_bitmap,")
    w("    .glyph_dsc = glyph_dsc,")
    w("    .cmaps = cmaps,")
    w("    .kern_dsc = NULL,")
    w("    .kern_scale = 0,")
    w(f"    .cmap_num = {len(runs)},")
    w("    .bpp = 1,")
    w("    .kern_classes = 0,")
    w("    .bitmap_format = 0,")
    w("};")
    w("")
    w(f"const lv_font_t {name} = {{")
    w("    .get_glyph_dsc = lv_font_get_glyph_dsc_fmt_txt,")
    w("    .get_glyph_bitmap = lv_font_get_bitmap_fmt_txt,")
    w(f"    .line_height = {ascent + descent},")
    w(f"    .base_line = {descent},")
    w("    .subpx = LV_FONT_SUBPX_NONE,")
    w("    .underline_position = -1,")
    w("    .underline_thickness = 1,")
    w("    .static_bitmap = 1,")
    w("    .dsc = &font_dsc,")
    w("    .fallback = NULL,")
    w("    .user_data = NULL,")
    w("};")
    print("\n".join(out))


if __name__ == "__main__":
    main(*sys.argv[1:4])
