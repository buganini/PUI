from .config import *

state = State()
state.text = 1.23
state.editing = ""
state.line = ""
state.lines = []

class TextFieldExample(PUIView):
    def clear_state(self, event):
        state.text = ""

    def set_something(self, event):
        state.text = "something"

    def add_line(self, event):
        state.lines.append(event.value)
        state.line = ""
        ref("cookbook.textfield.line").focus()

    def content(self):
        with VBox():
            with HBox():
                Button("Clear").click(self.clear_state)
                Button("Set something").click(self.set_something)
                Spacer()

            Label("State Model")
            Label("State:" + str(state.text))
            (TextField(state("text"), placeholder="Enter text")
                .input(lambda e: print("input", e))
                .change(lambda e: print("change", e)))

            Label("Submit: Enter adds a line and keeps the focus")
            (TextField(state("line"), placeholder="Type and press Enter")
                .ref("cookbook.textfield.line")
                .submit(self.add_line))
            for line in state.lines:
                Label(line)

            Label("Editing Buffer Model")
            Label("State:" + str(state.text))
            Label("Editing:" + str(state.editing))
            TextField(state("text"), state("editing"))

            Spacer()
