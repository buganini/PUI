"""Table(selection=...) on Textual: the cell cursor's row bound to a row key."""
import contextlib
import io
import unittest

from PUI import BaseTableAdapter, State
from PUI.dom import recur_delete
from PUI.textual import Application, Window, VBox, Table, TableNode


class Adapter(BaseTableAdapter):
    def __init__(self, rows):
        self.rows = rows

    def rowCount(self):
        return len(self.rows)

    def columnCount(self):
        return 2

    def data(self, row, col):
        return self.rows[row][col]

    def rowKey(self, row):
        return self.rows[row][0]


class Value:
    """Plain binding: a State binding would coerce a row number to the type it holds."""
    def __init__(self, value):
        self.value = value


class Example(Application):
    def __init__(self, content):
        super().__init__()
        self.build = content

    def content(self):
        with Window():
            with VBox():
                self.build()


class TextualTableSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.root = None
        self.output = io.StringIO()
        self.stdout = contextlib.redirect_stdout(self.output)
        self.stderr = contextlib.redirect_stderr(self.output)
        self.stdout.__enter__()
        self.stderr.__enter__()

    async def asyncTearDown(self):
        if self.root:
            recur_delete(self.root, self.root, False)
        self.stderr.__exit__(None, None, None)
        self.stdout.__exit__(None, None, None)
        self.assertNotIn('<ERROR', self.output.getvalue(), self.output.getvalue())

    @property
    def table(self):
        return self.root.children[0].children[0].children[0]

    @property
    def selected(self):
        ui = self.table.ui
        return ui.cursor_coordinate.row if ui.show_cursor else None

    async def sync(self, pilot):
        self.root.redraw()
        await pilot.pause()

    def adapter(self, rows=None, selected=None):
        self.state = State()
        self.state.selected = selected
        self.writes = []
        self.state('selected').change(lambda *args: self.writes.append(args))
        self.model = Adapter(rows or [['a', 1], ['b', 2], ['c', 3]])
        self.root = Example(lambda: Table(self.model, selection=self.state('selected')))

    def declarative(self, keys, selected=None, binding=None):
        self.state = State()
        self.state.selected = selected
        binding = binding or self.state('selected')
        self.keys = keys
        self.calls = []
        def content():
            with Table(selection=binding):
                for key in self.keys:
                    row = TableNode() if key is None else TableNode().id(key)
                    with row:
                        (TableNode(str(key)).click(lambda e, key=key: self.calls.append(('click', key)))
                         .dblclick(lambda e, key=key: self.calls.append(('double', key))))
                        TableNode('x')
        self.root = Example(content)

    async def test_binding_selects_row_by_key(self):
        self.adapter(selected='b')
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.assertEqual(self.table.ui.cursor_type, 'cell')
            self.assertEqual(self.selected, 1)
            self.state.selected = 'c'
            await pilot.pause()
            self.assertEqual(self.selected, 2)
            self.state.selected = None
            await pilot.pause()
            self.assertIsNone(self.selected)
            self.assertIsNone(self.state.selected)

    async def test_unknown_key_selects_nothing_and_keeps_binding(self):
        self.adapter(selected='zzz')
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            await self.sync(pilot)
            self.assertIsNone(self.selected)
            self.assertEqual(self.state.selected, 'zzz')
            self.assertEqual(self.writes, [])

    async def test_keyboard_selection_writes_key(self):
        self.adapter(selected='a')
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.table.ui.focus()
            await pilot.press('down')
            await pilot.pause()
            self.assertEqual(self.state.selected, 'b')
            self.assertEqual(self.selected, 1)
            await pilot.press('right')
            await pilot.pause()
            self.assertEqual(self.state.selected, 'b')
            self.assertEqual(self.table.ui.cursor_coordinate.column, 1)
            await pilot.press('down')
            await pilot.pause()
            self.assertEqual(self.state.selected, 'c')
            self.assertEqual(tuple(self.table.ui.cursor_coordinate), (2, 1))
            self.assertEqual(len(self.writes), 2)

    async def test_keyboard_selects_cursor_row_when_nothing_is_selected(self):
        self.adapter()
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.assertIsNone(self.selected)
            self.table.ui.focus()
            await pilot.press('enter', 'right')
            await pilot.pause()
            self.assertIsNone(self.state.selected)
            self.assertIsNone(self.selected)
            await pilot.press('down')
            await pilot.pause()
            self.assertEqual(self.state.selected, 'a')
            self.assertEqual(self.selected, 0)
            await pilot.press('down')
            await pilot.pause()
            self.assertEqual(self.state.selected, 'b')

    async def test_click_selection_writes_key_and_keeps_callbacks(self):
        self.declarative(['first', 'second', 'third'], selected='first')
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            await pilot.click(self.table.ui, offset=(2, 2))
            await pilot.pause()
            self.assertEqual(self.state.selected, 'third')
            self.assertEqual(self.selected, 2)
            self.assertEqual(self.calls, [])  # as without selection: the first click moves the cursor
            await pilot.click(self.table.ui, offset=(2, 2))
            await pilot.pause()
            self.assertEqual(self.calls, [('click', 'third')])
            await pilot.click(self.table.ui, offset=(2, 1), times=2)
            await pilot.pause()
            self.assertEqual(self.state.selected, 'second')
            self.assertIn(('double', 'second'), self.calls)

    async def test_click_selects_when_nothing_is_selected(self):
        self.declarative(['first', 'second'], selected=None)
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.assertIsNone(self.selected)
            await pilot.click(self.table.ui, offset=(2, 0))  # the hidden cursor's own cell
            await pilot.pause()
            self.assertEqual(self.state.selected, 'first')
            self.assertEqual(self.selected, 0)
            self.assertEqual(self.calls, [])
            self.state.selected = None
            await pilot.pause()
            self.assertIsNone(self.selected)
            await pilot.click(self.table.ui, offset=(2, 1))
            await pilot.pause()
            self.assertEqual(self.state.selected, 'second')
            self.assertEqual(self.selected, 1)

    async def test_click_outside_rows_leaves_nothing_selected(self):
        self.adapter()
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.assertTrue(self.table.ui.show_header)
            await pilot.click(self.table.ui, offset=(2, 0))  # column header
            await pilot.pause()
            self.assertIsNone(self.selected)
            self.assertIsNone(self.state.selected)
            self.assertEqual(self.writes, [])

    async def test_selection_follows_key_when_rows_reorder(self):
        self.adapter(selected='b')
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.model.rows = [['x', 0], ['c', 3], ['a', 1], ['b', 2]]
            await self.sync(pilot)
            self.assertEqual(self.selected, 3)
            self.model.rows = [['b', 2], ['x', 0], ['c', 3], ['a', 1]]  # same shape: rows update in place
            await self.sync(pilot)
            self.assertEqual(self.selected, 0)
            self.assertEqual(self.state.selected, 'b')
            self.assertEqual(self.writes, [])

    async def test_removed_row_clears_view_but_not_binding(self):
        self.adapter(selected='b')
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.model.rows = [['a', 1], ['c', 3]]
            await self.sync(pilot)
            self.assertIsNone(self.selected)
            self.assertEqual(self.state.selected, 'b')
            self.model.rows = [['a', 1], ['c', 3], ['b', 2]]
            await self.sync(pilot)
            self.assertEqual(self.selected, 2)
            self.assertEqual(self.writes, [])

    async def test_refresh_does_not_write_binding(self):
        self.adapter(selected='b')
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            for _ in range(3):
                self.model.rows = list(reversed(self.model.rows)) + [['n%d' % len(self.model.rows), 0]]
                await self.sync(pilot)
            self.assertEqual(self.state.selected, 'b')
            self.assertEqual(self.writes, [])

    async def test_declarative_rows_use_id_else_row_number(self):
        selection = Value('third')
        self.declarative(['first', None, 'third'], binding=selection)
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.assertEqual(self.selected, 2)
            self.table.ui.focus()
            await pilot.press('up')
            await pilot.pause()
            self.assertEqual(selection.value, 1)
            self.assertEqual(self.selected, 1)
            await pilot.press('up')
            await pilot.pause()
            self.assertEqual(selection.value, 'first')
            self.keys = ['third', 'first', None]
            await self.sync(pilot)
            self.assertEqual(self.selected, 1)
            self.assertEqual(selection.value, 'first')

    async def test_editing_still_targets_the_cursor_column(self):
        state = State()
        state.selected, state.a, state.b = 'r1', 'A', 'B'
        def content():
            with Table(selection=state('selected')):
                for key in ('r0', 'r1'):
                    with TableNode().id(key):
                        TableNode(state('a'))
                        TableNode(state('b'))
        self.root = Example(content)
        async with self.root.ui.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            self.table.ui.focus()
            await pilot.press('right', 'enter')
            await pilot.pause()
            editor = self.table.editor
            self.assertIsNotNone(editor)
            self.assertEqual(editor.field.value, 'B')
            editor.field.value = 'edited'
            await pilot.press('enter')
            await pilot.pause()
            self.assertEqual((state.a, state.b, state.selected), ('A', 'edited', 'r1'))
            self.assertEqual(tuple(self.table.ui.cursor_coordinate), (1, 1))

    async def test_refresh_keeps_scroll_and_changed_key_scrolls_into_view(self):
        self.adapter(rows=[['k%d' % i, i] for i in range(200)], selected='k0')
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            ui = self.table.ui
            ui.scroll_to(y=60, animate=False, force=True, immediate=True)
            await pilot.pause()
            self.assertEqual(ui.scroll_y, 60)
            await self.sync(pilot)
            self.assertEqual(ui.scroll_y, 60)
            self.model.rows = self.model.rows + [['tail', 0]]  # rebuilds the rows
            await self.sync(pilot)
            self.assertEqual(ui.scroll_y, 60)
            self.model.rows = self.model.rows[1:] + self.model.rows[:1]  # k0 moves to the end, in place
            await self.sync(pilot)
            self.assertEqual(self.selected, 200)
            self.assertEqual(ui.scroll_y, 60)
            self.state.selected = 'k150'
            await pilot.pause()
            await pilot.pause()
            self.assertEqual(self.selected, 149)
            self.assertNotEqual(ui.scroll_y, 60)
            top = ui.scroll_y
            self.assertTrue(top <= 149 < top + ui.size.height, (top, ui.size.height))
            self.assertEqual(self.writes, [('k150',)])

    async def test_without_selection_cursor_is_unbound(self):
        model = Adapter([['a', 1], ['b', 2]])
        self.root = Example(lambda: Table(model))
        async with self.root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            ui = self.table.ui
            self.assertIsNone(self.table.selection)
            self.assertTrue(ui.show_cursor)
            self.assertEqual(ui.cursor_type, 'cell')
            ui.focus()
            await pilot.press('down')
            await pilot.pause()
            self.assertEqual(ui.cursor_coordinate.row, 1)
            model.rows = [['b', 2], ['a', 1]]
            await self.sync(pilot)
            self.assertEqual(ui.cursor_coordinate.row, 1)
            self.assertTrue(ui.show_cursor)

    def test_selection_must_be_a_binding(self):
        with self.assertRaises(TypeError):
            Table(selection='a')


if __name__ == '__main__':
    unittest.main()
