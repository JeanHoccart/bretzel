from bretzel import Bretzel, page, ui


def equipment():
    return [
        {"id": 1, "name": "Camera", "holder": "Camille"},
        {"id": 2, "name": "Conference speaker", "holder": None},
        {"id": 3, "name": "Laptop for visitors", "holder": None},
        {"id": 4, "name": "Projector", "holder": "Paul"},
    ]


def status(holder, row):
    if holder:
        return ui.badge(f"With {holder}", color="warning")
    return ui.badge("Available", color="success")


@page("/")
def home():
    with ui.container(width="md"), ui.vstack():
        ui.heading("Equipment")
        ui.table(
            columns=[
                ui.column("name", label="Item"),
                ui.column("holder", label="Status", render=status),
            ],
            rows=equipment(),
            row_key="id",
        )


app = Bretzel(title="Equipment")
app.include(home)
