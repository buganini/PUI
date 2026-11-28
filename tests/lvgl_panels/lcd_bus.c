/* ILI9341/ST7789 driver against a fake controller: byte order, rotation
   through MADCTL and chunked transfers. Built by tests/lvgl_panels.py. */
#include "driver_spi.c"
#include <assert.h>

#define W 240
#define H 320

static uint16_t view[H][W];       /* what the viewer sees on the panel */
static int mirrored;              /* ILI9341 modules are mirrored in X */
static uint8_t madctl, command, args[4];
static int nargs, cx1, cx2, cy1, cy2, x, y, have_high;
static uint8_t high;
static size_t largest;

static void put(uint16_t pixel)
{
    int px = (madctl & MADCTL_MV) ? y : x, py = (madctl & MADCTL_MV) ? x : y;
    if (madctl & MADCTL_MX) px = W - 1 - px;
    if (madctl & MADCTL_MY) py = H - 1 - py;
    if (mirrored) px = W - 1 - px;
    if (px >= 0 && px < W && py >= 0 && py < H) view[py][px] = pixel;
    if (++x > cx2) { x = cx1; y++; }
}

static int fake_transfer(int is_data, const uint8_t *b, size_t n)
{
    if (n > largest) largest = n;
    for (size_t i = 0; i < n; i++) {
        if (!is_data) { command = b[i]; nargs = 0; have_high = 0; continue; }
        if (command == 0x2C) {
            if (!have_high) { high = b[i]; have_high = 1; }
            else { put((uint16_t)(high << 8 | b[i])); have_high = 0; }
            continue;
        }
        if (nargs < 4) args[nargs++] = b[i];
        if (command == 0x36) madctl = args[0];
        if (command == 0x2A && nargs == 4) { cx1 = args[0] << 8 | args[1]; cx2 = args[2] << 8 | args[3]; x = cx1; }
        if (command == 0x2B && nargs == 4) { cy1 = args[0] << 8 | args[1]; cy2 = args[2] << 8 | args[3]; y = cy1; }
    }
    return 0;
}

/* Where a logical pixel lands for a clockwise rotation. */
static void expected(int rotation, int lx, int ly, int *px, int *py)
{
    switch (rotation) {
    case 90:  *px = W - 1 - ly; *py = lx; break;
    case 180: *px = W - 1 - lx; *py = H - 1 - ly; break;
    case 270: *px = ly; *py = H - 1 - lx; break;
    default:  *px = lx; *py = ly; break;
    }
}

static void check(const char *driver, int rotation)
{
    pui_display_config_t cfg; memset(&cfg, 0, sizeof(cfg));
    strcpy(cfg.driver, driver); cfg.width = W; cfg.height = H; cfg.rotation = rotation;
    memset(view, 0x55, sizeof(view));
    mirrored = strcmp(driver, "ili9341") == 0;
    largest = 0;
    lv_init();
    s_transfer = fake_transfer;
    lv_display_t *d = lcd_start(&cfg);
    assert(d);
    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_style_bg_color(scr, lv_color_black(), 0);
    lv_obj_set_style_bg_opa(scr, LV_OPA_COVER, 0);
    lv_obj_t *box = lv_obj_create(scr);
    lv_obj_remove_style_all(box);
    lv_obj_set_style_bg_color(box, lv_color_hex(0xFF0000), 0);
    lv_obj_set_style_bg_opa(box, LV_OPA_COVER, 0);
    lv_obj_set_pos(box, 2, 3); lv_obj_set_size(box, 5, 4);
    lv_refr_now(NULL);

    int lw = rotation % 180 ? H : W, lh = rotation % 180 ? W : H;
    static uint8_t want[H][W];
    memset(want, 0, sizeof(want));
    for (int ly = 0; ly < lh; ly++) for (int lx = 0; lx < lw; lx++) {
        int px, py;
        expected(rotation, lx, ly, &px, &py);
        want[py][px] = lx >= 2 && lx < 7 && ly >= 3 && ly < 7;
    }
    for (int py = 0; py < H; py++) for (int px = 0; px < W; px++) {
        uint16_t got = view[py][px], need = want[py][px] ? 0xF800 : 0x0000;  /* red, black */
        if (got != need) {
            printf("%s rotation %d: pixel %d,%d is %04x, want %04x\n", driver, rotation, px, py, got, need);
            exit(1);
        }
    }
    assert(largest <= 4096);  /* spidev default bufsiz */
    printf("%s rotation %3d ok, largest transfer %zu bytes\n", driver, rotation, largest);
    lv_display_delete(d);
    pui_drv_spi_deinit();
    lv_deinit();
}

int main(void)
{
    static const char *drivers[] = {"ili9341", "st7789"};
    for (int i = 0; i < 2; i++)
        for (int r = 0; r < 360; r += 90)
            check(drivers[i], r);
    puts("all ok");
    return 0;
}
