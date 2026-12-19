from functools import partial
from rlcompleter import Completer

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QClipboard, QInputMethodEvent, QKeySequence, QSyntaxHighlighter, QTextCursor
from PySide6.QtWidgets import QApplication
from _pyrepl.console import Event
from _pyrepl.readline import ModuleCompleter, ReadlineAlikeReader, ReadlineConfig
from _pyrepl.simple_interact import _more_lines, _strip_final_indent
from pygments.style import Style
from pygments.token import Comment, Generic, Keyword, Name, Number, String
from qtconsole.console_widget import ConsoleWidget
from qtconsole.frontend_widget import FrontendWidget


class _Dark(Style):
    styles = {Generic.Prompt: "#c678dd", Keyword: "#61afef", Name.Builtin: "#56b6c2",
              Number: "#e5c07b", String: "#98c379", Comment: "#abb2bf"}


class _Light(Style):
    styles = {Generic.Prompt: "#8339a5", Keyword: "#005ca8", Name.Builtin: "#006b73",
              Number: "#915000", String: "#35721c", Comment: "#586576"}


_KEYS = {
    Qt.Key_Return: "\n", Qt.Key_Enter: "\n", Qt.Key_Tab: "\t",
    Qt.Key_Left: "left", Qt.Key_Right: "right", Qt.Key_Up: "up", Qt.Key_Down: "down",
    Qt.Key_Home: "home", Qt.Key_End: "end", Qt.Key_PageUp: "page up", Qt.Key_PageDown: "page down",
    Qt.Key_Backspace: "backspace", Qt.Key_Delete: "delete",
}


