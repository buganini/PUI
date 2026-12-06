#include "pui_lvgl.h"
#include <lvgl.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

/* ---- Driver config parsing: "name#key=value#..." ---- */


static void config_defaults(pui_display_config_t *cfg)
{
    memset(cfg, 0, sizeof(*cfg));
    cfg->width = 0;   /* resolved per driver after parsing */
    cfg->height = 0;
    cfg->rotation = 0;
    cfg->spi_bus = 0;
    cfg->spi_device = 0;
    cfg->dc = -1;
    cfg->cs = -1;
    cfg->reset = -1;
    cfg->backlight = -1;
    cfg->baudrate = 0;
    cfg->i2c_bus = 1;
    cfg->address = 0x3C;
}

/* Fixed panels have a native resolution; desktop windows default to 800x600. */
static void config_resolve(pui_display_config_t *cfg)
{
    int w = 800, h = 600;
    if (strcmp(cfg->driver, "sh1106") == 0) { w = 128; h = 64; }
    else if (strcmp(cfg->driver, "ili9341") == 0 || strcmp(cfg->driver, "st7789") == 0) { w = 240; h = 320; }
    if (cfg->width <= 0) cfg->width = w;
    if (cfg->height <= 0) cfg->height = h;
}

/* Panels (ili9341, st7789, sh1106) default to the mono theme (lit text on a
   dark background); desktop windows and headless keep LVGL's default theme.
   The monochrome sh1106 also defaults to a pixel font; anti-aliased fonts
   break up at 1 bit. */
static void config_resolve_theme(pui_display_config_t *cfg)
{
    int desktop = strcmp(cfg->driver, "sdl2") == 0 || strcmp(cfg->driver, "x11") == 0
               || strcmp(cfg->driver, "headless") == 0;
    if (!cfg->theme[0]) snprintf(cfg->theme, sizeof(cfg->theme), "%s", desktop ? "default" : "mono");
    if (cfg->font_size <= 0 && strcmp(cfg->driver, "sh1106") == 0) cfg->font_size = 8;
}

/* Closest bundled font to a pixel size: the Unscii pixel fonts (8, 16) or
   Montserrat (8-48). */
static const lv_font_t *font_for_size(int size, int unscii)
{
    if (unscii) return size >= 12 ? &lv_font_unscii_16 : &lv_font_unscii_8;
    static const lv_font_t *const montserrat[] = {
        &lv_font_montserrat_8, &lv_font_montserrat_10, &lv_font_montserrat_12,
        &lv_font_montserrat_14, &lv_font_montserrat_16, &lv_font_montserrat_18,
        &lv_font_montserrat_20, &lv_font_montserrat_22, &lv_font_montserrat_24,
        &lv_font_montserrat_26, &lv_font_montserrat_28, &lv_font_montserrat_30,
        &lv_font_montserrat_32, &lv_font_montserrat_34, &lv_font_montserrat_36,
        &lv_font_montserrat_38, &lv_font_montserrat_40, &lv_font_montserrat_42,
        &lv_font_montserrat_44, &lv_font_montserrat_46, &lv_font_montserrat_48,
    };
    int index = (size - 7) / 2;  /* 8 -> 0, 9-10 -> 1, ... */
    if (index < 0) index = 0;
    if (index > 20) index = 20;
    return montserrat[index];
}

static void set_theme(lv_display_t *disp, lv_theme_t *theme)
{
    lv_display_set_theme(disp, theme);
    /* The screen already exists; restyle it. Not the layers: a theme styles
       parentless objects as opaque screens, and the top layer would then
       cover everything. */
    lv_obj_t *screen = lv_display_get_screen_active(disp);
    if (screen) lv_theme_apply(screen);
}

static const lv_font_t *s_font = NULL;  /* the theme's text font */
static lv_font_t *s_loaded_font = NULL; /* from font=<path>, freed by deinit */

