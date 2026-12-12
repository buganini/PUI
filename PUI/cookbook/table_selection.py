from .config import *


class TableSelectionExample(PUIView):
    class People(BaseTableAdapter):
        def __init__(self, people):
            self.people = people

        def data(self, row, col):
            return self.people[row][col]

        def rowKey(self, row):
            # A stable key: the selection follows the row when rows move.
            return self.people[row][0]

        def columnHeader(self, col):
            return ("Name", "Role")[col]

        rowHeader = None

        def rowCount(self):
            return len(self.people)

        def columnCount(self):
            return 2

    def setup(self):
        self.state = State()
        self.state.selected = "Grace"
        self.state.fruit = None
        self.state.reverse = False
        self.people = [
            ("Ada", "Engineer"),
            ("Grace", "Admiral"),
            ("Linus", "Maintainer"),
            ("Margaret", "Director"),
        ]

    def reverse(self, event):
        self.state.reverse = not self.state.reverse

    def select_last(self, event):
        self.state.selected = "Margaret"

    def clear(self, event):
        self.state.selected = None

    def content(self):
        people = list(reversed(self.people)) if self.state.reverse else self.people
        with VBox():
            Label(f"Adapter rows keyed by rowKey(): {self.state.selected!r}")
            with HBox():
                Button("Reverse rows").click(self.reverse)
                Button("Select Margaret").click(self.select_last)
                Button("Clear").click(self.clear)
                Spacer()
            Table(self.People(people), selection=self.state("selected"))

            Label(f"Declarative rows keyed by .id(): {self.state.fruit!r}")
            with Table(columnHeader=["Fruit", "Colour"], selection=self.state("fruit")):
                for fruit, colour in (("apple", "red"), ("banana", "yellow"), ("cherry", "dark red")):
                    with TableNode().id(fruit):
                        TableNode(fruit)
                        TableNode(colour)
