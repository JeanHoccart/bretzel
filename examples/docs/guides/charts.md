# Charts

Bretzel draws charts on the server, as SVG. There's no chart library to
load, so a chart is there as soon as the page is. They're made for reading:
hovering shows the values, but there's no zoom or panning.

## The components

- [`ui.line_chart`](https://ui.bretzel-py.dev/line-chart): how a value changes over time.
- [`ui.bar_chart`](https://ui.bretzel-py.dev/bar-chart): a comparison between categories.
- [`ui.pie_chart`](https://ui.bretzel-py.dev/pie-chart): shares of a whole.
- [`ui.scatter_chart`](https://ui.bretzel-py.dev/scatter-chart): two measures against each other.
- [`ui.histogram`](https://ui.bretzel-py.dev/histogram): how raw values spread out.
- [`ui.sparkline`](https://ui.bretzel-py.dev/sparkline): a tiny trend, inside a sentence or a table cell.
- [`ui.stat`](https://ui.bretzel-py.dev/stat): one key figure with its label.

Each name opens the gallery, where the chart is drawn beside its code. Their
parameters are on [Components](/components).

## The data

A chart takes a list of pairs: `(x, y)` for a line or a scatter,
`(label, value)` for bars and pies.

```python
from bretzel import ui

ui.line_chart([(1, 12), (2, 19), (3, 14), (4, 23)])
ui.bar_chart([("Jan", 12), ("Feb", 18), ("Mar", 9)])
ui.pie_chart([("Direct", 42), ("Search", 31), ("Referral", 27)])
```

For several lines on one chart, give one `Series` per line:

```python
from bretzel import ui
from bretzel.components import Series

last_year = [(1, 10), (2, 14), (3, 13)]
this_year = [(1, 12), (2, 19), (3, 17)]

ui.line_chart([Series(name="2025", data=last_year),
               Series(name="2026", data=this_year)],
              show_legend=True)
```

A point in another shape raises an error that says what was expected. An
empty list shows "No data". A `None` value leaves a gap in the line instead of dropping it to zero, and
two series don't need the same dates.

## Useful settings

```python
from bretzel import ui

sales = [(1, 1200), (2, 1900), (3, 1400), (4, 2300)]

ui.line_chart(sales, smooth=False, area_fill=True, y_unit="€",
              y_reference_lines=[(2000, "Target")])
```

- The line is a gentle curve that never overshoots the points;
  `smooth=False` draws straight segments.
- `area_fill=True` fills under the line. Good for a volume, misleading
  for an average.
- `y_unit=` and `y_format=` format the axis.
- `y_reference_lines=` draws a target or a threshold; `x_reference_lines=`
  marks a moment, like a release.
- `show_axis=False` and `show_gridlines=False` for a small, quiet chart.

## In a sentence

```python
from bretzel import ui

with ui.hstack(gap="sm", align="center"):
    ui.text("Revenue")
    ui.sparkline([3, 5, 4, 6, 8], color="success")
    ui.text("+18%", color="success")
```