static int is_font_path(const char *font)
{
    size_t n = strlen(font);
    return strchr(font, '/') || (n > 4 && strcmp(font + n - 4, ".bin") == 0);
}

/* A binary font file (LVGL's format, e.g. from csrc/fonts/bdf_to_lvgl.py or
   lv_font_conv --format bin), read through the stdio driver ('A:'). */
static lv_font_t *load_font_file(const char *path)
{
    char fs_path[sizeof(((pui_display_config_t *)0)->font) + 2];
    snprintf(fs_path, sizeof(fs_path), "%c:%s", LV_FS_STDIO_LETTER, path);
    lv_font_t *font = lv_binfont_create(fs_path);
    if (!font) fprintf(stderr, "pui_lvgl: cannot load font file '%s'\n", path);
    return font;
}

const lv_font_t *pui_lvgl_font(void)
{
    return s_font ? s_font : LV_FONT_DEFAULT;
}

static void apply_theme(lv_display_t *disp, const pui_display_config_t *cfg)
{
    int mono = strcmp(cfg->theme, "mono") == 0;
    /* The font family defaults to Unscii with the mono theme, else Montserrat. */
    int unscii = mono;
    int tom_thumb = 0;
    if (strcmp(cfg->font, "unscii") == 0) unscii = 1;
    else if (strcmp(cfg->font, "montserrat") == 0) unscii = 0;
    else if (strcmp(cfg->font, "tom_thumb") == 0) {
        tom_thumb = 1;
#if defined(PUI_FONT_TOM_THUMB) && !PUI_FONT_TOM_THUMB
        fprintf(stderr, "pui_lvgl: font 'tom_thumb' is not compiled in (PUI_FONT_TOM_THUMB in lv_conf.h)\n");
#endif
    }
    else if (is_font_path(cfg->font))
        s_loaded_font = load_font_file(cfg->font);
    else if (cfg->font[0])
        fprintf(stderr, "pui_lvgl: unknown font '%s' (unscii, montserrat, tom_thumb or a .bin file)\n", cfg->font);
    /* Tom Thumb and font files have one size: font_size does not apply. */
    const lv_font_t *font = s_loaded_font ? s_loaded_font
        : tom_thumb ? &pui_font_tom_thumb
        : cfg->font_size > 0 || cfg->font[0]
        ? font_for_size(cfg->font_size > 0 ? cfg->font_size : 14, unscii) : LV_FONT_DEFAULT;
    s_font = font;
    if (mono) {
        set_theme(disp, lv_theme_mono_init(disp, true, font));
    } else {
        if (strcmp(cfg->theme, "default") != 0)
            fprintf(stderr, "pui_lvgl: unknown theme '%s' (default or mono)\n", cfg->theme);
        if (font != LV_FONT_DEFAULT)
            set_theme(disp, lv_theme_default_init(disp, lv_palette_main(LV_PALETTE_BLUE),
                                                             lv_palette_main(LV_PALETTE_RED),
                                                             LV_THEME_DEFAULT_DARK, font));
    }
}

