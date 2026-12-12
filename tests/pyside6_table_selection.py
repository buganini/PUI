"""Table(selection=...) on PySide6: whole-row selection bound to a row key."""
import os
import sys
import unittest

sys.modules["jurigged"] = None

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets

from PUI import BaseTableAdapter, State
from PUI.PySide6.base import QtPUIView
from PUI.PySide6.table import Table, TableNode

View = QtWidgets.QAbstractItemView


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


class AdapterView(QtPUIView):
    def __init__(self, adapter, state):
        self.adapter = adapter
        self.state = state
        super().__init__()

    def content(self):
        Table(self.adapter, selection=self.state("selected"))


def selected_rows(table):
    return sorted({index.row() for index in table.ui.selectionModel().selectedIndexes()})


class TableSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def mount(self, rows=None, selected=None):
        state = State()
        state.selected = selected
        adapter = Adapter(rows or [["a", 1], ["b", 2], ["c", 3]])
        view = AdapterView(adapter, state)
        view.sync()
        return view, adapter, state

    def test_selection_mode_is_single_whole_row(self):
        view, _, _ = self.mount()
        ui = view.children[0].ui
        self.assertEqual(ui.selectionBehavior(), View.SelectionBehavior.SelectRows)
        self.assertEqual(ui.selectionMode(), View.SelectionMode.SingleSelection)
        self.assertEqual(selected_rows(view.children[0]), [])

    def test_without_selection_keeps_native_cell_selection(self):
        class Plain(QtPUIView):
            def content(self):
                Table(Adapter([["a", 1]]))

        view = Plain()
        view.sync()
        ui = view.children[0].ui
        self.assertEqual(ui.selectionBehavior(), View.SelectionBehavior.SelectItems)
        self.assertEqual(ui.selectionMode(), View.SelectionMode.ExtendedSelection)

    def test_binding_selects_row_by_key(self):
        view, _, state = self.mount(selected="b")
        self.assertEqual(selected_rows(view.children[0]), [1])
        state.selected = "c"
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [2])
        state.selected = None
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [])

    def test_unknown_key_selects_nothing_and_keeps_binding(self):
        view, _, state = self.mount(selected="zzz")
        self.assertEqual(selected_rows(view.children[0]), [])
        self.assertEqual(state.selected, "zzz")

    def test_user_selection_writes_key(self):
        view, _, state = self.mount()
        view.children[0].ui.selectRow(2)
        self.assertEqual(state.selected, "c")
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [2])

    def test_user_clearing_selection_writes_none(self):
        view, _, state = self.mount(selected="a")
        view.children[0].ui.clearSelection()
        self.assertIsNone(state.selected)

    def test_selection_follows_key_when_rows_reorder(self):
        view, adapter, state = self.mount(selected="b")
        adapter.rows = [["x", 0], ["c", 3], ["a", 1], ["b", 2]]
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [3])
        self.assertEqual(state.selected, "b")

    def test_removed_row_clears_view_but_not_binding(self):
        view, adapter, state = self.mount(selected="b")
        adapter.rows = [["a", 1], ["c", 3]]
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [])
        self.assertEqual(state.selected, "b")
        adapter.rows = [["a", 1], ["c", 3], ["b", 2]]
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [2])

    def test_refresh_does_not_write_binding(self):
        view, adapter, state = self.mount(selected="b")
        writes = []
        state("selected").change(lambda *args: writes.append(args))
        for _ in range(3):
            adapter.rows = list(reversed(adapter.rows))
            view.sync()
        self.assertEqual(state.selected, "b")
        self.assertEqual(writes, [])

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
        view = AdapterView(Plain(), state)
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [1])
        view.children[0].ui.selectRow(2)
        self.assertEqual(state.selected, 2)

    def test_declarative_rows_use_id(self):
        state = State()
        state.selected = "second"

        class Declarative(QtPUIView):
            def content(self):
                with Table(selection=state("selected")):
                    with TableNode().id("first"):
                        TableNode("A")
                    with TableNode().id("second"):
                        TableNode("B")

        view = Declarative()
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [1])
        view.children[0].ui.selectRow(0)
        self.assertEqual(state.selected, "first")
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [0])

    def test_declarative_rows_without_id_use_row_number(self):
        state = State()
        state.selected = None

        class Declarative(QtPUIView):
            def content(self):
                with Table(selection=state("selected")):
                    for label in "ABC":
                        with TableNode():
                            TableNode(label)

        view = Declarative()
        view.sync()
        view.children[0].ui.selectRow(2)
        self.assertEqual(state.selected, 2)
        view.sync()
        self.assertEqual(selected_rows(view.children[0]), [2])

    def test_refresh_keeps_scroll_position(self):
        rows = [[f"k{i}", i] for i in range(200)]
        view, adapter, state = self.mount(rows=rows, selected="k0")
        ui = view.children[0].ui
        ui.resize(200, 150)
        ui.show()
        self.app.processEvents()
        bar = ui.verticalScrollBar()
        bar.setValue(bar.maximum())
        position = bar.value()
        self.assertGreater(position, 0)
        view.sync()
        self.assertEqual(bar.value(), position)
        state.selected = "k100"
        view.sync()
        self.assertNotEqual(bar.value(), position)
        ui.hide()

    def test_selection_must_be_a_binding(self):
        with self.assertRaises(TypeError):
            Table(selection="a")


if __name__ == "__main__":
    unittest.main()
