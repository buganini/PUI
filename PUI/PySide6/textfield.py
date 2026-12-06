from __future__ import annotations
from .. import _typing as _t
from .. import *
from .base import *

class _LineEdit(QtWidgets.QLineEdit):
    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        # QLineEdit ignores Enter after editingFinished so that a dialog's
        # default button sees it; the TextField has handled it, so the
        # window's keypress must not get it too.
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            event.accept()
            node = self.node.get_node()
            e = PUIEvent()
            e.value = self.text()
            node._submit(e)


class TextField(QtBaseWidget):
    expand_x_prio = 4
    _masked = False
    def __init__(
        self,
        model: _t.Binding[_t.Any],
        edit_model: _t.Binding[_t.Any] | None = None,
        *,
        placeholder: str | None = None,
    ) -> None:
        super().__init__()
        self.model = model
        self.edit_model = edit_model
        self.placeholder = placeholder
        self.editing = False

    def update(self, prev):
        model_value = str(self.model.value)
        if prev and prev.ui:
            self.editing = prev.editing
            self.ui = prev.ui
            self.curr_value = prev.curr_value
            self.ui.node = self
            self.ui.textChanged.disconnect()
            # curr_value is the model at the last update; the text can differ
            # from it after an edit (the model set back to that value since).
            if not self.editing and (self.curr_value.set(model_value) or self.ui.text() != model_value):
                self.ui.setText(model_value)
            self.ui.editingFinished.disconnect()
        else:
            self.ui = _LineEdit()
            if self._masked:
                self.ui.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
            self.ui.setFocusPolicy(QtCore.Qt.ClickFocus | QtCore.Qt.NoFocus)
            self.ui.node = self
            self.ui.setText(model_value)
            self.curr_value = Prop(model_value)
        self.ui.textChanged.connect(self.on_textchanged)
        self.ui.editingFinished.connect(self.on_editing_finished)
        self.ui.setPlaceholderText('' if self.placeholder is None else self.placeholder)

        if self.edit_model and not self.editing:
            self.edit_model.value = model_value

        super().update(prev)

    def __pui_binder__(self):
        from ..refs import FocusBinder
        return FocusBinder(self, self.get_poster())

    def _focus(self):
        self.ui.setFocus(QtCore.Qt.FocusReason.OtherFocusReason)

    def on_editing_finished(self): # finish editing
        node = self.get_node()
        node.editing = False
        value = self.ui.text()
        node.model.value = value
        if node.edit_model:
            node.edit_model.value = value
        model_value = str(self.model.value)
        self.ui.blockSignals(True)
        self.ui.setText(model_value)
        self.ui.blockSignals(False)
        e = PUIEvent()
        e.value = value
        self._change(e)
        node.ui.clearFocus()

    def on_textchanged(self): # editing
        node = self.get_node()
        node.editing = True
        value = self.ui.text()
        if node.edit_model:
            node.edit_model.value = value
        e = PUIEvent()
        e.value = value
        self._input(e)


class MaskedField(TextField):
    """Single-line password editor with TextField binding and event semantics."""
    _masked = True
