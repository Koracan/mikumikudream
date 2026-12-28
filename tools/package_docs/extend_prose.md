# Extending MikuMikuDream

## Built-in scripts

`python_scripts` (in front) and `plugins` (at the end) sit beside the executable.

A built-in script is a module under `python_scripts`, and a menu row names one of its functions: the window imports the module once at startup and connects the row to that function, so a click is a plain Python call; the call joins the step it runs in and opens one when there is none.

## Callbacks and steps

A script that runs to the end is already one step, so its own operator calls need no wrapper. A function something else calls later, such as a Qt signal handler or a timer slot, is not inside any step: it must be wrapped with `{{module_entry:callback}}`, which opens a step for the call so its operators land and report failures. The window already wraps the callable a built-in script or plugin registers as a menu row; use `{{module_entry:callback}}` yourself where your own code connects something that is called later.

The step the wrapper opens is one undo cell: a failure rolls it back and is reported once, on the window when there is one and on stderr otherwise. Called while a step is already open, the wrapped function joins that step instead of opening another cell. `{{module_entry:callback}}(function, on_failure=handler)` replaces the default report.

```python
import mmdm

@mmdm.callback
def step_later():
    mmdm.ops.set_frame(frame=0)

timer.timeout.connect(step_later)
```

## Plugins

A plugin is a directory under `plugins/` named as a Python package, with `plugin.py` in it. The window imports each one once at startup, in directory order: no manifest, no switch, no reload, no sandbox. Its `register(add_menu_actions)` is the entry: `add_menu_actions(menu, rows)` hands one menu the rows it adds, each row a label and a callable; the window translates the label through the plugin's own `catalog.tsv` when it has one, appends the rows in the order given, and connects each one through `{{module_entry:callback}}`, the same path the window's own rows take. A plugin row carries no combination: the key table names the window's own rows.
