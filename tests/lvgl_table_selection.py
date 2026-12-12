"""Table(selection=...) on LVGL: whole-row selection bound to a row key.

    PYTHONPATH=. env/bin/python tests/lvgl_table_selection.py

One headless application; each test installs the content it shows.
"""
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

os.environ['PUI_BACKEND'] = 'lvgl'
os.environ['PUI_LVGL_DRIVER'] = 'headless#width=800#height=600'

from PUI import BaseTableAdapter
from PUI.state import State
from PUI.lvgl import Application, Window, VBox, Table, TableNode
from PUI.lvgl.base import ffi, lib
from PUI.lvgl.testing import settle, find, tap, snapshot_rgb

ROOT = Path(__file__).resolve().parents[1]


class Adapter(BaseTableAdapter):
    columnHeader = rowHeader = None  # no header row/column: native rows are data rows

    def __init__(self, rows):
        self.rows = rows
        self.clicks = []

    def rowCount(self):
        return len(self.rows)

    def columnCount(self):
        return 2

    def data(self, row, col):
        return self.rows[row][col]

    def rowKey(self, row):
        return self.rows[row][0]

    def clicked(self, row, col):
        self.clicks.append((row, col))


class Editable(Adapter):
    def editable(self, row, col):
        return True

    def editData(self, row, col):
        return self.rows[row][col]

    def setData(self, row, col, value):
        self.rows[row][col] = value


class App(Application):
    scene = None

    def content(self):
        with Window(title='Table selection', size=(800, 600)):
            with VBox().layout(weight=1):
                if self.scene is not None:
                    self.scene()


def row_height(table):
    # Rows are one text line plus the cell padding (4 + 4).
    return lib.lv_obj_get_style_text_font(table.ui, lib.LV_PART_ITEMS).line_height + 8


def inset(table):
    return (lib.lv_obj_get_height(table.ui) - lib.lv_obj_get_content_height(table.ui)) // 2


def highlighted(table, count):
    """Native rows (headers included) drawn with the selection background."""
    w, h, rows = snapshot_rgb(table.ui)
    height, edge = row_height(table), inset(table)
    result = []
    for r in range(count):
        y = edge + r * height + height // 2 - lib.lv_obj_get_scroll_y(table.ui)
        if 0 <= y < h and max(rows[y][(edge + 3) * 3:(edge + 4) * 3]) < 128:  # in the cell's left padding
            result.append(r)
    return result