class _Display:
    def __init__(self, widget):
        self.widget = widget
        self.prepare()

    def getheightwidth(self):
        control = self.widget._control
        viewport = control.viewport()
        metrics = control.fontMetrics()
        return (max(6, viewport.height() // metrics.lineSpacing()),
                max(20, viewport.width() // metrics.horizontalAdvance("M")))

    def prepare(self):
        self.height, self.width = self.getheightwidth()

    def finish(self):
        pass

    def restore(self):
        pass

    def refresh(self, screen, xy):
        widget = self.widget
        reader = widget.reader
        widget._clear_temporary_buffer()
        widget.input_buffer = reader.get_unicode()
        if reader.cmpltn_menu_visible:
            widget._fill_temporary_buffer(widget._control.textCursor(), "\n".join(reader.cmpltn_menu))
        self.move_cursor(*xy)

    def move_cursor(self, x, y):
        widget = self.widget
        reader = widget.reader
        prefix = "".join(reader.buffer[:reader.pos])
        offset = len(prefix.encode("utf-16-le")) // 2 + prefix.count("\n") * len(widget._continuation_prompt)
        cursor = widget._get_prompt_cursor()
        cursor.setPosition(widget._prompt_pos + offset)
        widget._control.setTextCursor(cursor)
        widget._control.ensureCursorVisible()


class _Console(FrontendWidget):
    def __init__(self, shell, submit):
        super().__init__(enable_calltips=False, paging="none", override_shortcuts=True)
        self.setAcceptDrops(False)
        self.setFocusProxy(self._control)
        self._highlighter.transform_ipy_prompt = self._highlight_prompt
        self._set_colors()
        self._submit = submit
        config = ReadlineConfig(readline_completer=Completer(shell.locals).complete,
                                module_completer=ModuleCompleter(shell.locals))
        self.reader = ReadlineAlikeReader(_Display(self), config=config, more_lines=partial(_more_lines, shell))
        self.reader.can_colorize = False
        self._prompt_next()

    def _highlight_prompt(self, line):
        highlighter = self._highlighter
        code = highlighter.transform_classic_prompt(line)
        if len(code) < len(line):
            QSyntaxHighlighter.setFormat(highlighter, 0, len(line) - len(code), highlighter._get_format(Generic.Prompt))
        return code

    def _set_colors(self):
        palette = self._control.palette()
        dark = palette.base().color().lightness() < palette.text().color().lightness()
        self._highlighter.set_style(_Dark if dark else _Light)
        self._highlighter.rehighlight()

    def _prompt_next(self):
        self._show_prompt(">>> ")
        self._control.setUndoRedoEnabled(False)
        self.reader.prepare()
        self.reader.refresh()

    def _execute(self, source, hidden):
        try:
            self._append_plain_text(self._submit(source))
        finally:
            self._prompt_next()

    def _selection(self):
        cursor = self._control.textCursor()
        if cursor.selectionStart() < self._prompt_pos:
            return self.reader.pos, self.reader.pos

        def offset(pos):
            cursor.setPosition(self._prompt_pos)
            cursor.setPosition(pos, QTextCursor.KeepAnchor)
            text = cursor.selectedText().replace("\u2029" + self._continuation_prompt, "\n")
            return min(len(text), len(self.reader.buffer))

        anchor, pos = cursor.anchor(), cursor.position()
        point = offset(pos)
        return (point if anchor == pos else offset(anchor)), point

    def _command(self, name, data):
        reader = self.reader
        anchor, reader.pos = self._selection()
        if reader.msg or reader.cmpltn_menu_visible:
            reader.msg = ""
            reader.dirty = True
        if name in ("self-insert", "delete", "backspace-dedent") and anchor != reader.pos:
            start, end = sorted((anchor, reader.pos))
            reader.pos = start
            reader.arg = end - start
            reader.last_refresh_cache.invalidated = True
            reader.do_cmd(("delete", ["delete"]))
            if name in ("delete", "backspace-dedent"):
                return
        reader.do_cmd((name, data))
        if reader.finished:
            reader.restore()
            ConsoleWidget.do_execute(self, _strip_final_indent(reader.get_unicode()), True, "")

    def _insert(self, text):
        if text and not self._executing:
            self._command("self-insert", list(text.replace("\r\n", "\n").replace("\r", "\n")))

    def paste(self, mode=QClipboard.Clipboard):
        self._insert(QApplication.clipboard().text(mode))

    def can_cut(self):
        anchor, pos = self._selection()
        return not self._executing and anchor != pos

    def cut(self):
        if self.can_cut():
            self.copy()
            self._command("delete", ["delete"])

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton
                and obj is self._control.viewport()):
            self.activateWindow()
            self._control.setFocus(Qt.MouseFocusReason)
        if event.type() == QEvent.PaletteChange and obj is self._control and self._highlighter is not None:
            self._set_colors()
        if event.type() == QEvent.InputMethod and obj is self._control:
            if self._executing:
                return True
            if event.commitString() or event.replacementLength():
                QApplication.sendEvent(obj, QInputMethodEvent())
                if event.replacementLength():
                    cursor = obj.textCursor()
                    start = cursor.position() + event.replacementStart()
                    if self._prompt_pos <= start <= self._get_end_pos() - event.replacementLength():
                        cursor.setPosition(start)
                        cursor.setPosition(start + event.replacementLength(), QTextCursor.KeepAnchor)
                        obj.setTextCursor(cursor)
                        self._command("delete", ["delete"])
                self._insert(event.commitString())
                return True
            if event.preeditString():
                if self.can_cut():
                    self._command("delete", ["delete"])
                elif obj.textCursor().selectionStart() < self._prompt_pos:
                    self.reader.update_cursor()
        return super().eventFilter(obj, event)

    def _event_filter_console_keypress(self, event):
        key = event.key()
        copy = event.matches(QKeySequence.Copy)
        if copy and self._control.textCursor().hasSelection():
            self.copy()
        elif self._executing:
            return True
        elif event.matches(QKeySequence.Paste):
            self.paste()
        elif event.matches(QKeySequence.Cut):
            self.cut()
        elif key == Qt.Key_Escape or copy:
            self.reader.msg = ""
            self.reader.cmpltn_reset()
            self.reader.prepare()
            self.reader.refresh()
        elif key in (Qt.Key_Return, Qt.Key_Enter) and event.modifiers() & Qt.ShiftModifier:
            self._insert("\n")
        elif key in _KEYS:
            shift = event.modifiers() & Qt.ShiftModifier
            anchor = self._control.textCursor().anchor()
            trans = self.reader.input_trans
            trans.push(Event("key", _KEYS[key]))
            name, data = trans.get()
            self._command(name, data)
            if shift and key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End):
                cursor = self._control.textCursor()
                pos = cursor.position()
                cursor.setPosition(max(self._prompt_pos, anchor))
                cursor.setPosition(pos, QTextCursor.KeepAnchor)
                self._control.setTextCursor(cursor)
        elif event.text() and event.text()[0] >= " ":
            self._insert(event.text())
        return True


def create_console(shell, submit):
    return _Console(shell, submit)
