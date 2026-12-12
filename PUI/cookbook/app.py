import PUI as pui

from .vbox import *
from .adaptive import AdaptiveLayoutExample
from .adaptive_grid import AdaptiveGridExample
from .hbox import *
from .stack import *
from .grid import *
from .flow_grid import FlowGridExample
from .label import *
from .text import *
from .button import *
from .checkbox import *
from .drop import *
from .radiobutton import *
from .combobox import *
from .modal import *
from .imperative import *
from .progressbar import *
from .table import *
from .table_adapter import *
from .table_selection import *
from .tree import *
from .tree_adapter import *
from .timeline import *
from .textfield import *
from .textedit import *
from .maskedfield import *
from .scroll import *
from .canvas import *
from .heavycanvas import *
from .drawshapely import *
from .matplotlib import *
from .image import *
from .tab import *
from .binding import *
from .widget import *
from .mdi import *
from .splitter import *
from .views import *
from .refs import RefsExample

from .config import *

from pygments import highlight
from pygments.lexers import Python3Lexer
from pygments.formatters import HtmlFormatter

import inspect

# reloadium: after_reload
def after_reload(actions):
    PUIView.reload()

flags = {
    "PySide6": "Q",
    "flet": "F",
    "tkinter": "T",
    "textual": "X",
    "wx": "W",
    "web": "B",
    "pyodide": "Y",
    "lvgl": "L"
}
pages = [
    ("QFTXWBYL", "Adaptive Layout", AdaptiveLayoutExample),
    ("QFTXWBYL", "Vbox", VBoxExample),
    ("QFTXWBYL", "HBox", HBoxExample),
    ("QFTXWBYL", "Stack", StackExample),
    ("QTXWBYL", "Grid", GridExample),
    ("QTXWBYL", "Adaptive Grid", AdaptiveGridExample),
    ("QTXWBYL", "Flow Grid", FlowGridExample),
    ("QFTXWBYL", "Label", LabelExample),
    ("QFTXWBYL", "Text", TextExample),
    ("QFTXWBYL", "Button", ButtonExample),
    ("QFTXWBYL", "Checkbox", CheckboxExample),
    ("QFTXWBYL", "RadioButton", RadioButtonExample),
    ("QFTXWBYL", "Combobox", ComboboxExample),
    ("QFTXWBYL", "ProgressBar", ProgressBarExample),
    ("QFTXWBYL", "TimelineView", TimelineViewExample),
    ("QFTXWBYL", "TextField", TextFieldExample),
    ("QFTXWBYL", "TextEdit", TextEditExample),
    ("QFTXWBYL", "MaskedField", MaskedFieldExample),
    ("QFTXWBYL", "Scroll", ScrollExample),
    ("QFTWBYL", "Canvas", CanvasExample),
    ("QFTWBYL", "HeavyCanvas", HeavyCanvasExample),
    ("QWBL", "DrawShapely", DrawShapelyExample),
    ("QFWTBYL", "Matplotlib", MatplotlibCanvasExample),
    ("QFWTBYL", "Image", ImageExample),
    ("QFTXWBYL", "Tab", TabExample),
    ("QFTXWBYL", "Refs", RefsExample),
    ("QTXWBYL", "Views", ViewsExample),
    ("QFTXWBYL", "Table", TableExample),
    ("QFTXWBYL", "Table(Adapter)", TableAdapterExample),
    ("QFTXWBYL", "Table(Selection)", TableSelectionExample),
    ("QFTXWBYL", "Tree", TreeExample),
    ("QFTXWBYL", "Tree(Adapter)", TreeAdapterExample),
    ("QFTXWBYL", "State & Binding", BindingExample),
    ("Q", "WidgetWrapper", WidgetExample),
    ("QWBY", "Drop", DropExample),
    ("Q", "MDI", MdiExample),
    ("QFTXWBYL", "Splitter", SplitterExample),
    ("QFTXWBYL", "Modal", ModalExample),
    ("QTWFBYXL", "Imperative", ImperativeExample),
]

class Cookbook(Application):
    def __init__(self, *args, title=f'PUI Cookbook ({PUI_BACKEND})', **kwargs):
        super().__init__(*args, title=title, **kwargs)
        self.tkinter(theme="classic") # macOS's aqua doesn't respect background setting for some widgets

    def setup(self):
        self.state = State()
        initial_page = pui.Options.get('cookbook.page')
        self.state.page = next((p[1] for p in pages if p[1] == initial_page), pages[0][1])
        if PUI_BACKEND == "tkinter":
            try:
                import sv_ttk
            except ModuleNotFoundError as error:
                if error.name != "sv_ttk":
                    raise
            else:
                sv_ttk.set_theme("light", root=self.ui)

    def content(self):
        page_name = self.state('page').ref('cookbook.page').value
        page = next(p for p in pages if p[1] == page_name)
        with Window(size=(1024, 768)).ref('cookbook.window'):

            if PUI_BACKEND in ("PySide6", "wx", "tkinter", "flet", "web", "pyodide", "lvgl"):
                with MenuBar():
                    with Menu("Menu"):
                        MenuAction("Action").trigger(print, "action")
                        MenuAction("Action2").trigger(print, "action2")
                        with Menu("Submenu"):
                            MenuAction("Action3").trigger(print, "action3")
                            MenuAction("Action4").trigger(print, "action4")
                    with Menu("Menu2"):
                        MenuAction("Action5").trigger(print, "action5")
                        MenuAction("Action6").trigger(print, "action6")
                    Spacer()
                    with Menu("Menu3"):
                        MenuAction("Action7").trigger(print, "action7")
                        MenuAction("Action8").trigger(print, "action8")

            with HBox().debug():
                with VBox().id("menu-container").debug():
                    Label(f"PUI Cookbook ({PUI_BACKEND})")
                    with Scroll().layout(weight=1).id("menu-scroller").debug():
                        with VBox().id("menu-list").debug():
                            for p in pages:
                                weight = FontWeight.Bold if p[1] == page_name else FontWeight.Normal
                                Label(p[1]).style(fontWeight=weight).tStyle(
                                    fontWeight=weight,
                                ).click(self.select, p[1])
                            Spacer()

                with Splitter().layout(weight=1).id('example-panes'):
                    with VBox().layout(weight=1).id("code").debug():
                        Label("Code")
                        with Scroll(horizontal=None).layout(weight=1):
                            code = inspect.getsource(inspect.unwrap(page[2]))
                            if Html.pui_supported:
                                formatter = HtmlFormatter(style="monokai", noclasses=True)
                                highlighted_code = highlight(code, Python3Lexer(), formatter)
                                Html(
                                    f'<body bgcolor="#272822" text="#f8f8f2">{highlighted_code}</body>'
                                ).layout(padding=10).style(bgColor=0x272822, color=0xF8F8F2)
                            else:
                                Text(code).style(bgColor=0x272822, color=0xF8F8F2).tStyle(bgColor=0x272822, color=0xF8F8F2)

                    with VBox().layout(weight=1).id("result").debug():
                        Label("Result")
                        if flags[PUI_BACKEND] in page[0]:
                            page[2]()
                        else:
                            Label("Not Supported for this backend")

    def select(self, e, page):
        print("select", page)
        self.state.page = page