def tap_cell(table, row, x=30):
    area = ffi.new('lv_area_t *')
    lib.lv_obj_get_coords(table.ui, area)
    height, edge = row_height(table), inset(table)
    tap(area.x1 + edge + x, area.y1 + edge + row * height + height // 2)


class TableSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App()
        cls.app.redraw()
        settle(cls.app)

    def show(self, scene):
        self.app.scene = None
        self.sync()  # a new table, not the previous test's
        self.app.scene = scene
        self.sync()

    def sync(self):
        self.app.redraw()
        settle(self.app)

    @property
    def table(self):
        return find(self.app, lambda n: isinstance(n, Table))

    def mount(self, rows=None, selected=None, adapter=Adapter, **kwargs):
        state = State()
        state.selected = selected
        model = adapter(rows or [['a', 1], ['b', 2], ['c', 3]])
        self.show(lambda: Table(model, selection=state('selected'), **kwargs))
        return model, state

    def selected(self):
        """The selected native row, checked against what is drawn."""
        table = self.table
        row = table._native.store.get('selected')
        self.assertEqual(highlighted(table, lib.lv_table_get_row_count(table.ui)), [] if row is None else [row])
        return row

    def test_binding_selects_row_by_key(self):
        _, state = self.mount(selected='b')
        self.assertEqual(self.selected(), 1)
        state.selected = 'c'
        self.sync()
        self.assertEqual(self.selected(), 2)
        state.selected = None
        self.sync()
        self.assertIsNone(self.selected())

    def test_unknown_key_selects_nothing_and_keeps_binding(self):
        _, state = self.mount(selected='zzz')
        self.assertIsNone(self.selected())
        self.assertEqual(state.selected, 'zzz')

    def test_pointer_press_writes_key(self):
        model, state = self.mount()
        tap_cell(self.table, 2)
        settle(self.app)
        self.assertEqual(state.selected, 'c')
        self.assertEqual(self.selected(), 2)
        self.assertEqual(model.clicks, [(2, 0)])  # the click callback still runs

    def test_header_row_is_not_selectable(self):
        class Headed(Adapter):
            def columnHeader(self, col):
                return 'H' + str(col)

            def rowHeader(self, row):
                return 'R' + str(row)

        model, state = self.mount(selected='a', adapter=Headed)
        self.assertEqual(self.selected(), 1)  # the header row comes first
        tap_cell(self.table, 0)
        settle(self.app)
        self.assertEqual(state.selected, 'a')
        tap_cell(self.table, 3)
        settle(self.app)
        self.assertEqual(state.selected, 'c')
        self.assertEqual(self.selected(), 3)

    def test_keypad_moves_selection(self):
        _, state = self.mount(selected='a')
        for key, expected in ((lib.LV_KEY_DOWN, 'b'), (lib.LV_KEY_DOWN, 'c'), (lib.LV_KEY_UP, 'b')):
            lib.lv_obj_send_event(self.table.ui, lib.LV_EVENT_KEY, ffi.new('uint32_t *', key))
            settle(self.app)
            self.assertEqual(state.selected, expected)
        self.assertEqual(self.selected(), 1)

    def test_selection_follows_key_when_rows_reorder(self):
        model, state = self.mount(selected='b')
        model.rows = [['x', 0], ['c', 3], ['a', 1], ['b', 2]]
        self.sync()
        self.assertEqual(self.selected(), 3)
        self.assertEqual(state.selected, 'b')

    def test_removed_row_clears_view_but_not_binding(self):
        model, state = self.mount(selected='b')
        model.rows = [['a', 1], ['c', 3]]
        self.sync()
        self.assertIsNone(self.selected())
        self.assertEqual(state.selected, 'b')
        model.rows = [['a', 1], ['c', 3], ['b', 2]]
        self.sync()
        self.assertEqual(self.selected(), 2)

    def test_refresh_does_not_write_binding(self):
        model, state = self.mount(selected='b')
        writes = []
        state('selected').change(lambda *args: writes.append(args))
        for _ in range(3):
            model.rows = list(reversed(model.rows))
            self.sync()
        self.assertEqual(state.selected, 'b')
        self.assertEqual(writes, [])

    def test_default_row_key_is_row_number(self):
        class Plain(BaseTableAdapter):
            def rowCount(self):
                return 3

            def columnCount(self):
                return 1

            def data(self, row, col):
                return 'row %d' % row

        state = State()
        state.selected = 1
        model = Plain()
        self.show(lambda: Table(model, selection=state('selected')))
        self.assertEqual(self.selected(), 2)  # the adapter's default headers come first
        tap_cell(self.table, 3)
        settle(self.app)
        self.assertEqual(state.selected, 2)

    def test_declarative_rows_use_id(self):
        state = State()
        state.selected = 'second'

        def scene():
            with Table(selection=state('selected')):
                with TableNode().id('first'):
                    TableNode('A')
                with TableNode().id('second'):
                    TableNode('B')

        self.show(scene)
        self.assertEqual(self.selected(), 1)
        tap_cell(self.table, 0)
        settle(self.app)
        self.assertEqual(state.selected, 'first')
        self.assertEqual(self.selected(), 0)

    def test_declarative_rows_without_id_use_row_number(self):
        state = State()
        state.selected = None

        def scene():
            with Table(selection=state('selected')):
                for label in 'ABC':
                    with TableNode():
                        TableNode(label)

        self.show(scene)
        tap_cell(self.table, 2)
        settle(self.app)
        self.assertEqual(state.selected, 2)
        self.assertEqual(self.selected(), 2)

    def test_refresh_keeps_scroll_position(self):
        rows = [['k%d' % i, i] for i in range(200)]
        model, state = self.mount(rows=rows, selected='k0')
        obj = self.table.ui
        lib.lv_obj_scroll_to(obj, 0, 50 * row_height(self.table), lib.LV_ANIM_OFF)
        settle(self.app)
        position = lib.lv_obj_get_scroll_y(obj)
        self.assertGreater(position, 0)
        model.rows = [list(row) for row in model.rows]
        self.sync()
        self.assertEqual(lib.lv_obj_get_scroll_y(self.table.ui), position)
        state.selected = 'k150'
        self.sync()
        deadline = time.monotonic() + 3  # the row scrolls into view with an animation
        while time.monotonic() < deadline and 150 not in highlighted(self.table, 200):
            time.sleep(0.02)
            settle(self.app, 1)
        self.assertEqual(highlighted(self.table, 200), [150])
        self.assertNotEqual(lib.lv_obj_get_scroll_y(self.table.ui), position)

    def test_editing_keeps_working(self):
        model, state = self.mount(adapter=Editable)
        lib.lv_table_set_selected_cell(self.table.ui, 1, 1)
        settle(self.app)  # as the first click of a double click: it selects the row
        self.assertEqual(state.selected, 'b')
        lib.lv_obj_send_event(self.table.ui, lib.LV_EVENT_DOUBLE_CLICKED, ffi.NULL)
        settle(self.app)
        editor = self.table.editor
        self.assertIsNotNone(editor)
        lib.lv_textarea_set_text(editor.field, b'7')
        editor.save()
        settle(self.app)
        self.assertIsNone(self.table.editor)
        self.assertEqual(model.rows[1][1], 7)
        self.assertEqual(self.selected(), 1)

    def test_without_selection_nothing_changes(self):
        model = Adapter([['a', 1], ['b', 2], ['c', 3]])
        self.show(lambda: Table(model))
        table = self.table
        self.assertIsNone(table.selection)
        self.assertFalse(lib.lv_obj_has_flag(table.ui, lib.LV_OBJ_FLAG_SEND_DRAW_TASK_EVENTS))
        tap_cell(table, 1)
        settle(self.app)
        self.assertEqual(model.clicks, [(1, 0)])
        self.assertEqual(highlighted(self.table, 3), [])
        self.assertIsNone(self.table._native.store.get('selected'))

    def test_selection_can_be_removed(self):
        model, state = self.mount(selected='b')
        self.app.scene = lambda: Table(model)
        self.sync()
        self.assertIsNone(self.selected())
        self.assertFalse(lib.lv_obj_has_flag(self.table.ui, lib.LV_OBJ_FLAG_SEND_DRAW_TASK_EVENTS))
        tap_cell(self.table, 2)
        settle(self.app)
        self.assertEqual(state.selected, 'b')

    def test_selection_must_be_a_binding(self):
        with self.assertRaises(TypeError):
            Table(selection='a')


MONO_CHECK = """
import PUI.lvgl
PUI.lvgl.setDriver('headless#width=128#height=64#theme=mono#font_size=8')
from PUI.state import State
from PUI.lvgl import *
from PUI.lvgl.base import lib
from PUI.lvgl.testing import settle, find, snapshot_rgb
state = State()
state.selected = 1
class App(Application):
    def content(self):
        with Window():
            with Table(selection=state('selected')):
                for label in ('one', 'two', 'three'):
                    with TableNode():
                        TableNode(label)
app = App(); app.redraw(); settle(app)
table = find(app, lambda n: isinstance(n, Table))
w, h, rows = snapshot_rgb(table.ui)
height = lib.lv_obj_get_style_text_font(table.ui, lib.LV_PART_ITEMS).line_height + 8
edge = (lib.lv_obj_get_height(table.ui) - lib.lv_obj_get_content_height(table.ui)) // 2
for r in range(3):
    band = [rows[y][x * 3] for y in range(edge + r * height + 2, edge + (r + 1) * height - 2)
            for x in range(edge + 2, edge + 40)]
    print(sum(1 for value in band if value > 127), sum(1 for value in band if value <= 127))
"""


class MonoTheme(unittest.TestCase):
    def test_selected_row_is_inverted(self):
        """Lit text on a dark panel: the selected row is dark text on a lit bar."""
        run = subprocess.run([sys.executable, '-c', MONO_CHECK], capture_output=True, text=True,
                             cwd=ROOT, env=dict(os.environ, PYTHONPATH=str(ROOT)), timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr[-4000:])
        (lit0, dark0), (lit1, dark1), (lit2, dark2) = (tuple(map(int, line.split())) for line in run.stdout.splitlines())
        for lit, dark in ((lit0, dark0), (lit2, dark2)):
            self.assertGreater(dark, lit)
            self.assertGreater(lit, 0)  # the text
        self.assertGreater(lit1, dark1)
        self.assertGreater(dark1, 0)  # the text stays legible


if __name__ == '__main__':
    unittest.main()
