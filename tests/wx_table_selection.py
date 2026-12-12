"""python3 -m unittest discover -s tests -p wx_table_selection.py -v (GUI required)."""
import contextlib
import io
import unittest

import wx
import wx.grid as gridlib
from PUI.wx import Application, Window, Table, TableNode, State, BaseTableAdapter
from PUI.dom import recur_delete


class Adapter(BaseTableAdapter):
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


class WxTableSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = wx.GetApp() or wx.App()

    def setUp(self):
        self.root = None

    def tearDown(self):
        if self.root is not None and not self.root.destroyed:
            recur_delete(self.root, self.root, True)
        for window in wx.GetTopLevelWindows():
            window.Destroy()
        self.pump()

    def pump(self):
        for _ in range(4):
            self.app.Yield()
            self.app.ProcessPendingEvents()

    def sync(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.root.sync()
        self.assertNotIn('<ERROR', output.getvalue())
        self.assertNotIn('Traceback', output.getvalue())

    def mount(self, rows=None, selected=None, bound=True):
        state = State()
        state.selected = selected
        adapter = Adapter(rows or [['a', 1], ['b', 2], ['c', 3]])

        class Example(Application):
            def content(self):
                with Window(size=(400, 200)):
                    Table(adapter, selection=state('selected') if bound else None)

        self.root = Example()
        self.sync()
        self.root.children[0].ui.Show()
        self.pump()
        return self.root.children[0].children[0].ui, adapter, state

    def click(self, grid, row, col=0):
        grid.GetEventHandler().ProcessEvent(
            gridlib.GridEvent(grid.GetId(), gridlib.wxEVT_GRID_CELL_LEFT_CLICK, grid, row, col))

    def test_selection_mode_is_whole_row(self):
        grid, _, _ = self.mount()
        self.assertEqual(grid.GetSelectionMode(), grid.GridSelectRows)
        self.assertEqual(grid.GetSelectedRows(), [])

    def test_without_selection_is_unchanged(self):
        grid, adapter, state = self.mount(bound=False)
        self.assertEqual(grid.GetSelectionMode(), grid.GridSelectCells)
        grid.SetGridCursor(1, 0)
        self.click(grid, 2)
        grid.SelectBlock(0, 0, 1, 0)
        self.pump()
        self.sync()
        self.pump()
        self.assertEqual(adapter.clicks, [(2, 0)])
        self.assertIsNone(state.selected)
        self.assertEqual(grid.GetSelectedRows(), [])
        self.assertTrue(grid.IsInSelection(1, 0))
        self.assertFalse(grid.IsInSelection(1, 1))
        self.assertFalse(grid.IsInSelection(2, 0))

    def test_binding_selects_row_by_key(self):
        grid, _, state = self.mount(selected='b')
        self.assertEqual(grid.GetSelectedRows(), [1])
        self.assertEqual(grid.GetGridCursorRow(), 1)
        state.selected = 'c'
        self.sync()
        self.assertEqual(grid.GetSelectedRows(), [2])
        state.selected = None
        self.sync()
        self.assertEqual(grid.GetSelectedRows(), [])

    def test_unknown_key_selects_nothing_and_keeps_binding(self):
        grid, _, state = self.mount(selected='zzz')
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [])
        self.assertEqual(state.selected, 'zzz')

    def test_keyboard_selection_writes_key(self):
        grid, _, state = self.mount(selected='a')
        grid.MoveCursorDown(False)
        self.assertEqual(state.selected, 'b')
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [1])
        grid.MoveCursorRight(False)
        self.pump()
        self.assertEqual(state.selected, 'b')
        self.assertEqual(grid.GetSelectedRows(), [1])

    def test_click_selects_and_keeps_click_callback(self):
        grid, adapter, state = self.mount()
        grid.SetGridCursor(2, 1)
        self.assertEqual(state.selected, 'c')
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [2])
        state.selected = 'zzz'
        self.sync()
        self.assertEqual(grid.GetSelectedRows(), [])
        # The cursor is already on this cell, so only the click reports it.
        self.click(grid, 2, 1)
        self.assertEqual(adapter.clicks, [(2, 1)])
        self.assertEqual(state.selected, 'c')
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [2])

    def test_selection_stays_single_and_cannot_be_cleared(self):
        grid, _, state = self.mount(selected='a')
        grid.MoveCursorDown(True)
        self.assertEqual(state.selected, 'b')
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [1])
        self.assertEqual(grid.GetGridCursorRow(), 1)
        grid.SelectRow(2)
        self.assertEqual(state.selected, 'c')
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [2])
        grid.ClearSelection()
        self.pump()
        self.assertEqual(state.selected, 'c')
        self.assertEqual(grid.GetSelectedRows(), [2])
        grid.SelectAll()
        self.pump()
        self.assertEqual(state.selected, 'c')
        self.assertEqual(grid.GetSelectedRows(), [2])

    def test_selection_follows_key_when_rows_reorder(self):
        grid, adapter, state = self.mount(selected='b')
        adapter.rows = [['x', 0], ['c', 3], ['a', 1], ['b', 2]]
        self.sync()
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [3])
        self.assertEqual(state.selected, 'b')

    def test_removed_row_clears_view_but_not_binding(self):
        grid, adapter, state = self.mount(selected='c')
        adapter.rows = [['a', 1], ['b', 2]]
        self.sync()
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [])
        self.assertEqual(state.selected, 'c')
        adapter.rows = [['c', 3], ['a', 1], ['b', 2]]
        self.sync()
        self.assertEqual(grid.GetSelectedRows(), [0])

    def test_refresh_does_not_write_binding(self):
        grid, adapter, state = self.mount(selected='b')
        writes = []
        state('selected').change(lambda *args: writes.append(args))
        for _ in range(3):
            adapter.rows = list(reversed(adapter.rows)) + [['n%d' % len(adapter.rows), 0]]
            self.sync()
            self.pump()
        adapter.rows = adapter.rows[:2]
        self.sync()
        self.pump()
        self.assertEqual(state.selected, 'b')
        self.assertEqual(writes, [])

    def test_declarative_rows_use_id(self):
        state = State()
        state.selected = 'second'

        class Example(Application):
            def content(self):
                with Window(size=(400, 200)):
                    with Table(selection=state('selected')):
                        with TableNode().id('first'):
                            TableNode('A')
                        with TableNode().id('second'):
                            TableNode('B')

        self.root = Example()
        self.sync()
        grid = self.root.children[0].children[0].ui
        self.assertEqual(grid.GetSelectedRows(), [1])
        grid.SetGridCursor(0, 0)
        self.assertEqual(state.selected, 'first')
        self.sync()
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [0])

    def test_declarative_rows_without_id_use_row_number(self):
        state = State()
        state.selected = None

        class Example(Application):
            def content(self):
                with Window(size=(400, 200)):
                    with Table(selection=state('selected')):
                        for label in 'ABC':
                            with TableNode():
                                TableNode(label)

        self.root = Example()
        self.sync()
        grid = self.root.children[0].children[0].ui
        grid.SetGridCursor(2, 0)
        self.assertEqual(state.selected, 2)
        self.sync()
        self.pump()
        self.assertEqual(grid.GetSelectedRows(), [2])

    def test_refresh_keeps_scroll_position(self):
        grid, adapter, state = self.mount(rows=[['k%d' % i, i] for i in range(200)], selected='k0')
        grid.Scroll(0, 100)
        self.pump()
        position = grid.GetViewStart()
        self.assertGreater(position[1], 0)
        self.sync()
        self.pump()
        self.assertEqual(grid.GetViewStart(), position)
        state.selected = 'k199'
        self.sync()
        self.pump()
        self.assertNotEqual(grid.GetViewStart(), position)
        self.assertTrue(grid.IsVisible(199, 0, False))

    def test_selection_toggles_between_renders(self):
        state = State()
        state.selected = 'b'
        adapter = Adapter([['a', 1], ['b', 2]])

        class Example(Application):
            bound = True
            def content(self):
                with Window(size=(400, 200)):
                    Table(adapter, selection=state('selected') if self.bound else None)

        self.root = Example()
        self.sync()
        grid = self.root.children[0].children[0].ui
        self.assertEqual(grid.GetSelectedRows(), [1])
        self.root.bound = False
        self.sync()
        self.assertEqual(grid.GetSelectionMode(), grid.GridSelectCells)
        grid.SetGridCursor(0, 0)
        self.pump()
        self.assertEqual(state.selected, 'b')

    def test_selection_must_be_a_binding(self):
        with self.assertRaises(TypeError):
            Table(selection='a')


if __name__ == '__main__':
    unittest.main()