static int parse_driver_config(const char *input, pui_display_config_t *cfg)
{
    config_defaults(cfg);
    if (!input || !*input) {
        strcpy(cfg->driver, "sdl2");
        config_resolve(cfg);
        config_resolve_theme(cfg);
        return 0;
    }
    /* Work on a copy so we can tokenize. */
    char *buf = strdup(input);
    if (!buf) return -1;

    char *saveptr = NULL;
    char *token = strtok_r(buf, "#", &saveptr);
    if (token) {
        snprintf(cfg->driver, sizeof(cfg->driver), "%s", token);
        /* Lowercase the driver name. */
        for (char *p = cfg->driver; *p; ++p)
            if (*p >= 'A' && *p <= 'Z') *p += 32;
    }

    while ((token = strtok_r(NULL, "#", &saveptr)) != NULL) {
        char *eq = strchr(token, '=');
        if (!eq) continue;
        *eq = '\0';
        const char *key = token;
        const char *val = eq + 1;

        if      (strcmp(key, "width") == 0)        cfg->width = atoi(val);
        else if (strcmp(key, "height") == 0)       cfg->height = atoi(val);
        else if (strcmp(key, "rotation") == 0 || strcmp(key, "rotate") == 0) cfg->rotation = atoi(val);
        else if (strcmp(key, "spi_bus") == 0)      cfg->spi_bus = atoi(val);
        else if (strcmp(key, "spi_device") == 0)   cfg->spi_device = atoi(val);
        else if (strcmp(key, "dc") == 0)           cfg->dc = atoi(val);
        else if (strcmp(key, "cs") == 0)           cfg->cs = atoi(val);
        else if (strcmp(key, "reset") == 0)        cfg->reset = atoi(val);
        else if (strcmp(key, "backlight") == 0)    cfg->backlight = atoi(val);
        else if (strcmp(key, "baudrate") == 0)     cfg->baudrate = atoi(val);
        else if (strcmp(key, "bus") == 0)          snprintf(cfg->bus, sizeof(cfg->bus), "%s", val);
        else if (strcmp(key, "i2c_bus") == 0)      cfg->i2c_bus = atoi(val);
        else if (strcmp(key, "address") == 0)      cfg->address = (int)strtol(val, NULL, 0);
        else if (strcmp(key, "theme") == 0)        snprintf(cfg->theme, sizeof(cfg->theme), "%s", val);
        else if (strcmp(key, "font_size") == 0 || strcmp(key, "fontSize") == 0) cfg->font_size = atoi(val);
        else if (strcmp(key, "font") == 0)         snprintf(cfg->font, sizeof(cfg->font), "%s", val);
    }
    free(buf);
    config_resolve(cfg);
    config_resolve_theme(cfg);
    return 0;
}

/* ---- Global state ---- */

static lv_display_t *s_display = NULL;
static int s_running = 0;
static pui_display_config_t s_config;

/* Forward declarations for drivers (defined in drv_*.c, linked at build time). */
#ifdef PUI_DRV_SDL2
extern lv_display_t *pui_drv_sdl2_init(int w, int h, const char *title, lv_group_t **group);
extern void pui_drv_sdl2_deinit(void);
#endif
#ifdef PUI_DRV_X11
extern lv_display_t *pui_drv_x11_init(int w, int h, const char *title);
extern void pui_drv_x11_deinit(void);
extern void pui_drv_x11_set_title(lv_display_t *disp, const char *title);
extern void pui_drv_x11_set_size(lv_display_t *disp, int w, int h);
extern int pui_drv_x11_alive(void);
#endif
#ifdef PUI_DRV_SPI
extern lv_display_t *pui_drv_spi_init(const pui_display_config_t *cfg);
extern void pui_drv_spi_deinit(void);
extern lv_display_t *pui_drv_sh1106_init(const pui_display_config_t *cfg);
extern void pui_drv_sh1106_deinit(void);
#endif

/* ---- Headless driver (always available; used for tests and snapshots) ---- */

#include <time.h>

static void *s_headless_buf = NULL;

static uint32_t headless_tick(void)
{
    static struct timespec start;
    static int started = 0;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    if (!started) { start = now; started = 1; }
    return (uint32_t)((now.tv_sec - start.tv_sec) * 1000 + (now.tv_nsec - start.tv_nsec) / 1000000);
}

static void headless_flush(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map)
{
    (void)area; (void)px_map;
    lv_display_flush_ready(disp);
}

