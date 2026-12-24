#include "gui/toasts.h"

#include "gui/language.h"

#include <QtCore/QTimer>
#include <QtCore/QVariantMap>
#include <QtGui/QFontMetricsF>
#include <QtGui/QGuiApplication>
#include <QtQuick/QQuickItem>

#include <algorithm>

namespace mmdm {
namespace gui {
namespace {

//   Where a row stands: the left and the bottom edge of the place the rows are drawn in, one line's height, the space
//   between two rows, and the room a row's text keeps from its own edge.
constexpr double kInset = 16.0;
constexpr double kRowWidth = 420.0;
constexpr double kRowHeight = 34.0;
constexpr double kGap = 6.0;
constexpr double kTextInset = 10.0;
constexpr double kTextPadding = 8.0;
constexpr double kKindGap = 6.0;
constexpr double kKeySize = 12.0;
constexpr double kKeyInset = 10.0;
constexpr double kKeyGap = 6.0;
//   Long enough for a person to catch a row arriving and read it, short enough for a judgement to wait it out.
constexpr int kFadeMilliseconds = 160;

const char *const kInfo = "info";
const char *const kFailure = "failure";
const char *const kKindInfoKey = "toast.kind.info";
const char *const kKindFailureKey = "toast.kind.failure";

//   One point below the sentence's font, or one pixel when the font is told in pixels: the kind is a small word, not a
//   second sentence, and it is measured with exactly the font the scene draws it with.
QFont one_size_below(const QFont &font) {
    QFont small = font;
    if (font.pointSizeF() > 1.0)
        small.setPointSizeF(font.pointSizeF() - 1.0);
    else if (font.pixelSize() > 1)
        small.setPixelSize(font.pixelSize() - 1);
    return small;
}

}

const char *toast_kind_name(ToastKind kind) { return kind == ToastKind::Failure ? kFailure : kInfo; }

ToastKind toast_kind_named(const std::string &name) { return name == kFailure ? ToastKind::Failure : ToastKind::Info; }

ToastStack::ToastStack(QObject *parent)
    : QObject(parent), font_(QGuiApplication::font()), kind_font_(one_size_below(font_)) {}

//   The rows carry a word the catalog owns, so a language switch is answered by laying the same rows out again: the word
//   and the room the sentence gets are both read at that moment.
void ToastStack::retranslate() { emit items_changed(); }

void ToastStack::settle_on(QQuickItem *layer) {
    if (layer_ == layer)
        return;
    layer_ = layer;
    if (layer_ != nullptr) {
        connect(layer_, &QQuickItem::widthChanged, this, &ToastStack::items_changed);
        connect(layer_, &QQuickItem::heightChanged, this, &ToastStack::items_changed);
    }
    emit items_changed();
}

//   The rows are drawn in the scene's own coordinates, so the place they stand in is read in those same coordinates:
//   a script compares the numbers below with the size the window reports, never with a second layout of the window's.
QRectF ToastStack::frame() const {
    if (layer_ == nullptr)
        return QRectF();
    return QRectF(layer_->mapToScene(QPointF(0.0, 0.0)), layer_->size());
}

double ToastStack::width_of(const Row &row) const {
    const QRectF box = frame();
    const double room = std::max(0.0, box.width() - 2 * kInset);
    if (!row.expanded)
        return std::min(kRowWidth, room);
    return std::min(box.width() / 2.0, room);
}

//   A collapsed row is one line high; an expanded one is as tall as its words need at the width it was given.
double ToastStack::height_of(const Row &row) const {
    if (!row.expanded)
        return kRowHeight;
    const QFontMetricsF metrics(font_);
    const double room =
        std::max(0.0, width_of(row) - 2 * kTextInset - kind_width_of(row) - kKindGap - kKeySize - kKeyGap);
    const QRectF box =
        metrics.boundingRect(QRectF(0.0, 0.0, room, 0.0), Qt::TextWrapAnywhere, QString::fromStdString(row.text));
    return std::max(kRowHeight, box.height() + 2 * kTextPadding);
}

//   The sentence is the only part that is ever cut: the kind's word always stands whole at the row's head, and what is
//   left of the row is what the sentence is measured against.
bool ToastStack::elided(const Row &row) const {
    if (row.expanded)
        return false;
    const QFontMetricsF metrics(font_);
    const double room = std::max(0.0, width_of(row) - 2 * kTextInset - kind_width_of(row) - kKindGap);
    return metrics.horizontalAdvance(QString::fromStdString(row.text)) > room;
}

QString ToastStack::kind_word(ToastKind kind) const {
    return mmdm::gui::tr(kind == ToastKind::Failure ? kKindFailureKey : kKindInfoKey);
}

double ToastStack::kind_width_of(const Row &row) const {
    return QFontMetricsF(kind_font_).horizontalAdvance(kind_word(row.kind));
}

double ToastStack::place_of(std::size_t at) const {
    const QRectF box = frame();
    double bottom = box.bottom() - kInset;
    for (std::size_t one = rows_.size(); one-- > 0;) {
        const Row &row = rows_[one];
        if (row.leaving)
            continue;
        const double y = bottom - height_of(row);
        if (one == at)
            return y;
        bottom = y - kGap;
    }
    return bottom;
}

int ToastStack::index_of(int id) const {
    for (std::size_t at = 0; at < rows_.size(); ++at) {
        if (rows_[at].id == id)
            return static_cast<int>(at);
    }
    return -1;
}

int ToastStack::live_rows() const {
    int live = 0;
    for (const Row &row : rows_)
        live += row.leaving ? 0 : 1;
    return live;
}

QVariantList ToastStack::listed(bool for_the_scene) const {
    const QRectF box = frame();
    std::vector<double> places(rows_.size(), 0.0);
    std::vector<double> heights(rows_.size(), kRowHeight);
    //   The newest row sits on the bottom edge and every row before it stands on the one after it, so a taller row
    //   pushes the ones above it up instead of covering them.
    double bottom = box.bottom() - kInset;
    for (std::size_t at = rows_.size(); at-- > 0;) {
        const Row &row = rows_[at];
        if (row.leaving) {
            places[at] = row.y;
            heights[at] = row.height > 0.0 ? row.height : kRowHeight;
            continue;
        }
        heights[at] = height_of(row);
        places[at] = bottom - heights[at];
        bottom = places[at] - kGap;
    }
    QVariantList list;
    for (std::size_t at = 0; at < rows_.size(); ++at) {
        const Row &row = rows_[at];
        if (row.leaving && !for_the_scene)
            continue;
        const double x = box.left() + kInset;
        const double width = width_of(row);
        const bool shown_expanded = !row.leaving && row.expanded;
        const bool shown_elided = !row.leaving && elided(row);
        const bool keyed = shown_elided || shown_expanded;
        QVariantMap one;
        one.insert("id", row.id);
        one.insert("text", QString::fromStdString(row.text));
        one.insert("kind", QString::fromUtf8(toast_kind_name(row.kind)));
        one.insert("x", x);
        one.insert("y", places[at]);
        one.insert("width", width);
        one.insert("height", heights[at]);
        one.insert("elided", shown_elided);
        one.insert("expanded", shown_expanded);
        if (keyed) {
            const double key_x = x + width - kKeyInset - kKeySize;
            const double key_y = places[at] + (std::min(heights[at], kRowHeight) - kKeySize) / 2.0;
            QVariantMap key;
            key.insert("x", key_x);
            key.insert("y", key_y);
            key.insert("width", kKeySize);
            key.insert("height", kKeySize);
            one.insert("expand", key);
            if (for_the_scene) {
                //   The scene draws the key inside the row item, so the same corner is handed over once more relative to
                //   the row.
                one.insert("keyX", key_x - x);
                one.insert("keyY", key_y - places[at]);
            }
        }
        if (for_the_scene) {
            //   The scene draws inside the layer, so it is handed the same place in the layer's own coordinates: the two
            //   spellings are one calculation, and no item of the scene maps a coordinate a second time.
            one.insert("layerX", x - box.left());
            one.insert("layerY", places[at] - box.top());
            one.insert("leaving", row.leaving);
            one.insert("keyed", keyed);
            one.insert("keyWidth", kKeySize);
            one.insert("keyHeight", kKeySize);
            if (!keyed) {
                one.insert("keyX", 0.0);
                one.insert("keyY", 0.0);
            }
            //   The row is two words side by side: the kind stands whole at the head and the sentence takes the rest. The
            //   word is measured with the font the scene draws it with, so the room handed to the sentence here is the
            //   room the row was elided against.
            const QFontMetricsF kind_metrics(kind_font_);
            const QFontMetricsF body_metrics(font_);
            const double kind_line = kind_metrics.height();
            const double kind_width = kind_metrics.horizontalAdvance(kind_word(row.kind));
            const double line = std::min(heights[at], kRowHeight);
            //   An open row keeps the word on its first line; a closed one centres it on the single line it is.
            const double kind_y =
                shown_expanded ? kTextPadding + (body_metrics.height() - kind_line) / 2.0 : (line - kind_line) / 2.0;
            one.insert("kindText", kind_word(row.kind));
            one.insert("kindX", kTextInset);
            one.insert("kindY", kind_y);
            one.insert("kindWidth", kind_width);
            one.insert("kindHeight", kind_line);
            one.insert("textX", kTextInset + kind_width + kKindGap);
            one.insert("textRight", kTextInset + (keyed ? kKeySize + kKeyGap : 0.0));
            one.insert("textPad", kTextPadding);
        }
        list.append(one);
    }
    return list;
}

QVariantList ToastStack::items() const { return listed(true); }

QVariantList ToastStack::reading() const { return listed(false); }

//   A sentence the window already has, on the screen or still waiting, is not a second sentence: the caller is handed
//   the number of the one that is there, which is also the number it would hand back to dismiss.
int ToastStack::raise(const std::string &text, ToastKind kind) {
    if (text.empty())
        return 0;
    for (const Row &row : rows_) {
        if (!row.leaving && row.kind == kind && row.text == text)
            return row.id;
    }
    for (const Row &row : waiting_) {
        if (row.kind == kind && row.text == text)
            return row.id;
    }
    Row row;
    row.id = ++last_id_;
    row.text = text;
    row.kind = kind;
    emit toast_raised(QString::fromStdString(text), kind == ToastKind::Failure);
    if (live_rows() < kOnScreen) {
        rows_.push_back(row);
        if (kind == ToastKind::Info)
            arm_clock(row.id);
        emit items_changed();
    } else {
        waiting_.push_back(row);
    }
    return row.id;
}

void ToastStack::arm_clock(int id) {
    stop_clock(id);
    QTimer *clock = new QTimer(this);
    clock->setSingleShot(true);
    connect(clock, &QTimer::timeout, this, [this, id] { dismiss(id); });
    clock->start(kInfoMilliseconds);
    clocks_.insert(id, clock);
}

void ToastStack::stop_clock(int id) {
    if (QTimer *clock = clocks_.take(id)) {
        clock->stop();
        clock->deleteLater();
    }
}

//   A place is freed the same way whether a person closed the row or its clock ran out, so the head of the queue takes
//   it there and then: it arrives as any new row does, and the rows around it are laid out again on the next reading.
void ToastStack::fill_a_slot() {
    if (waiting_.empty() || live_rows() >= kOnScreen)
        return;
    const Row row = waiting_.front();
    waiting_.pop_front();
    rows_.push_back(row);
    if (row.kind == ToastKind::Info)
        arm_clock(row.id);
}

//   Only one row is open at a time, and an open informational row does not run down: its clock starts again when it is
//   put back to one line, so the four seconds are counted from the moment the person is done reading.
void ToastStack::toggle_expanded(int id) {
    const int at = index_of(id);
    if (at < 0)
        return;
    Row &row = rows_[static_cast<std::size_t>(at)];
    if (row.leaving)
        return;
    if (!row.expanded && !elided(row))
        return;
    const bool open = !row.expanded;
    for (Row &one : rows_) {
        if (one.id == id || !one.expanded || one.leaving)
            continue;
        one.expanded = false;
        if (one.kind == ToastKind::Info)
            arm_clock(one.id);
    }
    row.expanded = open;
    if (row.kind == ToastKind::Info) {
        if (open)
            stop_clock(id);
        else
            arm_clock(id);
    }
    emit items_changed();
}

void ToastStack::dismiss(int id) {
    for (auto at = waiting_.begin(); at != waiting_.end(); ++at) {
        if (at->id == id) {
            waiting_.erase(at);
            return;
        }
    }
    const int at = index_of(id);
    if (at < 0)
        return;
    Row &row = rows_[static_cast<std::size_t>(at)];
    if (row.leaving)
        return;
    row.y = place_of(static_cast<std::size_t>(at));
    row.height = height_of(row);
    row.leaving = true;
    stop_clock(id);
    fill_a_slot();
    emit items_changed();
    //   The row stays one fade long so the scene can draw it going away; the reading a script gets never lists it again.
    QTimer::singleShot(kFadeMilliseconds, this, [this, id] { forget(id); });
}

void ToastStack::forget(int id) {
    const int at = index_of(id);
    if (at < 0 || !rows_[static_cast<std::size_t>(at)].leaving)
        return;
    rows_.erase(rows_.begin() + at);
    emit items_changed();
}

}
}
#include "moc_toasts.cpp"
