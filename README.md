# Calculator

A scientific and graphing calculator built with PyQt6 and Matplotlib.

![Graphing mode with four functions plotted](docs/graphing.png)

![Scientific mode with keypad and history](docs/scientific.png)

## Run

Needs Python 3.10 or newer.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

On Windows, use `.venv\Scripts\` in place of `.venv/bin/`.

Run the tests with `.venv/bin/python -m unittest`.

## Input notes

- `2pi`, `3(4+1)` and `2sin(x)` multiply; so `1/2x` means `(1/2)*x`.
- `%` is percent (`50%` = 0.5) unless a value follows it, when it is modulo (`10%3` = 1).
- `e` is always Euler's number. Scientific notation uses a capital: `2E5`.
- Closing brackets at the very end can be left off: `sqrt(9`.
- `Ans` is the last result. Graphs always use radians.

| Key | Action |
|---|---|
| Enter | Evaluate, or plot |
| Esc | Clear the entry (scientific) |
| Ctrl+1 / Ctrl+2 | Scientific / Graphing |
| Drag / scroll | Pan / zoom the graph |

## Layout

- `calculator/engine.py`: tokeniser, parser and evaluators (no `eval`, no UI)
- `calculator/sampling.py`: turns a function into points, handling asymptotes and domain edges
- `calculator/ui/`: the window, both modes, the canvas and the theme

## License

[MIT](LICENSE)
