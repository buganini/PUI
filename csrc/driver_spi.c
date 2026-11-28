#ifdef PUI_DRV_SPI

/* ILI9341 and ST7789 TFT LCDs over 4-wire SPI. Both take MIPI DCS commands:
   a column/row window (0x2A/0x2B), then pixels (0x2C), with MADCTL (0x36)
   setting the scan direction, which is how the display is rotated.

   LVGL renders RGB565_SWAPPED, the byte order the panels read (high byte
   first), in partial buffers; transfers are split to fit the spidev
   default buffer size. */

#include "pui_lvgl.h"
#include <lvgl.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <linux/spi/spidev.h>

#include "linux_gpio.h"

#define MADCTL_MY  0x80  /* row address order */
#define MADCTL_MX  0x40  /* column address order */
#define MADCTL_MV  0x20  /* row/column exchange */
#define MADCTL_BGR 0x08
#define SPI_CHUNK  4096  /* spidev's default bufsiz */

/* ---- bus ---- */

static int s_spi_fd = -1;
static int s_dc_pin = -1;
static int s_rst_pin = -1;
static int s_bl_pin = -1;
static uint32_t s_speed = 24000000;
static uint8_t *s_fb = NULL;
static lv_display_t *s_disp = NULL;

static int transfer_spi(int is_data, const uint8_t *data, size_t len)
{
    gpio_set(s_dc_pin, is_data);
    struct spi_ioc_transfer tr;
    memset(&tr, 0, sizeof(tr));
    tr.tx_buf = (unsigned long)data;
    tr.len = (uint32_t)len;
    tr.speed_hz = s_speed;
    return ioctl(s_spi_fd, SPI_IOC_MESSAGE(1), &tr) < 0 ? -1 : 0;
}

/* One transfer per chunk; the tests replace it with a fake controller. */
static int (*s_transfer)(int is_data, const uint8_t *data, size_t len) = transfer_spi;

static void spi_send(const uint8_t *data, size_t len, int is_data)
{
    while (len > 0) {
        size_t n = len < SPI_CHUNK ? len : SPI_CHUNK;
        s_transfer(is_data, data, n);
        data += n;
        len -= n;
    }
}

static void spi_cmd(uint8_t cmd)  { spi_send(&cmd, 1, 0); }
static void spi_data(const uint8_t *d, size_t n) { spi_send(d, n, 1); }
static void spi_cmd1(uint8_t cmd, uint8_t value) { spi_cmd(cmd); spi_data(&value, 1); }

/* ---- controllers ---- */

/* MADCTL bits for a clockwise rotation, applied on top of the panel's
   rotation-0 value. */
static uint8_t rotation_bits(int rotation)
{
    switch (rotation) {
    case 90:  return MADCTL_MV | MADCTL_MX;
    case 180: return MADCTL_MX | MADCTL_MY;
    case 270: return MADCTL_MV | MADCTL_MY;
    default:  return 0;
    }
}

static void controller_init(const pui_display_config_t *cfg)
{
    int ili9341 = strcmp(cfg->driver, "ili9341") == 0;
    /* ILI9341 modules are BGR and mirrored in X at rotation 0. */
    uint8_t madctl = (ili9341 ? MADCTL_MX | MADCTL_BGR : 0) ^ rotation_bits(cfg->rotation);
    spi_cmd(0x01); usleep(150000);  /* software reset */
    spi_cmd(0x11); usleep(500000);  /* sleep out */
    spi_cmd1(0x3A, 0x55);           /* 16-bit pixels */
    spi_cmd1(0x36, madctl);
    if (!ili9341) spi_cmd(0x21);    /* ST7789 panels need inversion on */
    spi_cmd(0x29); usleep(100000);  /* display on */
}

/* ---- LVGL ---- */

static void flush_cb(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map)
{
    int x1 = area->x1, y1 = area->y1, x2 = area->x2, y2 = area->y2;
    uint8_t ca[] = { x1 >> 8, x1 & 0xFF, x2 >> 8, x2 & 0xFF };
    uint8_t ra[] = { y1 >> 8, y1 & 0xFF, y2 >> 8, y2 & 0xFF };
    spi_cmd(0x2A); spi_data(ca, 4);  /* column window */
    spi_cmd(0x2B); spi_data(ra, 4);  /* row window */
    spi_cmd(0x2C);                   /* memory write */
    spi_data(px_map, (size_t)(x2 - x1 + 1) * (y2 - y1 + 1) * 2);
    lv_display_flush_ready(disp);
}

#include <time.h>

static uint32_t tick_get(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000 + ts.tv_nsec / 1000000);
}

/* Controller setup and the LVGL display, once the bus is open. */
static lv_display_t *lcd_start(const pui_display_config_t *cfg)
{
    int r = cfg->rotation;
    if (r != 0 && r != 90 && r != 180 && r != 270) {
        fprintf(stderr, "pui_lvgl: %s rotation must be 0, 90, 180 or 270\n", cfg->driver);
        return NULL;
    }
    controller_init(cfg);

    int w = cfg->width, h = cfg->height;
    if (r == 90 || r == 270) { int t = w; w = h; h = t; }

    s_disp = lv_display_create(w, h);
    if (!s_disp) return NULL;
    lv_display_set_color_format(s_disp, LV_COLOR_FORMAT_RGB565_SWAPPED);
    uint32_t stride = lv_draw_buf_width_to_stride(w, LV_COLOR_FORMAT_RGB565_SWAPPED);
    size_t buf_size = (size_t)stride * (h / 10 > 0 ? h / 10 : 1);  /* ~10% of the screen */
    s_fb = (uint8_t *)malloc(buf_size);
    if (!s_fb) return NULL;
    lv_display_set_buffers(s_disp, s_fb, NULL, (uint32_t)buf_size, LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(s_disp, flush_cb);
    return s_disp;
}

lv_display_t *pui_drv_spi_init(const pui_display_config_t *cfg)
{
    char path[64];
    snprintf(path, sizeof(path), "/dev/spidev%d.%d", cfg->spi_bus, cfg->spi_device);
    s_spi_fd = open(path, O_RDWR);
    if (s_spi_fd < 0) {
        fprintf(stderr, "pui_lvgl: cannot open %s\n", path);
        return NULL;
    }

    uint8_t mode = SPI_MODE_0;
    uint32_t speed = s_speed = cfg->baudrate > 0 ? (uint32_t)cfg->baudrate : 24000000;
    ioctl(s_spi_fd, SPI_IOC_WR_MODE, &mode);
    ioctl(s_spi_fd, SPI_IOC_WR_MAX_SPEED_HZ, &speed);

    s_dc_pin = cfg->dc;
    s_rst_pin = cfg->reset;
    s_bl_pin = cfg->backlight;

    if (s_dc_pin >= 0) gpio_export(s_dc_pin);
    gpio_reset(s_rst_pin);
    if (s_bl_pin >= 0) {
        gpio_export(s_bl_pin);
        gpio_set(s_bl_pin, 1);
    }

    lv_tick_set_cb(tick_get);
    return lcd_start(cfg);
}

void pui_drv_spi_deinit(void)
{
    if (s_bl_pin >= 0) gpio_set(s_bl_pin, 0);
    if (s_spi_fd >= 0) { close(s_spi_fd); s_spi_fd = -1; }
    free(s_fb); s_fb = NULL;
    s_disp = NULL;
}

#endif /* PUI_DRV_SPI */
