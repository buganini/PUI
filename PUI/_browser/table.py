"""HTML table data and validated, cell-scoped inline edits."""
from __future__ import annotations
from .. import _typing as _t
from copy import deepcopy
import math

from .._table import TableData, TableNode, CellEdit, resolve, same_key, select_row, selected_row, text
from ..state import ListBinding, DictBinding, Unstate
from .widgets import BrowserNode


class Table(TableData, BrowserNode):
    wire_type = 'Table'
    native_event = 'table'

    def __init__(self, model: _t.Any = None, autofit: bool = True, columnHeader: _t.Sequence[_t.Any] | None = None,
                 rowHeader: _t.Sequence[_t.Any] | None = None, columnCount: int | None = None, rowCount: int | None = None,
                 selection: _t.Any = None) -> None:
        super().__init__()
        self._init_table(model, autofit, columnHeader, rowHeader, columnCount, rowCount, selection)
        self._cells = {}
        self._revealed = [None, 0]

    def update(self, prev):
        if prev is not None:
            self._cells = prev._cells
            self._revealed = prev._revealed
        super().update(prev)

    # TableNode children are data declarations, not standalone Web elements.
    def addChild(self, idx, child):
        pass

    def removeChild(self, idx, child):
        pass

    def _context(self, info):
        cell = info[2]
        binding = cell.data if cell is not None else None
        generation = (binding.state._binding_generation(binding.key)
                      if isinstance(binding, (ListBinding, DictBinding)) else None)
        editable = self._editable(info)
        # Read-only adapters need only display data; editData may not exist.
        raw = self._display(info) if cell is None and not editable else deepcopy(Unstate(self._raw(info)))
        choices = deepcopy(self._choices(info))
        generation = (generation, type(raw), None if choices is None else tuple(type(v) for v, _ in choices))
        return (CellEdit._source(info) if cell is not None else self._generation, generation,
                editable, raw, choices, self._decorations(info), self._placeholder(info))

    def properties(self):
        rows, cols = self._dimensions()
        if (type(rows) is not int or type(cols) is not int or min(rows, cols) < 0 or
                max(rows, cols) > 10000 or rows * cols > 10000):
            raise ValueError('Web Table supports at most 10000 cells')
        previous, current, rendered = self._cells, {}, []
        for r in range(rows):
            row = []
            for c in range(cols):
                info = self._cell(r, c)
                if info is None:
                    row.append(None)
                    continue
                target = self._target(info)
                key = info[2]._identity if info[2] is not None else (r, c)
                context = self._context(info)
                entry = previous.get(key)
                if entry is None or entry['context'] != context:
                    entry = dict(target=target, context=context, token=self.runtime.identifier('cell'), seq=0, error='')
                entry['target'] = target
                current[key] = entry
                raw, choices, parts, hint = context[3:]
                editor = None
                value = None
                if context[2]:
                    if choices is not None:
                        editor = 'choice'
                        value = next((i for i, (v, _) in enumerate(choices) if type(v) is type(raw) and v == raw), None)
                    elif type(raw) is bool:
                        editor, value = 'bool', raw
                    elif raw is None or type(raw) in (str, int, float):
                        editor, value = 'text', text(raw)
                row.append(dict(token=entry['token'], text=self._display(info), editor=editor,
                                value=value, choices=[] if choices is None else [label for _, label in choices],
                                error=entry['error'], prefix=parts[0], suffix=parts[1],
                                placeholder=hint))
            rendered.append(dict(id=self._row_key(r), cells=row))
        self._cells = current
        props = dict(rows=rendered, columns=[self._header('columnHeader', c) for c in range(cols)],
                    column_header=self._has_header('columnHeader'),
                    row_headers=[self._header('rowHeader', r) for r in range(rows)] if self._has_header('rowHeader') else None,
                    autofit=bool(self.autofit))
        if self.selection is not None:
            selected = selected_row(self, rows)
            key = None if selected is None else resolve(self.selection)
            # Only a selection whose key changed is scrolled into view by the client.
            if key is not None and not same_key(key, self._revealed[0]):
                self._revealed[1] += 1
            self._revealed[0] = key
            props.update(selected=selected, reveal=self._revealed[1])
        return props

    def handle_native(self, data):
        entry = next((e for e in self._cells.values() if e['token'] == data['cell']), None)
        if entry is None:
            return False
        info = self._locate(entry['target'])
        if info is None:
            return False
        try:
            if entry['context'] != self._context(info):
                return False
        except (IndexError, KeyError, AttributeError):
            return False
        if data['action'] == 'select' and self.selection is None:
            return False
        if data['action'] != 'commit':
            # Only the cell token crosses the wire; the row and its key are resolved here.
            if self.selection is not None and data['action'] != 'dblclick':
                select_row(self, info[0])
            if data['action'] != 'select':
                self._dispatch(info, double=data['action'] == 'dblclick')
            return True
        if not self._editable(info) or data['edit_seq'] <= entry['seq']:
            return False
        entry['seq'] = data['edit_seq']
        raw, choices = entry['context'][3:5]
        value = data['value']
        try:
            if choices is not None:
                if type(value) is not int or not 0 <= value < len(choices):
                    raise ValueError('Choose a value.')
                value = choices[value][0]
            elif type(raw) is bool:
                if type(value) is not bool:
                    raise ValueError('Choose true or false.')
            elif raw is None or type(raw) in (str, int, float):
                if type(value) is not str:
                    raise ValueError('Enter text.')
                if type(raw) in (int, float):
                    value = type(raw)(value)
                    if type(value) is float and not math.isfinite(value):
                        raise ValueError('Enter a finite number.')
            else:
                return False
            self._commit(info, value)
        except (ValueError, TypeError) as error:
            entry['error'] = str(error)
        else:
            entry['error'] = ''
        return True

    def reset_connection(self):
        self._cells = {}

    def releaseRetiredRefs(self):
        self._cells = {}
        super().releaseRetiredRefs()

    def destroy(self, direct):
        self._cells.clear()
        super().destroy(direct)
