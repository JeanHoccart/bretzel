from bretzel import Bretzel, page, refreshable, ui
from bretzel.state import AppState, PageState, field

class Groceries(AppState):
    items: list[str] = field(default_factory=list)

class New(PageState):
    item: str = field(default="")

def add(new: New):
    with Groceries.lock() as groceries:
        groceries.items = [*groceries.items, new.item]
    new.item = ""

@refreshable
def shopping_list():
    for item in Groceries().items:
        ui.text(item)
    with ui.form(on_submit=add), ui.hstack():
        ui.input(value=New().item, placeholder="Something to buy",
                 required=True)
        ui.button("Add", type="submit")

@page("/")
def home():
    with ui.container(width="sm"), ui.vstack():
        ui.heading("Groceries")
        shopping_list()

app = Bretzel(title="Groceries")
app.include(home)
