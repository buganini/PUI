#ifndef LV_CONF_H
#define LV_CONF_H
#define LV_COLOR_DEPTH 32
#define LV_USE_STDLIB_MALLOC LV_STDLIB_CLIB
#define LV_USE_LOG 0
#define LV_DEF_REFR_PERIOD 16
/* Pixel fonts: crisp on 1-bit displays (the sh1106 default). */
#define LV_FONT_UNSCII_8  1
#define LV_FONT_UNSCII_16 1
#define LV_FONT_MONTSERRAT_8  1
#define LV_FONT_MONTSERRAT_10 1
#define LV_FONT_MONTSERRAT_12 1
#define LV_FONT_MONTSERRAT_14 1
#define LV_FONT_MONTSERRAT_16 1
#define LV_FONT_MONTSERRAT_18 1
#define LV_FONT_MONTSERRAT_20 1
#define LV_FONT_MONTSERRAT_22 1
#define LV_FONT_MONTSERRAT_24 1
#define LV_FONT_MONTSERRAT_26 1
#define LV_FONT_MONTSERRAT_28 1
#define LV_FONT_MONTSERRAT_30 1
#define LV_FONT_MONTSERRAT_32 1
#define LV_FONT_MONTSERRAT_34 1
#define LV_FONT_MONTSERRAT_36 1
#define LV_FONT_MONTSERRAT_38 1
#define LV_FONT_MONTSERRAT_40 1
#define LV_FONT_MONTSERRAT_42 1
#define LV_FONT_MONTSERRAT_44 1
#define LV_FONT_MONTSERRAT_46 1
#define LV_FONT_MONTSERRAT_48 1
/* PUI's own fonts (csrc/fonts.cmake): Tom Thumb 3x5, font=tom_thumb. */
#define PUI_FONT_TOM_THUMB 1
#define LV_USE_FS_STDIO 1
#define LV_FS_STDIO_LETTER 'A'
#define LV_USE_LODEPNG 1
#define LV_USE_TJPGD 1
#define LV_USE_SNAPSHOT 1
#if defined(PUI_DRV_SDL2) && PUI_DRV_SDL2
#define LV_USE_SDL 1
#define LV_SDL_MOUSEWHEEL_MODE LV_SDL_MOUSEWHEEL_MODE_CROWN
#define LV_SDL_INCLUDE_PATH <SDL.h>
/* Closing the last window ends the main loop instead of exit(0). */
#define LV_SDL_DIRECT_EXIT 0
#else
#define LV_USE_SDL 0
#endif
#if defined(PUI_DRV_X11) && PUI_DRV_X11
#define LV_USE_X11 1
#define LV_X11_DIRECT_EXIT 0
#else
#define LV_USE_X11 0
#endif
#endif
