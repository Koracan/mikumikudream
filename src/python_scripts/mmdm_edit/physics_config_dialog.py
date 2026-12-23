import mmdm
from mmdm import i18n
from mmdm import window
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainter, QPalette, QPen
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QGroupBox, QLabel,
                               QListWidget, QPushButton, QSpinBox, QVBoxLayout, QWidget)

KEY_PREFIX = 'dialog.physics-config.'
SEEDS = ('rest', 'stance', 'start_frame_pose')
UNSWEPT = SEEDS[2]
PROFILE = 'profile'
WRITE = 'write'
RESET = 'reset'
HOLD = 'hold'
DROP = 'drop'
LOW = 0
HIGH = 127
STEPS_MOST = 2 ** 31 - 1
SIDE = 240
GRID = 4
DOT = 4
RING = 7
WORDS = ('caption', 'close', 'reset', 'cells', 'seed', 'blend-steps', 'hold-steps', 'curve', 'source',
         'source.profile', 'source.document', 'reading', 'reading.none', 'reading.steps',
         'reading.max-linear-velocity', 'reading.max-angular-velocity', 'reading.max-step-displacement',
         'reading.master-bone', 'problem.seed', 'problem.steps', 'problem.curve', 'problem.unchanged',
         'problem.profile')


def a_sentence(key, cells=()):
    text = i18n.tr(KEY_PREFIX + key)
    return text % cells if cells else text


def words():
    """Every sentence this box shows, by its slot: one language switch moves all of them."""
    slots = WORDS + tuple('seed.' + name for name in SEEDS)
    return dict((slot, a_sentence(slot)) for slot in slots)


def _beat_the_picture():
    """One beat of the picture on the canvas the window draws: the box reads the world after a drag, and the"""
    width, height = window.viewport_canvas()
    mmdm.ops.beat(width=width, height=height)


def _a_curve(curve):
    try:
        numbers = [int(one) for one in curve]
    except (TypeError, ValueError):
        return None
    if len(numbers) != 4 or any(one < LOW or one > HIGH for one in numbers):
        return None
    return numbers


def _the_cells(reading):
    reading = reading or {}
    return (reading.get('preroll_seed'), reading.get('preroll_blend_steps'), reading.get('preroll_hold_steps'),
            _a_curve(reading.get('preroll_curve') or ()))


def plan(reading, draft, action=WRITE):
    """The one operator call one change asks for, and the key that says why it asks for none.

    reading is what the session answered and draft is the four cells the widgets hold now; a change that would leave
    the cells in effect exactly as they stand asks for no call at all.
    """
    if action == DROP:
        return ('_hold_preroll_curve', {'phase': 'drop'}), None
    if action == RESET:
        if (reading or {}).get('preroll_source') == PROFILE:
            return None, ('problem.profile', ())
        return ('reset_preroll', {}), None
    curve = _a_curve(draft.get('curve') or ())
    if curve is None:
        named = ', '.join(str(one) for one in (draft.get('curve') or ()))
        return None, ('problem.curve', (named,))
    if action == HOLD:
        return ('_hold_preroll_curve', {'phase': 'hold', 'curve': curve}), None
    seed = draft.get('seed')
    if seed not in SEEDS:
        return None, ('problem.seed', (seed,))
    lengths = []
    for name in ('blend_steps', 'hold_steps'):
        steps = draft.get(name)
        if not isinstance(steps, int) or steps < 0 or steps > STEPS_MOST:
            return None, ('problem.steps', (name, steps))
        lengths.append(steps)
    brush = 0 if seed == UNSWEPT else lengths[0]
    if (seed, brush, lengths[1], curve) == _the_cells(reading):
        return None, ('problem.unchanged', ())
    return ('set_preroll', {'seed': seed, 'blend_steps': lengths[0], 'hold_steps': lengths[1],
                            'curve': curve}), None


def _a_number(value):
    return '%.6g' % value


def _a_model(model):
    name = model.get('name') or ''
    identity = model.get('identity') or ''
    return '%s %s' % (identity, name) if name else identity


