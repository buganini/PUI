#ifdef PUI_DRV_SPI

/* SH1106 monochrome OLED (132x64 RAM, usually a 128x64 or 128x32 panel).

   Buses (driver string key "bus"):
     spi4  SPI with a D/C GPIO (default when dc= is given)
     spi3  SPI without D/C: every byte goes out as 9 bits, D/C first; the
           words are packed into 8-bit transfers so any SPI controller works
     i2c   /dev/i2c-<i2c_bus> at <address> (default 1 and 0x3C)

   LVGL renders the whole frame in I1; each refresh converts it to the
   controller's pages (8 rows per byte, LSB on top) and sends only the
   changed column range of each page. Rotation is done in software,
   flip_x/flip_y and color_invert by the controller. */

#include "pui_lvgl.h"
#include <lvgl.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <linux/i2c-dev.h>
#include <linux/spi/spidev.h>

#include "linux_gpio.h"

#define SH1106_RAM_WIDTH 132
#define SH1106_MAX_BYTES 132  /* one page row of data */

lv_display_t *pui_drv_sh1106_init(const pui_display_config_t *cfg);
void pui_drv_sh1106_deinit(void);

typedef enum { BUS_SPI4, BUS_SPI3, BUS_I2C } sh1106_bus_t;

typedef struct {
    sh1106_bus_t bus;
    int fd;
    int dc;
    uint32_t speed;
    int address;
    /* Replaceable for tests: send len bytes as commands (0) or data (1). */
    int (*send)(int is_data, const uint8_t *bytes, size_t len);
} sh1106_io_t;

static sh1106_io_t s_io = { .fd = -1, .dc = -1 };
static int s_reset = -1;
static int s_width, s_height;       /* panel, in controller orientation */
static int s_rotation;              /* 0, 90, 180 or 270, clockwise */
static int s_column;                /* RAM column of panel column 0 */
static void *s_buf;                 /* LVGL I1 frame (palette first) */
static uint8_t *s_pages, *s_shown;  /* s_width * pages, frame being built / on the panel */
static int s_shown_valid;
static lv_display_t *s_disp;

/* ---- transports ---- */

static int spi_transfer(const uint8_t *bytes, size_t len)
{
    struct spi_ioc_transfer tr;
    memset(&tr, 0, sizeof(tr));
    tr.tx_buf = (unsigned long)bytes;
    tr.len = (uint32_t)len;
    tr.speed_hz = s_io.speed;
    tr.bits_per_word = 8;
    return ioctl(s_io.fd, SPI_IOC_MESSAGE(1), &tr) < 0 ? -1 : 0;
}

static int send_spi4(int is_data, const uint8_t *bytes, size_t len)
{
    gpio_set(s_io.dc, is_data);
    return spi_transfer(bytes, len);
}

/* Pack 9-bit words (D/C bit, then the byte MSB first) into a bit stream.
   Returns the number of bytes; trailing bits are zero, and the controller
   drops an incomplete word when CS rises. */
static size_t pack_9bit(int is_data, const uint8_t *bytes, size_t len, uint8_t *out)
{
    size_t bits = 0;
    memset(out, 0, (len * 9 + 7) / 8);
    for (size_t i = 0; i < len; i++) {
        uint16_t word = (uint16_t)((is_data ? 0x100 : 0) | bytes[i]);
        for (int b = 8; b >= 0; b--, bits++)
            if (word & (1u << b)) out[bits / 8] |= (uint8_t)(0x80 >> (bits % 8));
    }
    return (bits + 7) / 8;
}

static int send_spi3(int is_data, const uint8_t *bytes, size_t len)
{
    uint8_t out[(SH1106_MAX_BYTES * 9 + 7) / 8];
    while (len > 0) {
        size_t n = len > SH1106_MAX_BYTES ? SH1106_MAX_BYTES : len;
        if (spi_transfer(out, pack_9bit(is_data, bytes, n, out)) < 0) return -1;
        bytes += n;
        len -= n;
    }
    return 0;
}

static int send_i2c(int is_data, const uint8_t *bytes, size_t len)
{
    uint8_t out[1 + SH1106_MAX_BYTES];
    while (len > 0) {
        size_t n = len > SH1106_MAX_BYTES ? SH1106_MAX_BYTES : len;
        out[0] = is_data ? 0x40 : 0x00;  /* control byte: Co=0, D/C */
        memcpy(out + 1, bytes, n);
        if (write(s_io.fd, out, n + 1) != (ssize_t)(n + 1)) return -1;
        bytes += n;
        len -= n;
    }
    return 0;
}

static int cmds(const uint8_t *bytes, size_t len) { return s_io.send(0, bytes, len); }

/* ---- frame conversion ---- */

/* Logical (LVGL) pixel shown at panel pixel (x, y). */
static int frame_pixel(const uint8_t *frame, uint32_t stride, int x, int y)
{
    int lx, ly;
    switch (s_rotation) {
        case 90:  lx = y;               ly = s_width - 1 - x;  break;
        case 180: lx = s_width - 1 - x; ly = s_height - 1 - y; break;
        case 270: lx = s_height - 1 - y; ly = x;               break;
        default:  lx = x;               ly = y;                break;
    }
    return (frame[ly * stride + lx / 8] >> (7 - lx % 8)) & 1;
}

