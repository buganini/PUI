#ifndef PUI_LVGL_H
#define PUI_LVGL_H

/* Display/driver bring-up only. Widgets are driven from Python through
   cffi declarations of the LVGL API itself (see PUI/lvgl/build_lvgl_cffi.py). */

#include <stdint.h>
#include <lvgl.h>

/* Bold Montserrat faces and Tom Thumb, compiled in by csrc/fonts.cmake. */
LV_FONT_DECLARE(cppui_font_montserrat_bold_14)
LV_FONT_DECLARE(cppui_font_montserrat_bold_28)
#if !defined(PUI_FONT_TOM_THUMB) || PUI_FONT_TOM_THUMB
LV_FONT_DECLARE(pui_font_tom_thumb)
#else
/* Turned off in lv_conf.h: the name (also used through cffi) stands for the
   default font, and font=tom_thumb warns. */
#define pui_font_tom_thumb (*LV_FONT_DEFAULT)
#endif

typedef struct {
    char driver[32];
    int  width, height;
    int  rotation;
    int  spi_bus, spi_device;
    int  dc, cs, reset, backlight;
    int  baudrate;             /* 0: the driver's default */
    char bus[8];               /* sh1106: spi4, spi3 or i2c */
    int  i2c_bus, address;     /* sh1106 over I2C: /dev/i2c-N and 7-bit address */
    char theme[16];            /* "default" or "mono"; empty: the driver's choice */
    int  font_size;            /* default font size in px; 0: the driver's choice */
    char font[256];            /* "unscii", "montserrat", "tom_thumb" or a binary font file
                                  (a path with "/" or ending in .bin); empty: by theme */
} pui_display_config_t;



/* Parse "driver#key=val#..." and bring up the display.
   Drivers: headless (always), sdl2, x11, ili9341/st7789/sh1106 (spi build).
   title names the desktop window (SDL2/X11). Returns 0 on success, -1 on error. */
int  pui_lvgl_init(const char *driver_config, const char *title);
void pui_lvgl_deinit(void);

/* The default text font: the theme's, as picked by the font and font_size
   keys (a font file loaded with font=<path> included). */
const lv_font_t *pui_lvgl_font(void);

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
