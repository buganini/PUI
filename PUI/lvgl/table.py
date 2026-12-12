from __future__ import annotations
from .. import _typing as _t
from .._table import CellEdit, TableData, TableNode, same_key, select_row, selected_row, text
from .base import *
from .overlay import create_dialog, Handlers


def _text_width(obj, value):
    point = ffi.new('lv_point_t *')
    lib.lv_text_get_size(point, ffi.new('char[]', value.encode('utf-8')),
                         lib.lv_obj_get_style_text_font(obj, lib.LV_PART_ITEMS),
                         0, 0, lib.LV_COORD_MAX, 0)
    return point.x


class Table(TableData, LBaseWidget):
    """lv_table; headers occupy the first row/column. Double click (or Enter)
    edits a cell in a dialog. lv_table keeps no selection, so the row of
    selection= is drawn here: its cells swap text and background colour."""
    expand_x_prio = expand_y_prio = 4
    pui_terminal = False
    _always_clickable = True
    _lv_events = (lib.LV_EVENT_VALUE_CHANGED, lib.LV_EVENT_KEY, lib.LV_EVENT_RELEASED)

    def __init__(self, model: _t.Any = None, autofit: bool = True, columnHeader: _t.Sequence[_t.Any] | None = None,
                 rowHeader: _t.Sequence[_t.Any] | None = None, columnCount: int | None = None,
                 rowCount: int | None = None, selection: _t.Any = None) -> None:
        super().__init__()
        self._init_table(model, autofit, columnHeader, rowHeader, columnCount, rowCount, selection)

    def create(self, parent):
        obj = lib.lv_table_create(parent)
        # Compact desktop-like cells (the theme default is touch sized).
        lib.lv_obj_set_style_pad_top(obj, 4, lib.LV_PART_ITEMS)
        lib.lv_obj_set_style_pad_bottom(obj, 4, lib.LV_PART_ITEMS)
        lib.lv_obj_set_style_pad_left(obj, 8, lib.LV_PART_ITEMS)
        lib.lv_obj_set_style_pad_right(obj, 8, lib.LV_PART_ITEMS)
        return obj

    def adopt(self, prev):
        self.editor = prev.editor

    def _offsets(self):
        return (1 if self._has_header('columnHeader') else 0,
                1 if self._has_header('rowHeader') else 0)

    def postSync(self):
        if self.ui is None:
            return super().postSync()
        obj = self.ui
        rows, cols = self._dimensions()
        top, left = self._offsets()
        store = self._native.store
        lib.lv_table_set_row_count(obj, rows + top)
        lib.lv_table_set_column_count(obj, cols + left)
        values = {}
        if top:
            for c in range(cols):
                values[(0, c + left)] = self._header('columnHeader', c)
        if left:
            for r in range(rows):
                values[(r + top, 0)] = self._header('rowHeader', r)
            if top:
                values[(0, 0)] = ''
        for r in range(rows):
            for c in range(cols):
                values[(r + top, c + left)] = self._display(self._cell(r, c))
        previous = store.get('values', {})
        for key, value in values.items():
            if previous.get(key) != value:
                lib.lv_table_set_cell_value(obj, key[0], key[1], text_bytes(value))
        store['values'] = values
        if self.autofit:
            pad = (lib.lv_obj_get_style_pad_left(obj, lib.LV_PART_ITEMS)
                   + lib.lv_obj_get_style_pad_right(obj, lib.LV_PART_ITEMS))
            for c in range(cols + left):
                width = max([_text_width(obj, values.get((r, c), '')) for r in range(rows + top)] + [20])
                lib.lv_table_set_column_width(obj, c, width + pad + 2)
        self._sync_selection(rows, top, left)
        self._check_editor()
        super().postSync()

    def _sync_selection(self, rows, top, left):
        obj = self.ui
        store = self._native.store
        enabled = self.selection is not None
        if enabled != store.get('selecting', False):
            store['selecting'] = enabled
            if enabled:
                if not store.get('draw_events'):
                    store['draw_events'] = True
                    self._native.listen(lib.LV_EVENT_DRAW_TASK_ADDED)
                lib.lv_obj_add_flag(obj, lib.LV_OBJ_FLAG_SEND_DRAW_TASK_EVENTS)
            else:
                lib.lv_obj_remove_flag(obj, lib.LV_OBJ_FLAG_SEND_DRAW_TASK_EVENTS)
        row = selected_row(self, rows)
        selected = None if row is None else row + top
        key = None if row is None else self.selection.value
        moved = key is not None and not same_key(key, store.get('selected_key'))
        store['selected_key'] = key
        if enabled:
            store['colors'] = (lib.lv_obj_get_style_text_color(obj, lib.LV_PART_ITEMS),
                               lib.lv_obj_get_style_bg_color(obj, lib.LV_PART_ITEMS))
        if selected != store.get('selected'):
            store['selected'] = selected
            lib.lv_obj_invalidate(obj)
        if moved:
            # Only a selection that changed scrolls into view (and takes the
            # keypad cursor along); a refresh keeps the position. Posted: a
            # new table has no size until this sync has laid it out.
            cell = self._selected()
            col = cell[1] if cell else left
            native = self._native

            def reveal():
                if native.obj is not None and native.store.get('selected') == selected:
                    lib.lv_table_set_selected_cell(native.obj, selected, col)
            runtime.post(reveal)

    def _draw_task(self, e):
        store = self._native.store
        selected = store.get('selected')
        if selected is None:
            return
        task = lib.lv_event_get_draw_task(e)
        base = ffi.cast('lv_draw_dsc_base_t *', lib.lv_draw_task_get_draw_dsc(task))
        if base.id1 != selected or base.part != lib.LV_PART_ITEMS:
            return
        fill = lib.lv_draw_task_get_fill_dsc(task)
        label = lib.lv_draw_task_get_label_dsc(task) if fill == ffi.NULL else ffi.NULL
        if fill == ffi.NULL and label == ffi.NULL:
            return
        text_color, bg_color = store['colors']
        if lib.lv_obj_has_state(self.ui, lib.LV_STATE_FOCUS_KEY):
            # The keypad cursor stays visible inside the row as a plain cell.
            row = ffi.new('uint32_t *')
            col = ffi.new('uint32_t *')
            lib.lv_table_get_selected_cell(self.ui, row, col)
            if (row[0], col[0]) == (base.id1, base.id2):
                text_color, bg_color = bg_color, text_color
        if fill != ffi.NULL:
            fill.color = text_color
            fill.opa = 255
        else:
            label.color = bg_color

    def _select(self, row):
        node = self.get_node()
        if not node.destroyed and 0 <= row < node._dimensions()[0]:
            select_row(node, row)

    def _selected(self):
        """The cell under the pointer. lv_table clears its selection on
        release, before CLICKED/DOUBLE_CLICKED, so the cell reported by
        VALUE_CHANGED (sent during release) is remembered instead."""
        row = ffi.new('uint32_t *')
        col = ffi.new('uint32_t *')
        lib.lv_table_get_selected_cell(self.ui, row, col)
        if row[0] == lib.LV_TABLE_CELL_NONE or col[0] == lib.LV_TABLE_CELL_NONE:
            return self._native.store.get('cell')
        return row[0], col[0]

    def _lv_event(self, code, e):
        if code == lib.LV_EVENT_DRAW_TASK_ADDED:
            self._draw_task(e)
        elif code == lib.LV_EVENT_VALUE_CHANGED:
            row = ffi.new('uint32_t *')
            col = ffi.new('uint32_t *')
            lib.lv_table_get_selected_cell(self.ui, row, col)
            if row[0] != lib.LV_TABLE_CELL_NONE and col[0] != lib.LV_TABLE_CELL_NONE:
                self._native.store['cell'] = (row[0], col[0])
                if self.selection is not None:
                    # Sent on a pointer release over a cell and on keypad moves.
                    index = row[0] - self._offsets()[0]
                    runtime.post(lambda: self._select(index))
        elif code == lib.LV_EVENT_KEY and lib.lv_event_get_key(e) == lib.LV_KEY_ENTER:
            # A keypad release still targets the focused object: opening the
            # editor (and moving focus) on press would hand it that release.
            if lib.lv_indev_get_active_obj() == self.ui:
                self._native.store['keyboard_edit'] = True
            else:
                self._edit_selected()
        elif code == lib.LV_EVENT_RELEASED:
            if self._native.store.pop('keyboard_edit', False):
                self._edit_selected()
        elif code in (lib.LV_EVENT_CLICKED, lib.LV_EVENT_DOUBLE_CLICKED):
            cell = self._selected()
            if cell is None:
                return
            top, left = self._offsets()
            info = self._cell(cell[0] - top, cell[1] - left)
            if info is None:
                return  # a header cell
            double = code == lib.LV_EVENT_DOUBLE_CLICKED
            target = self._target(info)
            self._preClicked()
            runtime.post(lambda: self._activate(target, double))

    def _edit_selected(self):
        cell = self._selected()
        if cell is None:
            return
        top, left = self._offsets()
        info = self._cell(cell[0] - top, cell[1] - left)
        if info is None:
            return
        target = self._target(info)

        def edit():
            node = self.get_node()
            if not node.destroyed and node.editor is None:
                info = node._locate(target)
                if info is not None:
                    node._edit(info)
        runtime.post(edit)

    def _activate(self, target, double):
        node = self.get_node()
        if node.destroyed:
            return
        info = node._locate(target)
        if info is None:
            return
        node._dispatch(info, double)
        if double:
            node = node.get_node()
            node._edit(node._locate(target))

    def _open_editor(self, target, value):
        self.editor = _CellEditor(self, target, value)

    def destroy(self, direct):
        if self.editor is not None:
            self.editor.close()
        super().destroy(direct)