static void frame_to_pages(const uint8_t *frame, uint32_t stride)
{
    int pages = s_height / 8;
    memset(s_pages, 0, (size_t)s_width * pages);
    for (int y = 0; y < s_height; y++)
        for (int x = 0; x < s_width; x++)
            if (frame_pixel(frame, stride, x, y))
                s_pages[(y / 8) * s_width + x] |= (uint8_t)(1u << (y % 8));
}

static void send_changes(void)
{
    for (int page = 0; page < s_height / 8; page++) {
        const uint8_t *row = s_pages + page * s_width, *old = s_shown + page * s_width;
        int first = 0, last = s_width - 1;
        if (s_shown_valid) {
            while (first <= last && row[first] == old[first]) first++;
            while (last >= first && row[last] == old[last]) last--;
            if (first > last) continue;
        }
        int column = s_column + first;
        uint8_t address[] = { (uint8_t)(0xB0 | page), (uint8_t)(0x00 | (column & 0x0F)),
                              (uint8_t)(0x10 | (column >> 4)) };
        cmds(address, sizeof(address));
        s_io.send(1, row + first, (size_t)(last - first + 1));
    }
    memcpy(s_shown, s_pages, (size_t)s_width * (s_height / 8));
    s_shown_valid = 1;
}

static void flush_cb(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map)
{
    (void)area;
    (void)px_map;
    /* Full render mode: s_buf always holds the whole frame. */
    if (lv_display_flush_is_last(disp)) {
        const uint8_t *frame = (const uint8_t *)s_buf + LV_COLOR_INDEXED_PALETTE_SIZE(LV_COLOR_FORMAT_I1) * 4;
        frame_to_pages(frame, lv_draw_buf_width_to_stride(lv_display_get_horizontal_resolution(disp),
                                                          LV_COLOR_FORMAT_I1));
        send_changes();
    }
    lv_display_flush_ready(disp);
}

/* ---- controller ---- */

static int controller_init(const pui_display_config_t *cfg)
{
    int start = cfg->y_offset == PUI_OFFSET_UNSET ? 0 : cfg->y_offset;
    uint8_t seq[] = {
        0xAE,                                     /* display off */
        0xD5, 0x80,                               /* clock divide / oscillator */
        0xA8, (uint8_t)(s_height - 1),            /* multiplex ratio */
        0xD3, (uint8_t)(start & 0x3F),            /* display offset (COM shift) */
        0x40,                                     /* start line 0 */
        0xAD, 0x8B,                               /* DC-DC on */
        0x32,                                     /* pump voltage 8.0 V */
        (uint8_t)(cfg->flip_x ? 0xA0 : 0xA1),     /* segment remap */
        (uint8_t)(cfg->flip_y ? 0xC0 : 0xC8),     /* COM scan direction */
        0xDA, (uint8_t)(s_height > 32 ? 0x12 : 0x02), /* COM pins */
        0x81, 0x80,                               /* contrast */
        0xD9, 0x22,                               /* pre-charge */
        0xDB, 0x35,                               /* VCOM deselect */
        0xA4,                                     /* show RAM */
        (uint8_t)(cfg->color_invert ? 0xA7 : 0xA6),
    };
    if (cmds(seq, sizeof(seq)) < 0) return -1;
    /* Clear the whole RAM, including the columns the panel does not show. */
    uint8_t zero[SH1106_RAM_WIDTH] = { 0 };
    for (int page = 0; page < 8; page++) {
        uint8_t address[] = { (uint8_t)(0xB0 | page), 0x00, 0x10 };
        cmds(address, sizeof(address));
        s_io.send(1, zero, sizeof(zero));
    }
    uint8_t on = 0xAF;
    return cmds(&on, 1);
}

static uint32_t tick_get(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000 + ts.tv_nsec / 1000000);
}

