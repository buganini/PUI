"""Table(selection=...) on Web/Pyodide: whole-row selection bound to a row key."""
import asyncio
import unittest

from PUI.web import Application, Window, Table, TableNode, State, BaseTableAdapter
from PUI.web.runtime import Runtime


class Adapter(BaseTableAdapter):
    def __init__(self):
        self.rows = [['a', 1], ['b', 2], ['c', 3]]
        self.calls = []
    def rowCount(self): return len(self.rows)
    def columnCount(self): return 2
    def data(self, row, col): return self.rows[row][col]
    def rowKey(self, row): return self.rows[row][0]
    def clicked(self, row, col): self.calls.append(('click', row, col))
    def dblclicked(self, row, col): self.calls.append(('dblclick', row, col))


class Plain(BaseTableAdapter):
    def rowCount(self): return 3
    def columnCount(self): return 1
    def data(self, row, col): return row


class App(Application):
    def setup(self):
        self.state = State()
        self.state.adapter = self.state.plain = self.state.nodes = None
        self.state.value = 'x'
        self.adapter = Adapter()
        self.order = ['one', 'two', None]
        self.calls = []

    def content(self):
        with Window():
            Table(self.adapter, selection=self.state('adapter')).id('adapter')
            Table(Plain(), selection=self.state('plain')).id('plain')
            with Table(selection=self.state('nodes')).id('nodes'):
                for key in self.order:
                    with TableNode().id(key):
                        TableNode(self.state('value') if key == 'one' else key).click(
                            lambda e, key=key: self.calls.append(key))
            Table(self.adapter).id('unselectable')


class TableSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.runtime = Runtime(asyncio.get_running_loop())
        self.app = self.runtime.app = App()
        self.refresh()
        self.state = self.app.state

    async def asyncTearDown(self):
        self.runtime.close()

    def refresh(self):
        self.app.sync()
        self.runtime.flush()
        return self.runtime.snapshot()

    def node(self, key):
        return next(e.node for e in self.runtime.nodes.values() if e.node._id == key)

    def selected(self, key='adapter'):
        return self.node(key).properties()['selected']

    def event(self, key, row, action='select', value=None, seq=1, col=0):
        node = self.node(key)
        token = node.properties()['rows'][row]['cells'][col]['token']
        return dict(node_id=node.ui.id, event='table', token=node.ui.events['table'], observed_render_rev=1,
                    data=dict(cell=token, action=action, value=value, edit_seq=seq))

    def send(self, *args, **kwargs):
        status = self.runtime.action('event', self.event(*args, **kwargs))[0]
        self.refresh()
        return status

    def test_binding_selects_row_by_key(self):
        self.assertIsNone(self.selected())
        for key, row in (('b', 1), ('c', 2), (None, None)):
            self.state.adapter = key
            self.refresh()
            self.assertEqual(self.selected(), row)

    def test_unknown_key_selects_nothing_and_keeps_binding(self):
        self.state.adapter = 'zzz'
        self.refresh()
        self.assertIsNone(self.selected())
        self.assertEqual(self.state.adapter, 'zzz')

    def test_select_message_writes_key_without_click_callback(self):
        self.assertEqual(self.send('adapter', 2), 'processed')
        self.assertEqual(self.state.adapter, 'c')
        self.assertEqual(self.selected(), 2)
        self.assertEqual(self.app.adapter.calls, [])

    def test_click_selects_and_keeps_callbacks(self):
        self.assertEqual(self.send('adapter', 1, action='click', col=1), 'processed')
        self.assertEqual(self.state.adapter, 'b')
        self.assertEqual(self.send('adapter', 2, action='dblclick'), 'processed')
        self.assertEqual(self.state.adapter, 'b')
        self.assertEqual(self.app.adapter.calls, [('click', 1, 1), ('dblclick', 2, 0)])

    def test_default_adapter_key_is_row_number(self):
        self.state.plain = 1
        self.refresh()
        self.assertEqual(self.selected('plain'), 1)
        self.send('plain', 2)
        self.assertEqual(self.state.plain, 2)

    def test_declarative_rows_use_id_then_row_number(self):
        self.send('nodes', 1, action='click')
        self.assertEqual((self.state.nodes, self.app.calls), ('two', ['two']))
        self.state.nodes = None  # bindings coerce to the type they already hold
        self.refresh()
        self.send('nodes', 2)
        self.assertEqual(self.state.nodes, 2)
        self.assertEqual(self.selected('nodes'), 2)
        self.state.nodes = 'one'
        self.app.order = [None, 'two', 'one']
        self.refresh()
        self.assertEqual(self.selected('nodes'), 2)

    def test_selection_follows_key_when_rows_reorder(self):
        self.state.adapter = 'b'
        self.refresh()
        self.app.adapter.rows = [['x', 0], ['c', 3], ['a', 1], ['b', 2]]
        self.refresh()
        self.assertEqual(self.selected(), 3)
        self.assertEqual(self.state.adapter, 'b')

    def test_removed_row_clears_view_but_not_binding(self):
        self.state.adapter = 'b'
        self.refresh()
        self.app.adapter.rows = [['a', 1], ['c', 3]]
        self.refresh()
        self.assertIsNone(self.selected())
        self.assertEqual(self.state.adapter, 'b')
        self.app.adapter.rows.append(['b', 2])
        self.refresh()
        self.assertEqual(self.selected(), 2)

    def test_refresh_does_not_write_binding_or_request_reveal(self):
        self.state.adapter = 'b'
        self.refresh()
        writes = []
        self.state('adapter').change(lambda *args: writes.append(args))
        reveal = self.node('adapter').properties()['reveal']
        for _ in range(3):
            self.app.adapter.rows = list(reversed(self.app.adapter.rows))
            self.refresh()
            self.assertEqual(self.node('adapter').properties()['reveal'], reveal)
        self.assertEqual((self.state.adapter, writes), ('b', []))
        self.state.adapter = 'c'
        self.refresh()
        self.assertEqual(self.node('adapter').properties()['reveal'], reveal + 1)

    def test_stale_select_is_rejected(self):
        body = self.event('adapter', 0)
        self.app.adapter.rows[0] = ['q', 9]
        self.assertEqual(self.runtime.action('event', body)[0], 'stale')
        self.assertIsNone(self.state.adapter)

    def test_edit_keeps_working_with_selection(self):
        self.assertEqual(self.send('nodes', 0, action='commit', value='edited'), 'processed')
        self.assertEqual((self.state.value, self.state.nodes), ('edited', None))

    def test_without_selection_wire_is_unchanged(self):
        props = self.node('unselectable').properties()
        self.assertEqual(set(props), {'rows', 'columns', 'column_header', 'row_headers', 'autofit'})
        self.assertEqual(self.runtime.action('event', self.event('unselectable', 0))[0], 'stale')
        self.assertEqual(self.send('unselectable', 0, action='click'), 'processed')
        self.assertEqual(self.app.adapter.calls, [('click', 0, 0)])
        self.assertIsNone(self.state.adapter)

    def test_selection_is_last_keyword_and_must_be_a_binding(self):
        import inspect
        self.assertEqual(list(inspect.signature(Table.__init__).parameters)[-1], 'selection')
        with self.assertRaises(TypeError):
            Table(selection='b')
        from PUI.pyodide import Table as PyodideTable
        self.assertIs(PyodideTable, Table)
