"""env/bin/python -m unittest discover -s tests -p textual_regression.py -v"""
import contextlib
import io
import unittest
from unittest.mock import patch

from PUI.textual import FontWeight, Application, Window, PUIView, HBox, VBox, Stack, Label, Button, Checkbox, RadioButton, TextField, MaskedField, DummyBinding, State


class TextualRegression(unittest.IsolatedAsyncioTestCase):
    async def test_clickable_label_fits_content_and_remeasures_retained_widget(self):
        class Example(Application):
            text = 'OK'
            width = None
            def content(self):
                with Window():
                    with HBox():
                        Label(self.text).id('label').click(lambda: None).tLayout(width=self.width)
        root = Example()
        async with root.ui.run_test(size=(80, 20)) as pilot:
            await pilot.pause()
            node = root.children[0].children[0].children[0]
            outer, widget = node.ui, node.widget
            initial = outer.region.width
            self.assertLess(initial, 16)
            self.assertGreaterEqual(initial, len(root.text))
            root.text = 'A much longer label caption'
            root.sync()
            await pilot.pause()
            self.assertGreaterEqual(outer.region.width, len(root.text))
            self.assertGreaterEqual(widget.region.width, len(root.text))
            root.text = 'OK'
            root.sync()
            await pilot.pause()
            self.assertEqual(outer.region.width, initial)
            self.assertEqual(widget.region.width, initial)
            root.width = 25
            root.sync()
            await pilot.pause()
            self.assertEqual(outer.region.width, 25)
            root.width = None
            root.sync()
            await pilot.pause()
            node = root.children[0].children[0].children[0]
            self.assertIs(node.ui, outer)
            self.assertIs(node.widget, widget)
            self.assertEqual(outer.region.width, initial)

    async def test_button_fits_content_and_respects_explicit_sizing(self):
        class Example(Application):
            text = 'OK'
            width = None
            minimum = None
            weight = None
            def content(self):
                with Window():
                    with HBox():
                        Button(self.text).id('button').tLayout(width=self.width, minWidth=self.minimum, weight=self.weight)
        root = Example()
        async with root.ui.run_test(size=(80, 20)) as pilot:
            await pilot.pause()
            button = root.children[0].children[0].children[0].ui
            initial = button.region.width
            self.assertLess(initial, 16)
            self.assertGreaterEqual(initial, len(root.text))
            root.width = 25
            root.sync()
            await pilot.pause()
            self.assertEqual(button.region.width, 25)
            root.width, root.minimum = 10, 20
            root.sync()
            await pilot.pause()
            self.assertEqual(button.region.width, 20)
            root.width = None
            root.sync()
            await pilot.pause()
            self.assertEqual(button.region.width, 20)
            root.minimum = None
            root.sync()
            await pilot.pause()
            self.assertEqual(button.region.width, initial)
            root.width, root.weight = None, 1
            root.sync()
            await pilot.pause()
            self.assertGreater(button.region.width, 60)
            root.weight, root.text = None, 'A much longer button caption'
            root.sync()
            await pilot.pause()
            self.assertGreaterEqual(button.region.width, len(root.text))
            root.text = 'OK'
            root.sync()
            await pilot.pause()
            self.assertIs(root.children[0].children[0].children[0].ui, button)
            self.assertEqual(button.region.width, initial)

    async def test_terminal_wide_overrides_restore(self):
        class Example(Application):
            def content(self):
                with Window():
                    with VBox():
                        Label('responsive').tLayout(width=10).tStyle(color=0x112233).tWideLayout(
                            60, width=20,
                        ).tWideStyle(60, color=0x445566, fontWeight=FontWeight.Bold).wideLayout(
                            1, width=999,
                        ).wideStyle(1, color=0xFFFFFF)
        root = Example()
        async with root.ui.run_test(size=(50, 20)) as pilot:
            await pilot.pause()
            original = root.children[0].children[0].children[0].ui
            for width in (50, 60, 80, 50):
                await pilot.resize_terminal(width, 20)
                await pilot.pause()
                child = root.children[0].children[0].children[0]
                self.assertIs(child.ui, original)
                self.assertEqual(child.ui.region.width, 20 if width >= 60 else 10)
                self.assertEqual(child.tstyle_color, 0x445566 if width >= 60 else 0x112233)
                self.assertEqual(child.tstyle_fontweight, 700 if width >= 60 else None)
                segment = next(s for s in child.widget.render_line(0) if s.text.strip())
                self.assertEqual(segment.style.color.get_truecolor(),
                                 (0x44, 0x55, 0x66) if width >= 60 else (0x11, 0x22, 0x33))
                self.assertEqual(bool(segment.style.bold), width >= 60)

    async def test_container_style_changes_repaint_retained_descendants(self):
        class Child(PUIView):
            def content(self):
                with VBox():
                    Label('Inherited')
                    Label('Explicit').tStyle(color=0xABCDEF)

        class Example(Application):
            def setup(self):
                self.state = State()
                self.state.styled = False

            def content(self):
                with Window():
                    with VBox().tStyle(
                        color=0x445566 if self.state.styled else 0x112233,
                        bgColor=0x223344 if self.state.styled else 0x010203,
                        fontWeight=FontWeight.Bold if self.state.styled else None,
                    ):
                        Child()

        root = Example()
        async with root.ui.run_test(size=(60, 20)) as pilot:
            await pilot.pause()
            view = root.children[0].children[0].children[0]
            labels = view.children[0].children
            for styled in (True, False, True):
                root.state.styled = styled
                await pilot.pause()
                self.assertIs(root.children[0].children[0].children[0], view)
                for i, label in enumerate(labels):
                    segment = next(s for s in label.widget.render_line(0) if s.text.strip())
                    expected = (0xAB, 0xCD, 0xEF) if i else (
                        (0x44, 0x55, 0x66) if styled else (0x11, 0x22, 0x33))
                    self.assertEqual(segment.style.color.get_truecolor(), expected)
                    self.assertEqual(segment.style.bgcolor.get_truecolor(),
                                     (0x22, 0x33, 0x44) if styled else (1, 2, 3))
                    self.assertEqual(bool(segment.style.bold), styled)

    async def test_shared_weight_and_terminal_override(self):
        class Example(Application):
            def content(self):
                with Window():
                    with HBox():
                        Label('A').layout(weight=1)
                        Label('B').layout(weight=2)
                        Label('C').layout(weight=9).tLayout(weight=3)
                        Label('D').layout(weight=9).tLayout(weight=0)
        root = Example()
        async with root.ui.run_test(size=(121, 20)) as pilot:
            await pilot.pause()
            children = root.children[0].children[0].children
            self.assertEqual([str(c.ui.styles.width) for c in children],
                             ['1fr', '2fr', '3fr', 'auto'])
            widths = [c.ui.region.width for c in children]
            self.assertEqual(widths[:3], [20, 40, 60])
            self.assertEqual(widths[3], 1)

    async def test_adaptive_box_retains_input(self):
        from PUI.textual import HVBox
        class Example(Application):
            def content(self):
                with Window():
                    with VBox().tLayout(weight=1):
                        with HVBox(600, tMinWidth=60):
                            TextField(DummyBinding('retained'))
        root = Example()
        async with root.ui.run_test(size=(80,30)) as pilot:
            await pilot.pause()
            editor = root.children[0].children[0].children[0].children[0].ui
            for width in (50,80,50,80):
                await pilot.resize_terminal(width,30)
                await pilot.pause()
                box = root.children[0].children[0].children[0]
                self.assertIs(box.children[0].ui, editor)
                self.assertEqual(box.container_x, width>=60)
                self.assertEqual(box.ui.styles.layout.name, 'horizontal' if width>=60 else 'vertical')

    async def test_adaptive_size_and_breakpoints(self):
        class Example(Application):
            def content(self):
                with Window():
                    with VBox().tLayout(weight=1) as container:
                        self.binding = container.tsize()
                        with VBox().visible(False).wideVisible(9999, True).tVisible(False).tWideVisible(60, True):
                            Label('wide')
                        with VBox().wideVisible(1, False).tWideVisible(60, False):
                            Label('compact')
        root = Example()
        async with root.ui.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            original = root.children[0].children[0]._state
            for width in (50, 80, 50, 80):
                await pilot.resize_terminal(width, 30)
                await pilot.pause()
                container = root.children[0].children[0]
                self.assertIs(container._state, original)
                self.assertEqual(container.children[0]._visible, width >= 60)
                self.assertEqual(container.children[1]._visible, width < 60)
                self.assertEqual(root.binding.value, container._state.size)

    async def test_terminal_layout_style_and_reset_are_independent(self):
        class Example(Application):
            decorated = True
            def content(self):
                with Window():
                    with VBox().layout(width=999, height=999).tLayout(width=60, height=20) as box:
                        self.box = box
                        label = Label('Styled').style(color=0xFF0000, bgColor=0xFF0000)
                        if self.decorated:
                            label.tLayout(width=20, height=5, padding=(1, 2), margin=1)
                            label.tStyle(color=0x00FF00, bgColor=0x000011, fontWeight=FontWeight.Bold)
                        self.label = label
        root = Example()
        async with root.ui.run_test(size=(90, 30)) as pilot:
            await pilot.pause()
            self.assertEqual(tuple(root.box.ui.size), (60, 20))
            self.assertIsNone(root.box.size().value)
            self.assertIsNone(root.box._state)
            self.assertEqual(tuple(root.label.ui.region.size), (20, 5))
            self.assertEqual(tuple(root.label.ui.styles.padding), (1, 2, 1, 2))
            self.assertEqual(tuple(root.label.ui.styles.margin), (1, 1, 1, 1))
            self.assertEqual(root.label.ui.styles.color.hex, '#00FF00')
            self.assertTrue(root.label.ui.styles.text_style.bold)
            native = root.label.ui
            root.decorated = False
            root.redraw()
            await pilot.pause()
            self.assertIs(root.label.ui, native)
            self.assertFalse(native.styles.has_rule('color'))
            self.assertFalse(native.styles.has_rule('padding'))
            self.assertFalse(native.styles.has_rule('text_style'))

    async def test_visibility_retains_widget(self):
        class Example(Application):
            shown = True
            def content(self):
                with Window():
                    with VBox():
                        Label('Before')
                        Label('Toggle').visible(self.shown)
                        Label('After')
        root = Example()
        async with root.ui.run_test() as pilot:
            native = None
            for shown in (True, False, True):
                root.shown = shown
                root.redraw()
                await pilot.pause()
                node = root.children[0].children[0].children[1]
                native = native or node.ui
                self.assertIs(node.ui, native)
                self.assertEqual(node.ui.display, shown)

    async def test_terminal_visibility_override_freezes_and_retains_children(self):
        class Example(Application):
            def setup(self):
                self.state = State()
                self.state.shown = False
                self.state.override = None
                self.state.use_override = True
                self.state.text = 'retained'
            def content(self):
                with Window():
                    with VBox():
                        box = VBox().visible(self.state.shown).wideVisible(9999, True)
                        if self.state.use_override:
                            box.tVisible(self.state.override)
                        with box:
                            TextField(self.state('text'))
        root = Example()
        async with root.ui.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            box = root.children[0].children[0].children[0]
            self.assertFalse(box.ui.display)
            self.assertEqual(box.children, [])
            root.state.override = True
            await pilot.pause()
            box = root.children[0].children[0].children[0]
            editor = box.children[0].ui
            self.assertTrue(box.ui.display)
            root.state.override = False
            root.state.shown = True
            await pilot.pause()
            box = root.children[0].children[0].children[0]
            self.assertFalse(box.ui.display)
            self.assertTrue(box.pui_frozen)
            root.state.text = 'changed while hidden'
            await pilot.pause()
            self.assertEqual(editor.value, 'retained')
            root.state.use_override = False
            await pilot.pause()
            box = root.children[0].children[0].children[0]
            self.assertTrue(box.ui.display)
            self.assertFalse(box.pui_frozen)
            self.assertIs(box.children[0].ui, editor)
            self.assertEqual(editor.value, 'changed while hidden')

    async def test_linear_layout_centers_native_child_group(self):
        for box_type in (HBox, VBox, Stack):
            with self.subTest(box=box_type.__name__):
                class Example(Application):
                    def content(self):
                        with Window():
                            with box_type():
                                Button('Short')
                                Button('A considerably longer button label')

                root = Example()
                async with root.ui.run_test(size=(90, 30)) as pilot:
                    await pilot.pause()
                    box = root.children[0].children[0]
                    native = box.ui
                    children = [child.ui for child in box.children]
                    for width, height in ((70, 20), (80, 24)):
                        root.redraw()
                        await pilot.pause()
                        box = root.children[0].children[0]
                        self.assertIs(box.ui, native)
                        self.assertEqual([child.ui for child in box.children], children)
                        # Public native dimensions provide room around the group;
                        # PUI's general terminal dimension API is still deferred.
                        native.styles.width, native.styles.height = width, height
                        await pilot.pause()
                        regions = [child.region for child in children]
                        if box_type is HBox:
                            start, end = min(r.y for r in regions), max(r.bottom for r in regions)
                            target = native.content_region.y + native.content_region.height / 2
                            self.assertEqual(native.styles.align_vertical, 'middle')
                        else:
                            start, end = min(r.x for r in regions), max(r.right for r in regions)
                            target = native.content_region.x + native.content_region.width / 2
                            self.assertEqual(native.styles.align_horizontal, 'left')
                            self.assertTrue(all(r.x == native.content_region.x for r in regions))
                            continue
                        self.assertLessEqual(abs((start + end) / 2 - target), 1)

    async def test_stack_uses_reverse_vertical_order(self):
        labels = ['Bottom', 'Middle', 'Top']

        class Example(Application):
            def content(self):
                with Window():
                    with Stack():
                        for label in labels:
                            Label(label).id(label)

        root = Example()
        async with root.ui.run_test() as pilot:
            for values in (labels[:], labels[:], ['Bottom', 'Middle', 'Top', 'New'],
                           ['Bottom', 'Top'], []):
                labels[:] = values
                root.redraw()
                await pilot.pause()
                stack = root.children[0].children[0]
                children = [child.ui for child in stack.children]
                self.assertEqual(list(stack.ui.children), children[::-1])
                self.assertEqual([child.region.y for child in children],
                                 sorted((child.region.y for child in children), reverse=True))

    async def test_application_title_is_set_without_terminal_output_in_headless_mode(self):
        class Example(Application):
            def content(self):
                with Window():
                    Label('Title')
        root = Example(title='Application title')
        with patch.object(root.ui._title_console, 'set_window_title') as set_title:
            async with root.ui.run_test() as pilot:
                await pilot.pause()
                self.assertEqual(root.ui.title, 'Application title')
                set_title.assert_not_called()

    async def test_placeholder_updates_preserve_edit_buffer_and_signals(self):
        await self.check_textfield(TextField)

    async def test_maskedfield_preserves_binding_and_edit_buffer(self):
        await self.check_textfield(MaskedField)

    async def check_textfield(self, field_type):
        model, edit = DummyBinding(''), DummyBinding('')
        events = []

        class Example(Application):
            options = {'placeholder': 'Enter text'}
            def content(self):
                with Window():
                    field_type(model, edit, **self.options).input(lambda e: events.append(('input', e.value))).change(lambda e: events.append(('change', e.value)))

        root = Example()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            async with root.ui.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                native = root.children[0].children[0].ui
                self.assertEqual(native.password, field_type is MaskedField)
                self.assertEqual(native.placeholder, 'Enter text')
                self.assertEqual((native.value, model.value, edit.value), ('', '', ''))
                self.assertEqual(events, [])
                await pilot.click(native)
                await pilot.press('x')
                await pilot.pause()
                for options in ({'placeholder': 'Updated'}, {'placeholder': ''}, {'placeholder': None}, {}):
                    root.options = options
                    root.redraw()
                    await pilot.pause()
                    self.assertIs(root.children[0].children[0].ui, native)
                    self.assertEqual(native.password, field_type is MaskedField)
                    self.assertEqual(native.placeholder, options.get('placeholder') or '')
                    self.assertEqual((native.value, model.value, edit.value), ('x', '', 'x'))
                    self.assertEqual(events, [('input', 'x')])
                await pilot.press('enter')
                await pilot.pause()
                self.assertEqual(model.value, 'x')
                self.assertEqual(events, [('input', 'x'), ('change', 'x')])
                for value in ('programmatic', ''):
                    model.value = value
                    root.redraw()
                    await pilot.pause()
                    self.assertEqual((native.value, edit.value), (value, value))
                    self.assertEqual(events, [('input', 'x'), ('change', 'x')])
                await pilot.press('y')
                await pilot.pause()
                self.assertEqual((native.value, model.value, edit.value), ('y', '', 'y'))
                self.assertEqual(events[-1], ('input', 'y'))
        self.assertNotIn('<ERROR', output.getvalue(), output.getvalue())

    async def test_textfield_follows_model_reset_by_change_handler(self):
        # The change handler sets the model back to its value at the last
        # update before any update saw the edit: the editor must follow.
        model = DummyBinding('')

        def clear(e):
            model.value = ''

        class Example(Application):
            def content(self):
                with Window():
                    TextField(model).change(clear)

        root = Example()
        async with root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            native = root.children[0].children[0].ui
            await pilot.click(native)
            await pilot.press('x', 'enter')
            await pilot.pause()
            root.redraw()
            await pilot.pause()
            self.assertEqual((native.value, model.value), ('', ''))

    async def test_textfield_submit_on_enter(self):
        model = DummyBinding('')
        events = []

        class Example(Application):
            def content(self):
                with Window():
                    TextField(model).change(lambda e: events.append(('change', e.value))).submit(lambda e: events.append(('submit', e.value)))

        root = Example()
        async with root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            native = root.children[0].children[0].ui
            await pilot.click(native)
            await pilot.press('x', 'enter')
            await pilot.pause()
            self.assertEqual(events[-2:], [('change', 'x'), ('submit', 'x')])

    async def test_textfield_ref_focus(self):
        from PUI import ref

        class Example(Application):
            def content(self):
                with Window():
                    with VBox():
                        TextField(DummyBinding('')).ref('textual-focus-field')
                        TextField(DummyBinding(''))

        root = Example()
        async with root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            first = root.children[0].children[0].children[0].ui
            second = root.children[0].children[0].children[1].ui
            await pilot.click(second)
            await pilot.pause()
            self.assertIs(root.ui.focused, second)
            ref('textual-focus-field').focus()
            await pilot.pause()
            await pilot.pause()
            self.assertIs(root.ui.focused, first)

    async def test_disabled_button_retains_widget_and_blocks_activation(self):
        clicks = []

        class Example(Application):
            options = {'disabled': True}
            def content(self):
                with Window():
                    Button('Run', **self.options).click(lambda e: clicks.append('click'))

        root = Example()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            async with root.ui.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                native = root.children[0].children[0].ui
                expected_clicks = 0
                for options in ({'disabled': True}, {'disabled': False}, {'disabled': True}, {}):
                    root.options = options
                    root.redraw()
                    await pilot.pause()
                    button = root.children[0].children[0]
                    enabled = not options.get('disabled', False)
                    self.assertIs(button.ui, native)
                    self.assertEqual(native.disabled, not enabled)
                    await pilot.click(native)
                    await pilot.pause(native.active_effect_duration)
                    expected_clicks += enabled
                    self.assertEqual(len(clicks), expected_clicks)
                    native.focus()
                    await pilot.press('enter')
                    await pilot.pause(native.active_effect_duration)
                    expected_clicks += enabled
                    self.assertEqual(len(clicks), expected_clicks)
        self.assertNotIn('<ERROR', output.getvalue(), output.getvalue())

    async def test_disabled_selection_retains_widgets_and_blocks_clicks(self):
        flag, choice = DummyBinding(True), DummyBinding('one')

        class Example(Application):
            options = {'disabled': True}
            def content(self):
                with Window():
                    with VBox():
                        Checkbox('Check', flag, **self.options)
                        RadioButton('Radio', 'two', choice, **self.options)

        root = Example()
        async with root.ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            native = [node.ui for node in root.children[0].children[0].children]
            for options in ({'disabled': True}, {'disabled': False}, {'disabled': True}, {}):
                flag.value, choice.value = True, 'one'
                root.options = options
                root.redraw()
                await pilot.pause()
                controls = root.children[0].children[0].children
                enabled = not options.get('disabled', False)
                for node, ui in zip(controls, native):
                    self.assertIs(node.ui, ui)
                    self.assertEqual(ui.disabled, not enabled)
                self.assertTrue(native[0].value)
                self.assertFalse(native[1].value)
                for ui in native:
                    await pilot.click(ui)
                    await pilot.pause()
                self.assertEqual(flag.value, not enabled)
                self.assertEqual(choice.value, 'two' if enabled else 'one')

    async def test_textfield_expands_horizontally_at_native_height(self):
        class Example(Application):
            def content(self):
                with Window():
                    with HBox():
                        TextField(DummyBinding('value'))

        root = Example()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            async with root.ui.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                field = root.children[0].children[0].children[0]
                self.assertEqual(field.expand_x_prio, 4)
                self.assertEqual(str(field.ui.styles.width), '1fr')
                self.assertEqual(str(field.ui.styles.height), 'auto')
        self.assertNotIn('<ERROR', output.getvalue(), output.getvalue())

    async def test_buffered_textfield_does_not_redraw_during_mount(self):
        state = State()
        state.text = 'initial'
        state.editing = ''

        class Editor(PUIView):
            def content(self):
                with VBox():
                    Label('State:' + state.text)
                    TextField(state('text'))
                    Label('Editing:' + state.editing)
                    TextField(state('text'), state('editing'))

        class Example(Application):
            def content(self):
                with Window():
                    Editor()

        root = Example()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            async with root.ui.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                fields = list(root.ui.query('Input'))
                self.assertEqual(len(fields), 2)
                self.assertEqual(state.editing, 'initial')
                await pilot.click(fields[1])
                await pilot.press('end', 'x')
                await pilot.pause()
                self.assertEqual(state.editing, 'initialx')
                self.assertEqual(state.text, 'initial')
        self.assertNotIn('<ERROR', output.getvalue(), output.getvalue())


if __name__ == '__main__':
    unittest.main()
