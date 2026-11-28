#ifndef PUI_LVGL_H
#define PUI_LVGL_H

/* Display/driver bring-up only. Widgets are driven from Python through
   cffi declarations of the LVGL API itself (see PUI/lvgl/build_lvgl_cffi.py). */

#include <stdint.h>
#include <lvgl.h>

/* Bold Montserrat faces compiled in by csrc/fonts.cmake. */
LV_FONT_DECLARE(cppui_font_montserrat_bold_14)
LV_FONT_DECLARE(cppui_font_montserrat_bold_28)

typedef struct {
    char driver[32];
    int  width, height;
    int  rotation;
    int  x_offset, y_offset;
    int  flip_x, flip_y;
    int  color_invert;
    int  spi_bus, spi_device;
    int  dc, cs, reset, backlight;
    int  baudrate;             /* 0: the driver's default */
    char bus[8];               /* sh1106: spi4, spi3 or i2c */
    int  i2c_bus, address;     /* sh1106 over I2C: /dev/i2c-N and 7-bit address */
    char theme[16];            /* "default" or "mono"; empty: the driver's choice */
    int  font_size;            /* default font size in px; 0: the driver's choice */
} pui_display_config_t;

/* x_offset/y_offset left out of the driver string; a driver picks its own. */
#define PUI_OFFSET_UNSET (-32768)


/* Parse "driver#key=val#..." and bring up the display.
   Drivers: headless (always), sdl2, x11, ili9341/st7789/sh1106 (spi build).
   title names the desktop window (SDL2/X11). Returns 0 on success, -1 on error. */
int  pui_lvgl_init(const char *driver_config, const char *title);
void pui_lvgl_deinit(void);

/* Run one LVGL timer tick; returns ms until next call is useful. */
uint32_t pui_lvgl_timer_handler(void);

/* Non-zero while the display is still alive. */
int pui_lvgl_is_running(void);

/* Desktop window title / resolution (no-op on fixed panels). */
void pui_lvgl_set_title(const char *title);
void pui_lvgl_set_size(int w, int h);

/* Parse "driver#k=v#..." — exposed so Python tests can validate format. */
const char *pui_parse_driver_name(const char *config);

#endif /* PUI_LVGL_H */