def readout(reading, diagnostics):
    """The reading area's rows: what this pre-roll spent, and the bone each model of the scene stands on."""
    preroll = (diagnostics or {}).get('preroll') or {}
    recorded = bool(preroll.get('recorded'))
    rows = [('reading.steps', (preroll.get('steps', 0),))] if recorded else [('reading.none', ())]
    if recorded:
        for name in ('max_linear_velocity', 'max_angular_velocity', 'max_step_displacement'):
            rows.append(('reading.' + name.replace('_', '-'), (_a_number(preroll.get(name) or 0.0),)))
    for model in (reading or {}).get('models') or ():
        rows.append(('reading.master-bone', (_a_model(model), model.get('master_bone') or '')))
    return rows


class CurvePage(QWidget):
    """The blend curve's plot: curve_plot answers the pixels it draws and the handle a press lands on, so this page
    walks those answers instead of computing a curve of its own. A drag holds the numbers it drafts in the view and
    lands them on the release."""

    def __init__(self, curve, told, parent=None):
        super().__init__(parent)
        self._curve = [int(one) for one in (curve or (LOW, LOW, HIGH, HIGH))]
        self._before = list(self._curve)
        self._told = told
        self._held = 0
        self._hovered = 0
        self._dragged = False
        self._reaches = False
        self._candidate = False
        self.setMinimumSize(SIDE, SIDE)
        self.setMouseTracking(True)

    def curve(self):
        return list(self._curve)

    def set_curve(self, curve):
        if curve is None:
            return
        self._curve = [int(one) for one in curve]
        self._before = list(self._curve)
        self.update()

    def cancel(self):
        """Put the numbers back where the drag found them and take the candidate out of the view; answers whether
        there was a drag to cancel."""
        live = self._candidate or self._dragged
        self._drop()
        self._held = 0
        self._hovered = 0
        self._dragged = False
        self._reaches = False
        self.update()
        return live

    def press_at(self, x, y):
        self._before = list(self._curve)
        hit = self._asked((x, y))['hit']
        self._held = hit if hit is not None else 0
        self._hovered = self._held
        self._dragged = False
        self._reaches = False
        self.update()

    def drag_at(self, x, y):
        if self._held == 0:
            hit = self._asked((x, y))['hit']
            self._hovered = hit if hit is not None else 0
            self.update()
            return
        answer = self._asked((x, y), self._held)
        if not answer['reaches']:
            self._drop()
            return
        self._reaches = True
        drafted_values = answer['drafted']
        if drafted_values is None:
            self._drop()
            return
        drafted = [int(one) for one in drafted_values]
        if drafted == self._curve:
            return
        self._dragged = True
        self._curve = drafted
        self._candidate = True
        self._told.held()
        self.update()

    def release_at(self, x, y):
        lands = self._held != 0 and self._dragged and self._reaches and self._curve != self._before
        self._held = 0
        self._dragged = False
        self._reaches = False
        if lands:
            self._before = list(self._curve)
            self._candidate = False
            self._told.landed()
        else:
            self._drop()
        hit = self._asked((x, y))['hit']
        self._hovered = hit if hit is not None else 0
        self.update()

    def _drop(self):
        if not self._candidate:
            return
        self._candidate = False
        self._curve = list(self._before)
        self._told.dropped()
        self.update()

    def _asked(self, point=None, handle=0):
        params = {'curve': list(self._curve), 'extent': (float(self.width()), float(self.height()))}
        if point is not None:
            params['point'] = (float(point[0]), float(point[1]))
        if handle:
            params['handle'] = handle
        return mmdm.ops.curve_plot(**params)

    def mousePressEvent(self, event):
        at = event.position()
        self.press_at(at.x(), at.y())

    def mouseMoveEvent(self, event):
        at = event.position()
        self.drag_at(at.x(), at.y())

    def mouseReleaseEvent(self, event):
        at = event.position()
        self.release_at(at.x(), at.y())

    def paintEvent(self, event):
        answer = self._asked()
        area = answer['plot']
        left, top = area['x'], area['y']
        right, bottom = left + area['width'], top + area['height']
        palette = self.palette()
        painter = QPainter(self)
        painter.fillRect(self.rect(), palette.color(QPalette.Base))
        painter.setPen(QPen(palette.color(QPalette.Mid), 1))
        for part in range(1, GRID):
            x = left + area['width'] * part / GRID
            y = top + area['height'] * part / GRID
            painter.drawLine(QPointF(x, top), QPointF(x, bottom))
            painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(palette.color(QPalette.Mid), 1, Qt.DashLine))
        painter.drawLine(QPointF(left, bottom), QPointF(right, top))
        painter.setPen(QPen(palette.color(QPalette.Link), 1))
        one, two = answer['point1'], answer['point2']
        painter.drawLine(QPointF(left, bottom), QPointF(one['x'], one['y']))
        painter.drawLine(QPointF(two['x'], two['y']), QPointF(right, top))
        points = [QPointF(part['x'], part['y']) for part in answer['points']]
        if len(points) > 1:
            painter.setPen(QPen(palette.color(QPalette.Highlight), 2))
            painter.drawPolyline(points)
        painter.setPen(QPen(palette.color(QPalette.WindowText), 1))
        painter.setBrush(palette.color(QPalette.Link))
        for part in (one, two):
            painter.drawEllipse(QPointF(part['x'], part['y']), DOT, DOT)
        if self._hovered:
            held = one if self._hovered == 1 else two
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(held['x'], held['y']), RING, RING)
        painter.end()