static lv_display_t *headless_init(int w, int h)
{
    lv_tick_set_cb(headless_tick);
    lv_display_t *disp = lv_display_create(w, h);
    if (!disp) return NULL;
    size_t size = (size_t)w * 40 * 4;
    s_headless_buf = malloc(size);
    lv_display_set_buffers(disp, s_headless_buf, NULL, size, LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(disp, headless_flush);
    return disp;
}

/* ---- Init / deinit (mirrors CPPUI's LVGL::Runtime) ---- */

#define PUI_MAX_INPUTS 8

static lv_indev_t *s_inputs[PUI_MAX_INPUTS];   /* devices created by our driver */
static int s_input_count = 0;
static lv_group_t *s_group = NULL;             /* group we created, if any */
static lv_group_t *s_previous_group = NULL;

static void display_deleted(lv_event_t *e)
{
    /* The window was closed (or the display deleted by its driver). */
    (void)e;
    s_display = NULL;
}

static void input_deleted(lv_event_t *e)
{
    lv_indev_t *input = (lv_indev_t *)lv_event_get_target(e);
    for (int i = 0; i < s_input_count; i++) {
        if (s_inputs[i] == input) {
            s_inputs[i] = s_inputs[--s_input_count];
            break;
        }
    }
}

static int is_known_input(lv_indev_t *input, lv_indev_t **known, int count)
{
    for (int i = 0; i < count; i++)
        if (known[i] == input) return 1;
    return 0;
}

int pui_lvgl_init(const char *driver_config, const char *title)
{
    if (s_running) return 0;
    if (!title) title = "";

    if (parse_driver_config(driver_config, &s_config) != 0)
        return -1;

    lv_init();

    /* Remember existing input devices; the driver's new ones are ours to delete. */
    lv_indev_t *previous[PUI_MAX_INPUTS];
    int previous_count = 0;
    for (lv_indev_t *i = lv_indev_get_next(NULL); i && previous_count < PUI_MAX_INPUTS; i = lv_indev_get_next(i))
        previous[previous_count++] = i;
    s_previous_group = lv_group_get_default();
    s_group = NULL;

    lv_display_t *disp = NULL;
    if (strcmp(s_config.driver, "headless") == 0) {
        disp = headless_init(s_config.width, s_config.height);
        if (disp) {
            s_group = lv_group_create();
            lv_group_set_default(s_group);
        }
    }
#ifdef PUI_DRV_SDL2
    if (strcmp(s_config.driver, "sdl2") == 0) {
        disp = pui_drv_sdl2_init(s_config.width, s_config.height, title, &s_group);
    }
#endif
#ifdef PUI_DRV_X11
    if (strcmp(s_config.driver, "x11") == 0)
        disp = pui_drv_x11_init(s_config.width, s_config.height, title);
#endif
#ifdef PUI_DRV_SPI
    if (strcmp(s_config.driver, "ili9341") == 0 || strcmp(s_config.driver, "st7789") == 0)
        disp = pui_drv_spi_init(&s_config);
    if (strcmp(s_config.driver, "sh1106") == 0)
        disp = pui_drv_sh1106_init(&s_config);
#endif

    s_input_count = 0;
    for (lv_indev_t *i = lv_indev_get_next(NULL); i; i = lv_indev_get_next(i)) {
        if (is_known_input(i, previous, previous_count) || s_input_count >= PUI_MAX_INPUTS) continue;
        s_inputs[s_input_count++] = i;
        lv_indev_add_event_cb(i, input_deleted, LV_EVENT_DELETE, NULL);
    }

    if (!disp) {
        fprintf(stderr, "pui_lvgl: unsupported or unavailable driver '%s'\n", s_config.driver);
        s_running = 1;
        pui_lvgl_deinit();
        return -1;
    }
    s_display = disp;
    apply_theme(disp, &s_config);
    lv_display_add_event_cb(disp, display_deleted, LV_EVENT_DELETE, NULL);
    s_running = 1;
    return 0;
}

void pui_lvgl_deinit(void)
{
    if (!s_running) return;
    s_running = 0;
    if (lv_is_initialized()) {
        /* Input callbacks can refer to display driver data until deleted. */
        while (s_input_count > 0) {
            lv_indev_t *input = s_inputs[--s_input_count];
            lv_indev_remove_event_cb_with_user_data(input, input_deleted, NULL);
            lv_indev_delete(input);
        }
        if (s_display) {
            lv_display_remove_event_cb_with_user_data(s_display, display_deleted, NULL);
            lv_display_delete(s_display);
            s_display = NULL;
        }
        if (s_group) {
            lv_group_delete(s_group);
            lv_group_set_default(s_previous_group);
        }
    }
    s_display = NULL;
    s_group = s_previous_group = NULL;
    /* After the display: its widgets and theme refer to the font. */
    if (s_loaded_font && lv_is_initialized()) lv_binfont_destroy(s_loaded_font);
    s_loaded_font = NULL;
    s_font = NULL;
    s_input_count = 0;
    if (strcmp(s_config.driver, "headless") == 0) {
        free(s_headless_buf);
        s_headless_buf = NULL;
    }
#ifdef PUI_DRV_SDL2
    if (strcmp(s_config.driver, "sdl2") == 0) pui_drv_sdl2_deinit();
#endif
#ifdef PUI_DRV_X11
    if (strcmp(s_config.driver, "x11") == 0) pui_drv_x11_deinit();
#endif
#ifdef PUI_DRV_SPI
    if (strcmp(s_config.driver, "ili9341") == 0 || strcmp(s_config.driver, "st7789") == 0)
        pui_drv_spi_deinit();
    if (strcmp(s_config.driver, "sh1106") == 0)
        pui_drv_sh1106_deinit();
#endif
    /* SDL's own SDL_QUIT handling may already have deinitialized LVGL. */
    if (lv_is_initialized()) lv_deinit();
}

uint32_t pui_lvgl_timer_handler(void)
{
    if (!s_running) return 100;
    return lv_timer_handler();
}

int pui_lvgl_is_running(void)
{
    if (!s_running || !lv_is_initialized()) return 0;
#ifdef PUI_DRV_X11
    if (strcmp(s_config.driver, "x11") == 0 && !pui_drv_x11_alive()) return 0;
#endif
    return s_running && lv_display_get_next(NULL) != NULL;
}

/* ---- Helpers ---- */

static char s_driver_name[32];

const char *pui_parse_driver_name(const char *config)
{
    pui_display_config_t cfg;
    parse_driver_config(config, &cfg);
    snprintf(s_driver_name, sizeof(s_driver_name), "%s", cfg.driver);
    return s_driver_name;
}


/* ==== Extended API ==== */

/* ---- Display ---- */

void pui_lvgl_set_title(const char *title)
{
    if (!s_display || !lv_display_get_next(NULL)) return;
#if defined(PUI_DRV_SDL2) && LV_USE_SDL
    if (strcmp(s_config.driver, "sdl2") == 0)
        lv_sdl_window_set_title(s_display, title);
#endif
#if defined(PUI_DRV_X11) && LV_USE_X11
    if (strcmp(s_config.driver, "x11") == 0)
        pui_drv_x11_set_title(s_display, title);
#endif
    (void)title;
}

void pui_lvgl_set_size(int w, int h)
{
    if (!s_display || w <= 0 || h <= 0) return;
    if (lv_display_get_horizontal_resolution(s_display) == w &&
        lv_display_get_vertical_resolution(s_display) == h) return;
    /* Embedded panels have a fixed resolution. */
#if defined(PUI_DRV_X11) && LV_USE_X11
    if (strcmp(s_config.driver, "x11") == 0) {
        pui_drv_x11_set_size(s_display, w, h);
        return;
    }
#endif
    if (strcmp(s_config.driver, "sdl2") != 0 && strcmp(s_config.driver, "headless") != 0) return;
    if (strcmp(s_config.driver, "headless") == 0) {
        free(s_headless_buf);
        size_t size = (size_t)w * 40 * 4;
        s_headless_buf = malloc(size);
        lv_display_set_buffers(s_display, s_headless_buf, NULL, size, LV_DISPLAY_RENDER_MODE_PARTIAL);
    }
    lv_display_set_resolution(s_display, w, h);
}

