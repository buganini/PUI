"""env/bin/python -m unittest discover -s tests -p flet_table_selection.py -v"""
import asyncio
import contextlib
import io
import unittest

import msgpack
from flet.messaging.session import Session
from flet_regression import RecordingConnection
from PUI import State
from PUI.dom import recur_delete
from PUI.flet import Application, Window, Table, TableNode, BaseTableAdapter


class Adapter(BaseTableAdapter):
    rowHeader = columnHeader = None

    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def rowCount(self):
        return len(self.rows)

    def columnCount(self):
        return 2

    def data(self, row, col):
        return self.rows[row][col]

    def rowKey(self, row):
        return self.rows[row][0]

    def clicked(self, row, col):
        self.calls.append(('click', row, col))

    def dblclicked(self, row, col):
        self.calls.append(('double', row, col))


class FletTableSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = RecordingConnection(asyncio.get_running_loop())
        self.session = Session(self.connection)
        msgpack.packb(self.session.get_page_patch(), default=self.connection.encoder)
        self.root = None

    async def asyncTearDown(self):
        if self.root is not None:
            recur_delete(self.root, self.root, True)
        await asyncio.sleep(0)

    async def mount(self, content):
        class Example(Application):
            def content(self):
                with Window():
                    content()
        self.root = Example()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            await self.root.flet_app(self.session.page)
        self.assertNotIn('<ERROR', output.getvalue())

    async def mount_adapter(self, rows=None, selected=None):
        state = State()
        state.selected = selected
        adapter = Adapter(rows or [['a', 1], ['b', 2], ['c', 3]])
        await self.mount(lambda: Table(adapter, selection=state('selected')))
        return adapter, state

    @property
    def table(self):
        return self.root.children[0].children[0]

    def selected(self):
        return [r for r, row in enumerate(self.table.ui.rows) if row.selected]

    def sync(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.root.sync()
        self.assertNotIn('<ERROR', output.getvalue())
        if self.table.hscroll.controls:
            self.table.ui.before_update()

    async def event(self, control, name):
        output = io.StringIO()
        with self.assertNoLogs('flet', level='ERROR'), contextlib.redirect_stdout(output):
            await self.session.dispatch_event(control._i, name, None)
            # select_row() schedules the redraw on the loop.
            for _ in range(3):
                await asyncio.sleep(0)
        self.assertNotIn('<ERROR', output.getvalue())

    async def test_rows_are_selectable_without_checkbox_column(self):
        await self.mount_adapter()
        self.assertFalse(self.table.ui.show_checkbox_column)
        self.assertEqual(self.selected(), [])
        self.assertTrue(all(row.on_select_change is not None for row in self.table.ui.rows))

    async def test_without_selection_rows_stay_unselectable(self):
        adapter = Adapter([['a', 1], ['b', 2]])
        await self.mount(lambda: Table(adapter))
        self.assertIsNone(self.table.selection)
        self.assertTrue(all(row.on_select_change is None and not row.selected for row in self.table.ui.rows))
        await self.event(self.table.ui.rows[1].cells[0], 'tap')
        await self.event(self.table.ui.rows[1].cells[1], 'double_tap')
        self.assertEqual(adapter.calls, [('click', 1, 0), ('double', 1, 1)])
        self.assertEqual(self.selected(), [])

    async def test_binding_selects_row_by_key(self):
        _, state = await self.mount_adapter(selected='b')
        self.assertEqual(self.selected(), [1])
        state.selected = 'c'
        self.sync()
        self.assertEqual(self.selected(), [2])
        state.selected = None
        self.sync()
        self.assertEqual(self.selected(), [])

    async def test_unknown_key_selects_nothing_and_keeps_binding(self):
        _, state = await self.mount_adapter(selected='zzz')
        self.assertEqual(self.selected(), [])
        self.assertEqual(state.selected, 'zzz')

    async def test_cell_tap_writes_key_and_still_dispatches_click(self):
        adapter, state = await self.mount_adapter()
        await self.event(self.table.ui.rows[2].cells[1], 'tap')
        self.assertEqual(state.selected, 'c')
        self.assertEqual(adapter.calls, [('click', 2, 1)])
        self.assertEqual(self.selected(), [2])
        await self.event(self.table.ui.rows[0].cells[0], 'double_tap')
        self.assertEqual(state.selected, 'a')
        self.assertEqual(adapter.calls[-1], ('double', 0, 0))
        self.assertEqual(self.selected(), [0])

    async def test_row_select_event_writes_key_and_never_clears(self):
        _, state = await self.mount_adapter()
        await self.event(self.table.ui.rows[1], 'select_change')
        self.assertEqual(state.selected, 'b')
        self.assertEqual(self.selected(), [1])
        await self.event(self.table.ui.rows[1], 'select_change')
        self.assertEqual(state.selected, 'b')
        self.assertEqual(self.selected(), [1])

    async def test_selection_follows_key_when_rows_reorder(self):
        adapter, state = await self.mount_adapter(selected='b')
        adapter.rows = [['x', 0], ['c', 3], ['a', 1], ['b', 2]]
        self.sync()
        self.assertEqual(self.selected(), [3])
        self.assertEqual(state.selected, 'b')

    async def test_removed_row_clears_view_but_not_binding(self):
        adapter, state = await self.mount_adapter(selected='b')
        adapter.rows = [['a', 1], ['c', 3]]
        self.sync()
        self.assertEqual(self.selected(), [])
        self.assertEqual(state.selected, 'b')
        adapter.rows = [['a', 1], ['c', 3], ['b', 2]]
        self.sync()
        self.assertEqual(self.selected(), [2])

    async def test_refresh_does_not_write_binding_or_replace_scrollers(self):
        adapter, state = await self.mount_adapter(selected='b')
        writes = []
        state('selected').change(lambda *args: writes.append(args))
        native = self.table.ui, self.table.hscroll, self.table.vscroll
        messages = len(self.connection.messages)
        for _ in range(3):
            adapter.rows = list(reversed(adapter.rows))
            self.sync()
        self.assertEqual(state.selected, 'b')
        self.assertEqual(writes, [])
        self.assertEqual((self.table.ui, self.table.hscroll, self.table.vscroll), native)
        self.assertNotIn('scroll_to', repr(self.connection.messages[messages:]))

    async def test_default_row_key_is_row_number(self):
        class Plain(BaseTableAdapter):
            rowHeader = columnHeader = None
            def rowCount(self): return 3
            def columnCount(self): return 1
            def data(self, row, col): return row
        state = State()
        state.selected = 1
        adapter = Plain()
        await self.mount(lambda: Table(adapter, selection=state('selected')))
        self.assertEqual(self.selected(), [1])
        await self.event(self.table.ui.rows[2].cells[0], 'tap')
        self.assertEqual(state.selected, 2)
        self.assertEqual(self.selected(), [2])

    async def test_declarative_rows_use_id_and_keep_cell_callbacks(self):
        state = State()
        state.selected = 'second'
        rows, calls = ['first', 'second'], []
        def content():
            with Table(rowHeader=['1', '2'], selection=state('selected')):
                for name in rows:
                    with TableNode().id(name):
                        TableNode(name).click(lambda e, name=name: calls.append(name))
        await self.mount(content)
        self.assertEqual(self.selected(), [1])
        native = self.table.ui.rows[0]
        await self.event(native.cells[1], 'tap')
        self.assertEqual(state.selected, 'first')
        self.assertEqual(calls, ['first'])
        self.assertEqual(self.selected(), [0])
        rows.reverse()
        self.sync()
        self.assertIs(self.table.ui.rows[1], native)
        self.assertEqual(self.selected(), [1])
        # The header cell has no tap handler, so Flutter reports the row instead.
        await self.event(self.table.ui.rows[0], 'select_change')
        self.assertEqual(state.selected, 'second')
        self.assertEqual(self.selected(), [0])

    async def test_declarative_rows_without_id_use_row_number(self):
        state = State()
        state.selected = None
        def content():
            with Table(selection=state('selected')):
                for label in 'ABC':
                    with TableNode():
                        TableNode(label)
        await self.mount(content)
        await self.event(self.table.ui.rows[2].cells[0], 'tap')
        self.assertEqual(state.selected, 2)
        self.assertEqual(self.selected(), [2])

    async def test_double_tap_on_unselected_row_still_opens_editor(self):
        class Editable(Adapter):
            def editData(self, row, col): return self.rows[row][col]
            def editable(self, row, col): return True
            def setData(self, row, col, value): self.rows[row][col] = value
        state = State()
        state.selected = None
        adapter = Editable([['a', 1], ['b', 2]])
        await self.mount(lambda: Table(adapter, selection=state('selected')))
        await self.event(self.table.ui.rows[1].cells[1], 'double_tap')
        self.assertEqual(state.selected, 'b')
        self.assertEqual(self.selected(), [1])
        editor = self.table.editor
        self.assertIsNotNone(editor)
        self.assertTrue(editor.valid())
        editor.field.value = '5'
        await self.event(editor.dialog.actions[1], 'click')
        self.assertEqual(adapter.rows[1][1], 5)

    def test_selection_must_be_a_binding(self):
        with self.assertRaises(TypeError):
            Table(selection='a')


if __name__ == '__main__':
    unittest.main()
