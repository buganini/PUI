from PUI import __version__
import PUI.lvgl

# Chosen before PUI.lvgl is used, so the build with the driver is loaded.
# Waveshare 1.3inch OLED HAT: 4-wire SPI on CE0, DC on GPIO 24, RST on GPIO 25.
PUI.lvgl.setDriver("sh1106#bus=spi4#spi_bus=0#spi_device=0#dc=24#reset=25#rotate=0#theme=mono#font_size=8")

from PUI.lvgl import *

class Example(Application):
    def content(self):
        with Window():
            with VBox():
                Label(f"PUI {__version__}")
                Label("Backend: LVGL")
                Label("Driver: SH1106")

root = Example()
root.run()