class LengthBox(QSpinBox):
    """A steps cell where a return means leaving the cell: leaving is what confirms it, so this is the one place a
    steps cell is written, and the dialog above never sees the key."""

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()
            self.clearFocus()
            return
        super().keyPressEvent(event)


class PhysicsConfigDialog(QDialog):
    """The four cells of this edit data's pre-roll and this run's reading. It keeps no value of its own: every change
    is one operator call, and closing it leaves nothing behind."""

    def __init__(self, reading, configuration, diagnostics, parent=None):
        super().__init__(parent)
        self._reading = reading or {}
        self._configuration = configuration or {}
        self._diagnostics = diagnostics or {}
        self._filling = False
        self.setWindowTitle(a_sentence('caption'))
        self.resize(560, 760)
        page = QVBoxLayout(self)
        self._source = QLabel()
        page.addWidget(self._source)
        page.addWidget(self._cells_page())
        page.addWidget(self._curve_page())
        page.addWidget(self._reading_page())
        self._reason = QLabel()
        self._reason.setWordWrap(True)
        self._reason.setMinimumHeight(20)
        page.addWidget(self._reason)
        page.addLayout(self._the_buttons())
        self._seed.currentIndexChanged.connect(lambda _index: self._commit())
        self._blend.editingFinished.connect(lambda: self._commit())
        self._hold.editingFinished.connect(lambda: self._commit())
        self._fill()

    def _cells_page(self):
        group = QGroupBox(a_sentence('cells'))
        rows = QGridLayout(group)
        self._seed = QComboBox(group)
        for name in SEEDS:
            self._seed.addItem(a_sentence('seed.' + name), name)
        rows.addWidget(QLabel(a_sentence('seed'), group), 0, 0)
        rows.addWidget(self._seed, 0, 1)
        self._blend = self._a_length(group, rows, 1, 'blend-steps')
        self._hold = self._a_length(group, rows, 2, 'hold-steps')
        rows.setColumnStretch(1, 1)
        return group

    def _a_length(self, group, rows, row, key):
        rows.addWidget(QLabel(a_sentence(key), group), row, 0)
        box = LengthBox(group)
        box.setRange(0, STEPS_MOST)
        rows.addWidget(box, row, 1)
        return box

    def _curve_page(self):
        group = QGroupBox(a_sentence('curve'))
        column = QVBoxLayout(group)
        self._curve = CurvePage(self._configuration.get('preroll_curve'), self, group)
        column.addWidget(self._curve, 0, Qt.AlignHCenter)
        self._numbers = QLabel(group)
        column.addWidget(self._numbers)
        return group

    def _reading_page(self):
        group = QGroupBox(a_sentence('reading'))
        column = QVBoxLayout(group)
        self._readout = QListWidget(group)
        self._readout.setSelectionMode(QListWidget.NoSelection)
        self._readout.setMinimumHeight(110)
        column.addWidget(self._readout)
        return group

    def _the_buttons(self):
        row = QGridLayout()
        self._reset = QPushButton(a_sentence('reset'))
        self._reset.setAutoDefault(False)
        self._reset.clicked.connect(lambda: self._commit(RESET))
        row.addWidget(self._reset, 0, 0)
        closing = QDialogButtonBox(QDialogButtonBox.Close)
        shutting = closing.button(QDialogButtonBox.Close)
        shutting.setText(a_sentence('close'))
        shutting.setAutoDefault(False)
        closing.rejected.connect(self.reject)
        row.addWidget(closing, 0, 1)
        row.setColumnStretch(0, 1)
        return row

    def _fill(self):
        self._filling = True
        self._seed.setCurrentIndex(max(0, self._seed.findData(self._configuration.get('preroll_seed'))))
        self._blend.setValue(int(self._configuration.get('preroll_blend_steps') or 0))
        self._hold.setValue(int(self._configuration.get('preroll_hold_steps') or 0))
        self._curve.set_curve(self._configuration.get('preroll_curve'))
        self._numbers.setText(', '.join(str(one) for one in self._curve.curve()))
        source = self._configuration.get('preroll_source') or PROFILE
        self._source.setText(a_sentence('source', (a_sentence('source.' + source),)))
        self._readout.clear()
        for key, cells in readout(self._reading, self._diagnostics):
            self._readout.addItem(a_sentence(key, cells))
        self._reset.setEnabled(plan(self._configuration, self._draft(), RESET)[0] is not None)
        self._filling = False

    def _draft(self):
        return {'seed': self._seed.currentData(), 'blend_steps': self._blend.value(),
                'hold_steps': self._hold.value(), 'curve': self._curve.curve()}

    def _commit(self, action=WRITE):
        if self._filling:
            return False
        call, problem = plan(self._configuration, self._draft(), action)
        self._reason.setText('' if problem is None else a_sentence(*problem))
        if call is None:
            return False
        getattr(mmdm.ops, call[0])(**call[1])
        if action not in (HOLD, DROP):
            self._read_the_session_again()
        return True

    def _read_the_session_again(self):
        self._reading = mmdm.ops.state()
        self._configuration = mmdm.ops.config()
        _beat_the_picture()
        self._diagnostics = mmdm.ops._world_diagnostics()
        self._fill()

    def held(self):
        self._commit(HOLD)
        _beat_the_picture()

    def dropped(self):
        self._commit(DROP)

    def landed(self):
        if not self._commit(WRITE):
            self._fill()
        self._commit(DROP)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self._curve.cancel():
            event.accept()
            return
        super().keyPressEvent(event)

    def done(self, result):
        self._curve.cancel()
        super().done(result)


def open_box():
    """The physics configuration box this process has up, if it has one: a second one is never made."""
    application = QApplication.instance()
    if application is None:
        return None
    for widget in application.topLevelWidgets():
        if isinstance(widget, PhysicsConfigDialog) and widget.isVisible():
            return widget
    return None


def ask():
    """Whether a person opened the box; every change it took was one operator call of its own."""
    if open_box() is not None:
        print('nothing was changed: a physics configuration box is already open')
        return False
    if window._nobody_can_answer('physics configuration'):
        return False
    reading = mmdm.ops.state()
    configuration = mmdm.ops.config()
    _beat_the_picture()
    diagnostics = mmdm.ops._world_diagnostics()
    dialog = PhysicsConfigDialog(reading, configuration, diagnostics)
    window._stand_over_the_main_window(dialog)
    dialog.exec()
    return True
