# Forms

A form in Bretzel is a state class, fields bound to it, and a function
that receives it when the form is sent. The checks live on the state, so
the same rules hold for the form, an import script or any other code that
writes the data.

## A whole form

```python
from bretzel import Bretzel, page, refreshable, ui
from bretzel.state import PageState, field, validator


class Signup(PageState):
    name: str = field(default="")
    email: str = field(default="")
    seats: int = field(default=1)

    @validator("name")
    def check_name(self, value: str) -> str:
        if not value.strip():
            raise ValueError("Please give your name.")
        return value.strip()

    @validator("email")
    def check_email(self, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value:
            raise ValueError("This doesn't look like an email address.")
        return value


def register(form: Signup) -> None:
    if form.errors:
        return
    ui.notification(f"Welcome, {form.name}.", color="success")


@refreshable
def signup_form() -> None:
    signup = Signup()
    with ui.form(on_submit=register), ui.vstack(gap="md"):
        with ui.form_field(label="Name", required=True):
            ui.input(value=signup.name)
        with ui.form_field(label="Email", hint="Your work address"):
            ui.input(value=signup.email, type="email")
        with ui.form_field(label="Seats"):
            ui.number_input(value=signup.seats, min=1, max=50)
        ui.button("Sign up", type="submit", color="primary")


@page("/")
def home() -> None:
    with ui.container(width="sm", classes="py-8"):
        signup_form()


app = Bretzel(title="Sign up")
app.include(home)
```

- `ui.input(value=signup.email)` binds the field to `Signup.email`. You
  don't write `name=`: Bretzel names the field after the state.
- `register` asks for a `Signup`, so it receives one, filled in from the
  form, with each value converted to the field's type: `seats` arrives as
  an `int`.
- `ui.form_field` puts the label above the field and the hint or the
  error below. It also links them for screen readers.
- `required=True` draws the asterisk and tells screen readers. It doesn't
  stop an empty form: that rule is `check_name`, on the state.

## When a value is refused

A `@validator("field")` runs each time the field is written. It returns
the value to keep, so it can clean it up too, as `check_email` does. To
refuse, it raises a `ValueError` with a message for the person.

When that happens during a form submission, the field keeps its old
value, the message goes to `form.errors`, and the form is drawn again
with the message under the field and the text the person typed still
there. Your function decides what to do: here, `if form.errors: return`.

A check that needs several fields at once is a `@validator` without a
field name. It runs after any change and sees the whole state; its
message goes to `form.errors["_"]`.

```python
from bretzel.state import FormError, PageState, field, validator


class Booking(PageState):
    nights: int = field(default=1)
    guests: int = field(default=1)

    @validator
    def check_size(self) -> None:
        if self.guests > 4 * self.nights:
            raise FormError("That's a lot of guests for so few nights.")
```

Show it above the button with `ui.alert(form.errors.get("_"), color="error")`
when it isn't empty.

## Empty the form after it is sent

Write the field's empty value at the end of your function, and the field
empties on the screen. That write goes through the validator like any
other, so let the empty value pass there, and ask for what is missing in
your function:

```python
from bretzel import ui
from bretzel.state import PageState, field, validator


class Invitation(PageState):
    email: str = field(default="")

    @validator("email")
    def check_email(self, value: str) -> str:
        value = value.strip().lower()
        if value and "@" not in value:
            raise ValueError("This doesn't look like an email address.")
        return value


def invite(form: Invitation) -> None:
    if form.errors:
        return
    if not form.email:
        ui.notification("Which address?", color="error")
        return
    ui.notification(f"Invitation sent to {form.email}.", color="success")
    form.email = ""
```

A validator that refuses an empty value, like `check_name` above, refuses
this write too: the `ValueError` is then raised in your function, after
its work is done. For such a form, end with `redirect("/thanks")`: a
`PageState` starts fresh on the next page.

## Why on the state

An app has one form and many ways to write the same data: a CSV import,
another page, a script. A rule on the state field covers all of them; a
rule written in the form covers only the form.

## Other fields

Every field component binds the same way, with `value=` (`checked=` for a
checkbox and a switch, `files=` for `ui.file_upload`): `ui.textarea`,
`ui.number_input`, `ui.select`, `ui.combobox`, `ui.checkbox`, `ui.switch`,
`ui.radio_group`, `ui.date_picker`, and more in the
[catalogue](/components). A date field gives your function a `date`, a
number field a number.

The recipe [Edit a row in a dialog](/recipes/edit-dialog) puts a form in
a dialog, on top of a table.
