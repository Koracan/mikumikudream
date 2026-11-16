#include "gui_next/structure_view.h"

#include <algorithm>

namespace mmdm {
namespace gui {

StructureView::StructureView(QObject *parent) : QObject(parent) {}

void StructureView::set_row_clicked(std::function<void(const std::string &, values::SelectMode)> callback) {
    row_clicked_ = std::move(callback);
}

void StructureView::set_the_row_menu(std::function<std::vector<RowMenuItem>(const std::string &)> items,
                                     std::function<std::string(const std::string &, const std::string &)> run) {
    items_of_ = std::move(items);
    run_item_ = std::move(run);
}

void StructureView::show_rows(const values::RowModel &rows, const std::vector<std::string> &marked,
                              const std::string &the_main) {
    std::vector<std::string> identities;
    identities.reserve(rows.rows.size());
    for (const values::Row &row : rows.rows)
        identities.push_back(row.identity.text());
    const bool the_same_rows = identities == identities_;
    if (!the_same_rows)
        ++rebuilds_;
    identities_ = std::move(identities);
    roots_ = rows.roots;
    marked_ = marked;
    the_main_ = the_main;
    if (current_.empty() || std::find(identities_.begin(), identities_.end(), current_) == identities_.end())
        current_ = the_main_;
    emit changed();
}

void StructureView::retranslate() { emit changed(); }

SelectionPaint StructureView::paint_of(const std::string &identity) const {
    if (std::find(marked_.begin(), marked_.end(), identity) == marked_.end())
        return SelectionPaint::None;
    return identity == the_main_ ? SelectionPaint::Main : SelectionPaint::Member;
}

int StructureView::set_columns(int object, int kind, int keys) {
    const auto take = [](int value) { return std::clamp(value, kMinColumnWidth, kMaxColumnWidth); };
    const Columns next{take(object), take(kind), take(keys)};
    const int moved = (next.object != columns_.object ? 1 : 0) + (next.kind != columns_.kind ? 1 : 0) +
                      (next.keys != columns_.keys ? 1 : 0);
    columns_ = next;
    if (moved != 0)
        emit changed();
    return moved;
}

int StructureView::visible_rows() const { return static_cast<int>(identities_.size()); }

std::vector<std::string> StructureView::folded_rows() const { return folded_; }

bool StructureView::press_the_indicator(const std::string &identity) {
    ++indicator_presses_;
    const auto found = std::find(folded_.begin(), folded_.end(), identity);
    if (found == folded_.end())
        folded_.push_back(identity);
    else
        folded_.erase(found);
    ++indicator_toggles_;
    emit changed();
    return true;
}

bool StructureView::the_row_is_a_group(const std::string &identity) const { return false; }

const char *StructureView::a_click_gesture_name(ClickGesture gesture) {
    switch (gesture) {
    case ClickGesture::Replace:
        return "replace";
    case ClickGesture::Add:
        return "add";
    case ClickGesture::Remove:
        return "remove";
    case ClickGesture::Extend:
        return "extend";
    }
    return "replace";
}

bool StructureView::a_click_gesture_named(const std::string &name, ClickGesture *out) {
    for (const ClickGesture one :
         {ClickGesture::Replace, ClickGesture::Add, ClickGesture::Remove, ClickGesture::Extend}) {
        if (name != a_click_gesture_name(one))
            continue;
        if (out != nullptr)
            *out = one;
        return true;
    }
    return false;
}

std::vector<std::pair<std::string, values::SelectMode>>
StructureView::the_rows_this_click_names(const std::string &identity, ClickGesture gesture) const {
    values::SelectMode mode = values::SelectMode::Replace;
    if (gesture == ClickGesture::Add)
        mode = values::SelectMode::Add;
    else if (gesture == ClickGesture::Remove)
        mode = values::SelectMode::Remove;
    std::vector<std::pair<std::string, values::SelectMode>> named;
    if (!identity.empty())
        named.emplace_back(identity, mode);
    return named;
}

void StructureView::click_the_row(const std::string &identity, ClickGesture gesture) {
    set_the_current_row(identity);
    if (the_row_is_a_group(identity)) {
        press_the_indicator(identity);
        return;
    }
    notify_the_click(identity, gesture);
}

void StructureView::notify_the_click(const std::string &identity, ClickGesture gesture) {
    const std::vector<std::pair<std::string, values::SelectMode>> named = the_rows_this_click_names(identity, gesture);
    for (const auto &one : named) {
        if (row_clicked_)
            row_clicked_(one.first, one.second);
    }
}

void StructureView::set_the_current_row(const std::string &identity) {
    if (current_ == identity)
        return;
    current_ = identity;
    emit changed();
}

RowMenu StructureView::open_the_menu(const std::string &identity, int item) {
    RowMenu answer;
    answer.identity = identity;
    answer.found = std::find(identities_.begin(), identities_.end(), identity) != identities_.end();
    if (!answer.found || items_of_ == nullptr)
        return answer;
    answer.items = items_of_(identity);
    answer.opened = !answer.items.empty();
    if (!answer.opened || item < 0 || item >= static_cast<int>(answer.items.size()))
        return answer;
    answer.chosen = item;
    if (run_item_ != nullptr)
        answer.landed = run_item_(answer.items[static_cast<std::size_t>(item)].name, identity);
    return answer;
}

StructureView::LiveReading StructureView::live_reading() const {
    LiveReading live;
    live.rows = static_cast<int>(identities_.size());
    live.visible_rows = visible_rows();
    live.identities = identities_;
    live.folded = folded_;
    live.has_current = !current_.empty();
    live.current = current_;
    live.marked = marked_;
    live.main_identity = the_main_;
    live.main_rows = the_main_.empty() ? 0 : 1;
    live.painted_rows = identities_.size();
    live.painted_identities = identities_;
    for (const std::string &one : identities_) {
        PaintedRow painted;
        painted.identity = one;
        painted.paint = paint_of(one);
        painted.bold = painted.paint == SelectionPaint::Main;
        live.paints.push_back(std::move(painted));
        if (painted.paint != SelectionPaint::None)
            ++live.main_rows;
    }
    live.indentation = kIndentation;
    live.indicator_presses = indicator_presses_;
    live.indicator_toggles = indicator_toggles_;
    live.delete_keys_ignored = delete_keys_ignored_;
    live.rebuilds = rebuilds_;
    live.columns = columns_;
    live.columns_total = columns_.object + columns_.kind + columns_.keys;
    live.missing.assign({"painted row geometry", "panel width"});
    return live;
}

}
}
