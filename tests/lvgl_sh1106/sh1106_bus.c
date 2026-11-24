/* SH1106 driver against a fake bus: RAM clearing, page conversion for every
   rotation, partial updates and 3-wire packing. Built by tests/lvgl_sh1106.py. */
#include "driver_sh1106.c"
#include <assert.h>

static uint8_t ram[8][132];
static int page, column, commands, data_bytes;
static int fake_send(int is_data, const uint8_t *b, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        if (is_data) { if (column < 132) ram[page][column] = b[i]; column++; data_bytes++; continue; }
        commands++;
        uint8_t c = b[i];
        if ((c & 0xF0) == 0xB0) page = c & 0x0F;
        else if ((c & 0xF0) == 0x00) column = (column & 0xF0) | (c & 0x0F);
        else if ((c & 0xF0) == 0x10) column = (column & 0x0F) | ((c & 0x0F) << 4);
        else if (c == 0xD5 || c == 0xA8 || c == 0xD3 || c == 0xAD || c == 0xDA || c == 0x81 || c == 0xD9 || c == 0xDB) i++; /* skip argument */
    }
    return 0;
}
static int lit(int x, int y, int offset) { return (ram[y / 8][x + offset] >> (y % 8)) & 1; }

static void check(int rotation, int x0, int x1, int y0, int y1)
{
    pui_display_config_t cfg; memset(&cfg, 0, sizeof(cfg));
    strcpy(cfg.driver, "sh1106"); cfg.width = 128; cfg.height = 64; cfg.rotation = rotation;
    cfg.x_offset = PUI_OFFSET_UNSET; cfg.y_offset = PUI_OFFSET_UNSET;
    memset(ram, 0xA5, sizeof(ram));
    lv_init();
    s_io.send = fake_send;
    lv_display_t *d = sh1106_start(&cfg);
    assert(d);
    for (int p = 0; p < 8; p++) for (int c = 0; c < 132; c++) assert(ram[p][c] == 0); /* cleared */
    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_style_bg_color(scr, lv_color_black(), 0);
    lv_obj_set_style_bg_opa(scr, LV_OPA_COVER, 0);
    lv_obj_t *box = lv_obj_create(scr);
    lv_obj_remove_style_all(box);
    lv_obj_set_style_bg_color(box, lv_color_white(), 0);
    lv_obj_set_style_bg_opa(box, LV_OPA_COVER, 0);
    lv_obj_set_pos(box, 2, 3); lv_obj_set_size(box, 5, 4);
    lv_refr_now(NULL);
    int count = 0;
    for (int y = 0; y < 64; y++) for (int x = 0; x < 128; x++) {
        int want = x >= x0 && x < x1 && y >= y0 && y < y1;
        if (lit(x, y, 2) != want) { printf("rot %d: pixel %d,%d is %d\n", rotation, x, y, !want); exit(1); }
        count += want;
    }
    assert(count == 20);
    /* Moving the box by one pixel only resends the changed columns. */
    data_bytes = 0;
    lv_obj_set_x(box, 3);
    lv_refr_now(NULL);
    printf("rotation %3d ok, update sent %d data bytes\n", rotation, data_bytes);
    assert(data_bytes > 0 && data_bytes <= 2 * 6);
    data_bytes = 0;
    lv_refr_now(NULL);
    assert(data_bytes == 0);
    lv_display_delete(d);
    pui_drv_sh1106_deinit();
    lv_deinit();
}

int main(void)
{
    uint8_t out[4];
    uint8_t cmd = 0xAE, dat = 0xFF;
    assert(pack_9bit(0, &cmd, 1, out) == 2 && out[0] == 0x57 && out[1] == 0x00);
    assert(pack_9bit(1, &dat, 1, out) == 2 && out[0] == 0xFF && out[1] == 0x80);
    check(0, 2, 7, 3, 7);
    check(180, 121, 126, 57, 61);
    check(90, 121, 125, 2, 7);
    check(270, 3, 7, 57, 62);
    puts("all ok");
    return 0;
}