static int open_bus(const pui_display_config_t *cfg)
{
    char path[64];
    const char *bus = cfg->bus;
    if (!*bus) bus = cfg->dc >= 0 ? "spi4" : "spi3";
    if (strcmp(bus, "i2c") == 0) {
        s_io.bus = BUS_I2C;
        s_io.send = send_i2c;
        s_io.address = cfg->address;
        snprintf(path, sizeof(path), "/dev/i2c-%d", cfg->i2c_bus);
        s_io.fd = open(path, O_RDWR);
        if (s_io.fd < 0 || ioctl(s_io.fd, I2C_SLAVE, cfg->address) < 0) {
            fprintf(stderr, "pui_lvgl: cannot open %s at 0x%02x\n", path, cfg->address);
            return -1;
        }
        return 0;
    }
    if (strcmp(bus, "spi4") == 0) {
        if (cfg->dc < 0) {
            fprintf(stderr, "pui_lvgl: sh1106 bus=spi4 needs dc=<gpio>\n");
            return -1;
        }
        s_io.bus = BUS_SPI4;
        s_io.send = send_spi4;
        s_io.dc = cfg->dc;
        gpio_export(cfg->dc);
    } else if (strcmp(bus, "spi3") == 0) {
        s_io.bus = BUS_SPI3;
        s_io.send = send_spi3;
    } else {
        fprintf(stderr, "pui_lvgl: unknown sh1106 bus '%s' (spi4, spi3 or i2c)\n", bus);
        return -1;
    }
    snprintf(path, sizeof(path), "/dev/spidev%d.%d", cfg->spi_bus, cfg->spi_device);
    s_io.fd = open(path, O_RDWR);
    if (s_io.fd < 0) {
        fprintf(stderr, "pui_lvgl: cannot open %s\n", path);
        return -1;
    }
    uint8_t mode = SPI_MODE_0, bits = 8;
    s_io.speed = cfg->baudrate > 0 ? (uint32_t)cfg->baudrate : 4000000;  /* SH1106: 4 MHz max */
    ioctl(s_io.fd, SPI_IOC_WR_MODE, &mode);
    ioctl(s_io.fd, SPI_IOC_WR_BITS_PER_WORD, &bits);
    ioctl(s_io.fd, SPI_IOC_WR_MAX_SPEED_HZ, &s_io.speed);
    return 0;
}

/* Everything after the bus is open; tests call it with their own s_io.send. */
static lv_display_t *sh1106_start(const pui_display_config_t *cfg)
{
    s_width = cfg->width;
    s_height = cfg->height;
    s_rotation = cfg->rotation;
    if (s_width <= 0 || s_width > SH1106_RAM_WIDTH || s_height <= 0 || s_height > 64 || s_height % 8) {
        fprintf(stderr, "pui_lvgl: sh1106 panel must be at most 132x64 with a height in whole pages\n");
        return NULL;
    }
    if (s_rotation != 0 && s_rotation != 90 && s_rotation != 180 && s_rotation != 270) {
        fprintf(stderr, "pui_lvgl: sh1106 rotation must be 0, 90, 180 or 270\n");
        return NULL;
    }
    /* Most panels are 128 columns centred in the 132-column RAM. */
    s_column = cfg->x_offset == PUI_OFFSET_UNSET ? (SH1106_RAM_WIDTH - s_width) / 2 : cfg->x_offset;
    if (s_column < 0 || s_column + s_width > SH1106_RAM_WIDTH) {
        fprintf(stderr, "pui_lvgl: sh1106 x_offset puts the panel outside the 132-column RAM\n");
        return NULL;
    }

    if (controller_init(cfg) < 0) {
        fprintf(stderr, "pui_lvgl: sh1106 does not respond\n");
        return NULL;
    }

    int w = s_width, h = s_height;
    if (s_rotation == 90 || s_rotation == 270) { int t = w; w = h; h = t; }
    size_t pages = (size_t)s_width * (s_height / 8);
    s_pages = malloc(pages);
    s_shown = malloc(pages);
    uint32_t size = lv_draw_buf_width_to_stride(w, LV_COLOR_FORMAT_I1) * h
                    + LV_COLOR_INDEXED_PALETTE_SIZE(LV_COLOR_FORMAT_I1) * 4;
    size_t align = LV_DRAW_BUF_ALIGN > sizeof(void *) ? LV_DRAW_BUF_ALIGN : sizeof(void *);
    if (posix_memalign(&s_buf, align, size) != 0) s_buf = NULL;
    if (!s_pages || !s_shown || !s_buf) return NULL;
    memset(s_buf, 0, size);
    s_shown_valid = 0;

    lv_tick_set_cb(tick_get);
    s_disp = lv_display_create(w, h);
    lv_display_set_color_format(s_disp, LV_COLOR_FORMAT_I1);
    lv_display_set_buffers(s_disp, s_buf, NULL, size, LV_DISPLAY_RENDER_MODE_FULL);
    lv_display_set_flush_cb(s_disp, flush_cb);
    return s_disp;
}

lv_display_t *pui_drv_sh1106_init(const pui_display_config_t *cfg)
{
    s_reset = cfg->reset;
    if (open_bus(cfg) < 0) {
        pui_drv_sh1106_deinit();
        return NULL;
    }
    gpio_reset(s_reset);
    lv_display_t *disp = sh1106_start(cfg);
    if (!disp) pui_drv_sh1106_deinit();
    return disp;
}

void pui_drv_sh1106_deinit(void)
{
    if (s_io.fd >= 0) {
        if (s_io.send) {
            uint8_t off = 0xAE;
            cmds(&off, 1);
        }
        close(s_io.fd);
    }
    s_io.fd = -1;
    s_io.dc = -1;
    s_io.send = NULL;
    free(s_buf);
    free(s_pages);
    free(s_shown);
    s_buf = NULL;
    s_pages = s_shown = NULL;
    s_disp = NULL;
}

#endif /* PUI_DRV_SPI */