class _CellEditor(CellEdit):
    def __init__(self, table, target, value):
        super().__init__(table, target, value)
        self.handlers = Handlers()
        self.backdrop, panel, body, close = create_dialog('Edit cell', on_close=True)
        self.handlers.on(close, lib.LV_EVENT_CLICKED, lambda code, e: self.close())
        row = lib.lv_obj_create(body)
        lib.lv_obj_remove_style_all(row)
        lib.lv_obj_set_size(row, lib.LV_SIZE_CONTENT, lib.LV_SIZE_CONTENT)
        lib.lv_obj_set_flex_flow(row, lib.LV_FLEX_FLOW_ROW)
        lib.lv_obj_set_flex_align(row, lib.LV_FLEX_ALIGN_START, lib.LV_FLEX_ALIGN_CENTER, lib.LV_FLEX_ALIGN_CENTER)
        lib.lv_obj_set_style_pad_column(row, 6, SEL)
        prefix, suffix = self.decorations
        if prefix:
            lib.lv_label_set_text(lib.lv_label_create(row), text_bytes(prefix))
        self.kind = None
        if self.choices is not None:
            self.kind = 'choice'
            self.field = lib.lv_dropdown_create(row)
            lib.lv_dropdown_set_options(self.field, '\n'.join(label.replace('\n', ' ') for _, label in self.choices).encode())
            index = next((i for i, (item, _) in enumerate(self.choices) if item == value), -1)
            if index >= 0:
                lib.lv_dropdown_set_selected(self.field, index)
            else:
                lib.lv_dropdown_set_text(self.field, text_bytes(text(value)))
            self.index = index
            self.handlers.on(self.field, lib.LV_EVENT_VALUE_CHANGED, self._chosen)
        elif type(value) is bool:
            self.kind = 'bool'
            self.field = lib.lv_checkbox_create(row)
            lib.lv_checkbox_set_text(self.field, b'' if any(self.decorations) else b'Value')
            lib.lv_obj_set_state(self.field, lib.LV_STATE_CHECKED, value)
        else:
            self.field = lib.lv_textarea_create(row)
            lib.lv_textarea_set_one_line(self.field, True)
            lib.lv_obj_set_width(self.field, 260)
            lib.lv_textarea_set_text(self.field, text_bytes(text(value)))
            if self.placeholder:
                lib.lv_textarea_set_placeholder_text(self.field, text_bytes(self.placeholder))
            self.handlers.on(self.field, lib.LV_EVENT_READY, lambda code, e: self.save())
            lib.lv_obj_set_state(self.field, lib.LV_STATE_FOCUSED, True)
            lib.lv_group_focus_obj(self.field)
        if suffix:
            lib.lv_label_set_text(lib.lv_label_create(row), text_bytes(suffix))
        self.handlers.on(self.field, lib.LV_EVENT_KEY | lib.LV_EVENT_PREPROCESS, self._key)
        self.error = lib.lv_label_create(body)
        lib.lv_obj_set_style_text_color(self.error, lib.lv_color_hex(0xD32F2F), SEL)
        lib.lv_label_set_text(self.error, b'')
        buttons = lib.lv_obj_create(body)
        lib.lv_obj_remove_style_all(buttons)
        lib.lv_obj_set_size(buttons, lib.LV_SIZE_CONTENT, lib.LV_SIZE_CONTENT)
        lib.lv_obj_set_style_min_width(buttons, lib.lv_pct(100), SEL)
        lib.lv_obj_set_flex_flow(buttons, lib.LV_FLEX_FLOW_ROW)
        lib.lv_obj_set_flex_align(buttons, lib.LV_FLEX_ALIGN_END, lib.LV_FLEX_ALIGN_CENTER, lib.LV_FLEX_ALIGN_CENTER)
        lib.lv_obj_set_style_pad_column(buttons, 8, SEL)
        for caption, action in (('Cancel', self.close), ('Save', self.save)):
            button = lib.lv_button_create(buttons)
            lib.lv_label_set_text(lib.lv_label_create(button), caption.encode())
            self.handlers.on(button, lib.LV_EVENT_CLICKED, lambda code, e, action=action: action())

    def _key(self, code, e):
        if lib.lv_event_get_key(e) == lib.LV_KEY_ESC:
            if self.kind == 'choice' and lib.lv_dropdown_is_open(self.field):
                return  # Esc first closes the open option list
            lib.lv_event_stop_processing(e)  # lv_textarea would insert it
            runtime.post(self.close)

    def _chosen(self, code, e):
        self.index = lib.lv_dropdown_get_selected(self.field)

    def show_error(self, message):
        lib.lv_label_set_text(self.error, text_bytes(message))

    def save(self):
        if self.closed:
            return
        if self.kind == 'choice':
            value = self.index
        elif self.kind == 'bool':
            value = bool(lib.lv_obj_has_state(self.field, lib.LV_STATE_CHECKED))
        else:
            raw = lib.lv_textarea_get_text(self.field)
            value = ffi.string(raw).decode('utf-8', 'replace') if raw != ffi.NULL else ''
        # Commit after this native callback returns: saving may close the dialog.
        runtime.post(lambda: self.save_value(value))

    def close(self):
        if self.closed:
            return
        self._detach()
        self.handlers.clear()
        backdrop, self.backdrop = self.backdrop, None
        if backdrop is not None:
            runtime.post(lambda: lib.lv_obj_delete(backdrop))
