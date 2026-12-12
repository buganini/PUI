"""Table(selection=...) on tkinter: whole-row selection bound to a row key; requires a display."""
import contextlib
import io
import unittest

from PUI import BaseBinding, BaseTableAdapter, State
from PUI.dom import recur_delete
from PUI.tkinter import Application, Window, VBox, Table, TableNode


class Adapter(BaseTableAdapter):
    def __init__(self, rows):
        self.rows = rows
        self.events = []

    def rowCount(self):
        return len(self.rows)

    def columnCount(self):
        return 2

    def data(self, row, col):
        return self.rows[row][col]

    def rowKey(self, row):
        return self.rows[row][0]

    def clicked(self, row, col):
        self.events.append(('click', row, col))


class TkTableSelectionTests(unittest.TestCase):
    def setUp(self):
        self.root = None
        self.callback_errors = []
        self.output = io.StringIO()
        self.stdout = contextlib.redirect_stdout(self.output)
        self.stdout.__enter__()

    def tearDown(self):
        if self.root is not None:
            recur_delete(self.root, self.root, True)
        self.stdout.__exit__(None, None, None)
        self.assertNotIn('<ERROR', self.output.getvalue(), self.output.getvalue())
        self.assertEqual(self.callback_errors, [])

    def mount(self, content):
        class Example(Application):
            def content(self):
                with Window(size=(600, 400)):
                    with VBox():
                        content()
        self.root = Example()
        self.sync()

    def mount_adapter(self, rows=None, selected=None):
        state = State()
        state.selected = selected
        adapter = Adapter(rows or [['a', 1], ['b', 2], ['c', 3]])
        self.mount(lambda: Table(adapter, selection=state('selected')))
        return adapter, state

    def sync(self):
        self.root.sync()
        self.root.ui.report_callback_exception = lambda *error: self.callback_errors.append(error)
        self.root.ui.update()

    @property
    def table(self):
        return self.root.children[0].children[0].children[0]

    def selected(self):
        table = self.table
        return [table._rows.index(key) for key in table.ui.selection()]

    def pick(self, row):
        # What the Treeview class bindings do for a click or an arrow key.
        table = self.table
        table.ui.focus(table._rows[row])
        table.ui.selection_set(table._rows[row])
        table.ui.event_generate('<<TreeviewSelect>>')
        self.root.ui.update()

    def test_binding_selects_row_by_key(self):
        _, state = self.mount_adapter(selected='b')
        self.assertEqual(str(self.table.ui.cget('selectmode')), 'browse')
        self.assertEqual(self.selected(), [1])
        self.assertEqual(self.table.ui.focus(), self.table._rows[1])
        state.selected = 'c'
        self.sync()
        self.assertEqual(self.selected(), [2])
        state.selected = None
        self.sync()
        self.assertEqual(self.selected(), [])

    def test_unknown_key_selects_nothing_and_keeps_binding(self):
        _, state = self.mount_adapter(selected='zzz')
        self.assertEqual(self.selected(), [])
        self.assertEqual(state.selected, 'zzz')

    def test_user_selection_writes_key(self):
        _, state = self.mount_adapter()
        self.assertEqual(self.selected(), [])
        self.pick(2)
        self.assertEqual(state.selected, 'c')
        self.sync()
        self.assertEqual(self.selected(), [2])

    def test_pointer_selects_and_still_clicks(self):
        adapter, state = self.mount_adapter(selected='a')
        table = self.table
        x, y, width, height = table.ui.bbox(table._rows[1], '1')
        for name in ('<Button-1>', '<ButtonRelease-1>'):
            table.ui.event_generate(name, x=x + width // 2, y=y + height // 2)
        self.root.ui.update()
        self.assertEqual(adapter.events, [('click', 1, 1)])
        self.assertEqual(state.selected, 'b')
        self.assertEqual(self.selected(), [1])

    def test_keyboard_selects(self):
        _, state = self.mount_adapter(selected='a')
        self.table.ui.focus_force()
        self.root.ui.update()
        self.table.ui.event_generate('<Down>')
        self.root.ui.update()
        self.assertEqual(state.selected, 'b')
        self.assertEqual(self.selected(), [1])

    def test_selection_follows_key_when_rows_reorder(self):
        adapter, state = self.mount_adapter(selected='b')
        adapter.rows = [['x', 0], ['c', 3], ['a', 1], ['b', 2]]
        self.sync()
        self.assertEqual(self.selected(), [3])
        self.assertEqual(state.selected, 'b')

    def test_removed_row_clears_view_but_not_binding(self):
        adapter, state = self.mount_adapter(selected='b')
        adapter.rows = [['a', 1], ['c', 3]]
        self.sync()
        self.assertEqual(self.selected(), [])
        self.assertEqual(state.selected, 'b')
        adapter.rows = [['a', 1], ['c', 3], ['b', 2]]
        self.sync()
        self.assertEqual(self.selected(), [2])

    def test_refresh_does_not_write_binding(self):
        adapter, state = self.mount_adapter(selected='b')
        writes = []
        state('selected').change(lambda *args: writes.append(args))
        for rows in ([['c', 3], ['b', 2], ['a', 1]], [['b', 2], ['a', 1]], [['a', 1]], [['a', 1], ['b', 2]]):
            adapter.rows = rows
            self.sync()
        self.assertEqual(state.selected, 'b')
        self.assertEqual(writes, [])
        self.assertEqual(self.selected(), [1])

    def test_rejected_write_restores_selection(self):
        class Fixed(BaseBinding):
            value = property(lambda self: 'a', lambda self, value: None)

        adapter = Adapter([['a', 1], ['b', 2]])
        self.mount(lambda: Table(adapter, selection=Fixed()))
        self.assertEqual(self.selected(), [0])
        self.pick(1)
        self.assertEqual(self.selected(), [0])

    def test_default_row_key_is_row_number(self):
        class Plain(BaseTableAdapter):
            def rowCount(self):
                return 3

            def columnCount(self):
                return 1

            def data(self, row, col):
                return row

        state = State()
        state.selected = 1
        adapter = Plain()
        self.mount(lambda: Table(adapter, selection=state('selected')))
        self.assertEqual(self.selected(), [1])
        self.pick(2)
        self.assertEqual(state.selected, 2)

    def test_declarative_rows_use_id(self):
        state = State()
        state.selected = 'second'
        order = ['first', 'second']

        def content():
            with Table(selection=state('selected')):
                for key in order:
                    with TableNode().id(key):
                        TableNode(key)
        self.mount(content)
        self.assertEqual(self.selected(), [1])
        self.pick(0)
        self.assertEqual(state.selected, 'first')
        order.reverse()
        self.sync()
        self.assertEqual(self.selected(), [1])

    def test_declarative_rows_without_id_use_row_number(self):
        state = State()
        state.selected = None

        def content():
            with Table(selection=state('selected')):
                for label in 'ABC':
                    with TableNode():
                        TableNode(label)
        self.mount(content)
        self.pick(2)
        self.assertEqual(state.selected, 2)
        self.sync()
        self.assertEqual(self.selected(), [2])

    def test_refresh_keeps_scroll_position(self):
        _, state = self.mount_adapter(rows=[['k%d' % i, i] for i in range(200)], selected='k0')
        ui = self.table.ui
        ui.yview_moveto(1)
        self.root.ui.update()
        position = ui.yview()
        self.assertGreater(position[0], 0)
        self.sync()
        self.assertEqual(ui.yview(), position)
        state.selected = 'k100'
        self.sync()
        self.assertNotEqual(ui.yview(), position)
        self.assertIsNotNone(ui.bbox(self.table._rows[100]) or None)

    def test_without_selection_is_unchanged(self):
        adapter = Adapter([['a', 1], ['b', 2]])
        self.mount(lambda: Table(adapter))
        table = self.table
        self.assertIsNone(table.selection)
        self.assertEqual(str(table.ui.cget('selectmode')), 'browse')
        self.pick(1)
        adapter.rows = [['b', 2], ['a', 1]]
        self.sync()
        # Native selection stays on the Treeview item, as before.
        self.assertEqual(self.table.ui.selection(), (table._rows[1],))

    def test_selection_must_be_a_binding(self):
        with self.assertRaises(TypeError):
            Table(selection='a')


if __name__ == '__main__':
    unittest.main()
