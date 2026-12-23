#include "gui/variant_sink.h"

#include <utility>

namespace mmdm {
namespace gui {

void QtVariantSink::put(QVariant value) {
    if (failed_)
        return;
    if (frames_.empty()) {
        if (root_set_) {
            failed_ = true;
            return;
        }
        root_ = std::move(value);
        root_set_ = true;
        return;
    }
    Frame &top = frames_.back();
    if (top.array) {
        top.list.append(value);
        return;
    }
    if (!top.has_pending_key) {
        failed_ = true;
        return;
    }
    top.object.insert(top.pending_key, value);
    top.pending_key.clear();
    top.has_pending_key = false;
}

QVariant QtVariantSink::take() {
    while (!failed_ && !frames_.empty()) {
        Frame done = std::move(frames_.back());
        frames_.pop_back();
        put(done.array ? QVariant(done.list) : QVariant(done.object));
    }
    frames_.clear();
    if (failed_) {
        root_ = QVariant();
        root_set_ = false;
        return QVariant();
    }
    if (!root_set_)
        return QVariant();
    root_set_ = false;
    QVariant out = std::move(root_);
    root_ = QVariant();
    return out;
}

void QtVariantSink::key(std::string_view name) {
    note_written();
    if (failed_)
        return;
    if (frames_.empty()) {
        if (root_set_) {
            failed_ = true;
            return;
        }
        frames_.push_back(Frame{});
    }
    Frame &top = frames_.back();
    if (top.array) {
        failed_ = true;
        return;
    }
    top.pending_key = QString::fromUtf8(name.data(), static_cast<qsizetype>(name.size()));
    top.has_pending_key = true;
}

void QtVariantSink::text(std::string_view value) {
    note_written();
    if (failed_)
        return;
    put(QVariant(QString::fromUtf8(value.data(), static_cast<qsizetype>(value.size()))));
}

void QtVariantSink::integer(long long value) {
    note_written();
    if (failed_)
        return;
    put(QVariant::fromValue(static_cast<qlonglong>(value)));
}

void QtVariantSink::number(double value) {
    note_written();
    if (failed_)
        return;
    put(QVariant(value));
}

void QtVariantSink::truth(bool value) {
    note_written();
    if (failed_)
        return;
    put(QVariant(value));
}

void QtVariantSink::null() {
    note_written();
    if (failed_)
        return;
    put(QVariant());
}

void QtVariantSink::begin_object() {
    note_written();
    if (failed_)
        return;
    frames_.push_back(Frame{});
}

void QtVariantSink::begin_array() {
    note_written();
    if (failed_)
        return;
    Frame frame;
    frame.array = true;
    frames_.push_back(std::move(frame));
}

void QtVariantSink::end_object() { close(false); }

void QtVariantSink::end_array() { close(true); }

void QtVariantSink::close(bool array) {
    if (failed_ || frames_.empty())
        return;
    if (frames_.back().array != array) {
        failed_ = true;
        return;
    }
    Frame done = std::move(frames_.back());
    frames_.pop_back();
    put(done.array ? QVariant(done.list) : QVariant(done.object));
}

}
}
