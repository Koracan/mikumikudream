#include "gui/toasts.h"

#include <QtCore/QTimer>
#include <QtCore/QVariantMap>
#include <QtQuick/QQuickItem>

#include <algorithm>

namespace mmdm {
namespace gui {
namespace {

//   Where a row stands: the left and the bottom edge of the place the rows are drawn in, one row's height, and the
//   space between two rows. One row is one line, so the height is a number and not a measurement.
constexpr double kInset = 16.0;
constexpr double kRowWidth = 420.0;
constexpr double kRowHeight = 34.0;
constexpr double kGap = 6.0;
//   Long enough for a person to catch a row arriving and read it, short enough for a judgement to wait it out.
constexpr int kFadeMilliseconds = 160;

const char *const kInfo = "info";
const char *const kFailure = "failure";

}

const char *toast_kind_name(ToastKind kind) { return kind == ToastKind::Failure ? kFailure : kInfo; }

ToastKind toast_kind_named(const std::string &name) { return name == kFailure ? ToastKind::Failure : ToastKind::Info; }

ToastStack::ToastStack(QObject *parent) : QObject(parent) {}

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

double ToastStack::y_above_the_bottom_edge(const QRectF &box, int above_the_bottom) const {
    return box.bottom() - kInset - (above_the_bottom + 1) * kRowHeight - above_the_bottom * kGap;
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

int ToastStack::rows_below(std::size_t at) const {
    int below = 0;
    for (std::size_t one = at + 1; one < rows_.size(); ++one)
        below += rows_[one].leaving ? 0 : 1;
    return below;
}

QVariantList ToastStack::listed(bool for_the_scene) const {
    const QRectF box = frame();
    const double width = std::min(kRowWidth, std::max(0.0, box.width() - 2 * kInset));
    const int live = live_rows();
    QVariantList list;
    //   The newest row sits on the bottom edge and every row before it is one place higher, so a new row pushes the
    //   ones already there up instead of the whole stack jumping somewhere else.
    int above_the_bottom = live - 1;
    for (const Row &row : rows_) {
        if (row.leaving && !for_the_scene)
            continue;
        const double x = box.left() + kInset;
        const double y = row.leaving ? row.y : y_above_the_bottom_edge(box, above_the_bottom);
        QVariantMap one;
        one.insert("id", row.id);
        one.insert("text", QString::fromStdString(row.text));
        one.insert("kind", QString::fromUtf8(toast_kind_name(row.kind)));
        one.insert("x", x);
        one.insert("y", y);
        one.insert("width", width);
        one.insert("height", kRowHeight);
        if (for_the_scene) {
            //   The scene draws inside the layer, so it is handed the same place in the layer's own coordinates: the two
            //   spellings are one calculation, and no item of the scene maps a coordinate a second time.
            one.insert("layerX", x - box.left());
            one.insert("layerY", y - box.top());
            one.insert("leaving", row.leaving);
        }
        if (!row.leaving)
            --above_the_bottom;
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
    row.y = y_above_the_bottom_edge(frame(), rows_below(static_cast<std::size_t>(at)));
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
