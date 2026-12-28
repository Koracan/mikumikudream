# Extending MikuMikuDream

## Built-in scripts

`python_scripts` (in front) and `plugins` (at the end) sit beside the executable.

A built-in script is a module under `python_scripts`, and a menu row names one of its functions: the window imports the module once at startup and connects the row to that function, so a click is a plain Python call; the call joins the step it runs in and opens one when there is none.

## Plugins

A plugin is a directory under `plugins/` named as a Python package, with `plugin.py` in it. The window imports each one once at startup, in directory order: no manifest, no switch, no reload, no sandbox. Its `register(add_menu_actions)` is the entry: `add_menu_actions(menu, rows)` hands one menu the rows it adds, each row a label and a callable; the window translates the label through the plugin's own `catalog.tsv` when it has one, appends the rows in the order given, and connects each one through `{{module_entry:callback}}`, the same path the window's own rows take. A plugin row carries no combination: the key table names the window's own rows.
