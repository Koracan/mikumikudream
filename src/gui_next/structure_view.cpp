#include "gui_next/structure_view.h"

#include "gui_next/language.h"

#include <QtGui/QFont>
#include <QtGui/QFontMetrics>
#include <QtGui/QGuiApplication>
#include <QtQuick/QQuickItem>

#include <algorithm>
#include <cstddef>

namespace mmdm {
namespace gui {
namespace {

//   The text a row draws inside its own column: the column's right edge minus the space the row already spent on its
//   levels and on the three pixels between the symbol and the name. A name wider than this is elided, and the reading
//   says so by the metric alone.
int the_text_width_of(int level, int name_advance, int object_column) {
    const int left = (level + 1) * StructureView::kIndentation + 3;
    const int room = std::max(0, object_column - left - 3);
    return std::min(room, name_advance);
}

}

RowMenuModel::RowMenuModel(QObject *parent) : QAbstractListModel(parent) {}

int RowMenuModel::rowCount(const QModelIndex &parent) const {
    return parent.isValid() ? 0 : static_cast<int>(items_.size());
}

QVariant RowMenuModel::data(const QModelIndex &index, int role) const {
    if (!index.isValid() || index.row() < 0 || index.row() >= static_cast<int>(items_.size()))
        return QVariant();
    const RowMenuItem &item = items_[static_cast<std::size_t>(index.row())];
    switch (role) {
    case NameRole:
        return QString::fromStdString(item.name);
    case LabelRole:
        return QString::fromStdString(item.label);
    case EnabledRole:
        return item.enabled;
    case CheckableRole:
        return item.checkable;
    case CheckedRole:
        return item.checked;
    default:
        return QVariant();
    }
}

QHash<int, QByteArray> RowMenuModel::roleNames() const {
    return {{NameRole, "name"},
            {LabelRole, "label"},
            {EnabledRole, "enabled"},
            {CheckableRole, "checkable"},
            {CheckedRole, "checked"}};
}

void RowMenuModel::show(const std::vector<RowMenuItem> &items) {
    beginResetModel();
    items_ = items;
    endResetModel();
}

StructureRowsFilter::StructureRowsFilter(QObject *parent) : QSortFilterProxyModel(parent) {
    setDynamicSortFilter(false);
}

void StructureRowsFilter::refilter() {
    rebuild_the_parents();
    beginFilterChange();
    endFilterChange(QSortFilterProxyModel::Direction::Rows);
}

void StructureRowsFilter::rebuild_the_parents() const {
    const QAbstractItemModel *source = sourceModel();
    parents_.clear();
    if (source == nullptr)
        return;
    const int count = source->rowCount();
    parents_.assign(static_cast<std::size_t>(count), -1);
    std::vector<int> last_at_level;
    for (int row = 0; row < count; ++row) {
        const int level = source->index(row, 0).data(RowsModel::IndentRole).toInt();
        if (level > 0 && static_cast<int>(last_at_level.size()) >= level)
            parents_[static_cast<std::size_t>(row)] = last_at_level[static_cast<std::size_t>(level - 1)];
        if (level < 0)
            continue;
        if (static_cast<int>(last_at_level.size()) <= level)
            last_at_level.resize(static_cast<std::size_t>(level) + 1, -1);
        last_at_level[static_cast<std::size_t>(level)] = row;
    }
}

bool StructureRowsFilter::filterAcceptsRow(int row, const QModelIndex &parent) const {
    const QAbstractItemModel *source = sourceModel();
    if (source == nullptr || parent.isValid())
        return true;
    if (row < 0 || row >= source->rowCount())
        return true;
    if (parents_.size() != static_cast<std::size_t>(source->rowCount()))
        rebuild_the_parents();
    return row_is_visible(row);
}

bool StructureRowsFilter::row_is_visible(int row) const {
    const QAbstractItemModel *source = sourceModel();
    if (source == nullptr || row < 0)
        return true;
    if (parents_.size() != static_cast<std::size_t>(source->rowCount()))
        rebuild_the_parents();
    if (row >= static_cast<int>(parents_.size()))
        return true;
    int at = parents_[static_cast<std::size_t>(row)];
    while (at >= 0) {
        if (!source->index(at, 0).data(RowsModel::ExpandedRole).toBool())
            return false;
        at = at < static_cast<int>(parents_.size()) ? parents_[static_cast<std::size_t>(at)] : -1;
    }
    return true;
}

int StructureRowsFilter::visible_index_of(int row) const {
    if (!row_is_visible(row))
        return -1;
    int seen = 0;
    for (int at = 0; at < row; ++at) {
        if (row_is_visible(at))
            ++seen;
    }
    return seen;
}

StructureView::StructureView(QObject *parent) : QObject(parent) {
    filter_ = new StructureRowsFilter(this);
    menu_model_ = new RowMenuModel(this);
}

void StructureView::set_the_rows_model(QObject *model) {
    RowsModel *rows = qobject_cast<RowsModel *>(model);
    if (rows == rows_model_)
        return;
    if (rows_model_ != nullptr)
        QObject::disconnect(rows_model_, nullptr, this, nullptr);
    rows_model_ = rows;
    filter_->setSourceModel(rows_model_);
    if (rows_model_ != nullptr) {
        QObject::connect(rows_model_, &QAbstractItemModel::modelReset, this, [this] { filter_->refilter(); });
    }
    filter_->refilter();
}

QObject *StructureView::rows_model_object() { return filter_; }

QObject *StructureView::row_menu_object() { return menu_model_; }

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
    marked_ = marked;
    the_main_ = the_main;
    order_.clear();
    at_the_row_.clear();
    order_.reserve(rows.rows.size());
    for (const values::Row &row : rows.rows) {
        const std::string identity = row.identity.text();
        at_the_row_[identity] = static_cast<int>(order_.size());
        order_.push_back(identity);
    }
    set_the_current_row(the_main_);
    emit changed();
}

void StructureView::retranslate() {
    emit language_changed();
    emit changed();
}

int StructureView::the_row_of(const std::string &identity) const {
    const auto found = at_the_row_.find(identity);
    return found == at_the_row_.end() ? -1 : found->second;
}

bool StructureView::the_row_is_a_group(const std::string &identity) const {
    values::RowIdentity parsed;
    return values::parse_row_identity(identity, &parsed) && parsed.kind == values::RowKind::Group;
}

SelectionPaint StructureView::paint_of(const std::string &identity) const {
    if (identity.empty() || std::find(marked_.begin(), marked_.end(), identity) == marked_.end())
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
        emit columns_changed();
    return moved;
}

long long StructureView::rebuilds() const { return rows_model_ != nullptr ? rows_model_->rebuilds() : 0; }

int StructureView::rows() const {
    return rows_model_ != nullptr ? rows_model_->rows() : static_cast<int>(order_.size());
}

int StructureView::top_level_rows() const {
    if (rows_model_ == nullptr)
        return 0;
    int roots = 0;
    const int count = rows_model_->rows();
    for (int row = 0; row < count; ++row) {
        if (rows_model_->index(row, 0).data(RowsModel::IndentRole).toInt() == 0)
            ++roots;
    }
    return roots;
}

int StructureView::visible_rows() const { return filter_ != nullptr ? filter_->rowCount() : rows(); }

std::vector<std::string> StructureView::folded_rows() const {
    std::vector<std::string> out;
    if (rows_model_ == nullptr)
        return out;
    const int count = rows_model_->rows();
    for (int row = 0; row < count; ++row) {
        const QModelIndex at = rows_model_->index(row, 0);
        if (!at.data(RowsModel::HasChildrenRole).toBool() || at.data(RowsModel::ExpandedRole).toBool())
            continue;
        out.push_back(at.data(RowsModel::IdentityRole).toString().toStdString());
    }
    return out;
}

bool StructureView::press_the_indicator(const std::string &identity) {
    if (rows_model_ == nullptr)
        return false;
    const int row = the_row_of(identity);
    if (row < 0)
        return false;
    const QModelIndex at = rows_model_->index(row, 0);
    if (!at.data(RowsModel::HasChildrenRole).toBool())
        return false;
    ++indicator_presses_;
    const bool was = at.data(RowsModel::ExpandedRole).toBool();
    rows_model_->set_expanded(identity, !was);
    filter_->refilter();
    const bool now = rows_model_->index(row, 0).data(RowsModel::ExpandedRole).toBool();
    if (now != was)
        ++indicator_toggles_;
    emit changed();
    return true;
}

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

StructureView::ClickGesture StructureView::a_click_gesture_of(int modifiers) {
    if ((modifiers & Qt::ControlModifier) != 0)
        return ClickGesture::Add;
    if ((modifiers & Qt::ShiftModifier) != 0)
        return ClickGesture::Extend;
    return ClickGesture::Replace;
}

std::vector<std::string> StructureView::the_range_between(const std::string &anchor, const std::string &target) const {
    std::vector<std::string> out;
    int from = -1;
    int to = -1;
    for (std::size_t index = 0; index < order_.size(); ++index) {
        if (order_[index] == anchor)
            from = static_cast<int>(index);
        if (order_[index] == target)
            to = static_cast<int>(index);
    }
    if (from < 0 || to < 0)
        return out;
    const int first = from < to ? from : to;
    const int last = from < to ? to : from;
    for (int index = first + 1; index < last; ++index) {
        values::RowIdentity parsed;
        const std::string &identity = order_[static_cast<std::size_t>(index)];
        if (!values::parse_row_identity(identity, &parsed))
            continue;
        if (parsed.kind != values::RowKind::Bone && parsed.kind != values::RowKind::Ik)
            continue;
        out.push_back(identity);
    }
    return out;
}

std::vector<std::pair<std::string, values::SelectMode>>
StructureView::the_rows_this_click_names(const std::string &identity, ClickGesture gesture) const {
    std::vector<std::pair<std::string, values::SelectMode>> out;
    values::RowIdentity target;
    if (!values::parse_row_identity(identity, &target))
        return out;
    if (gesture == ClickGesture::Remove) {
        out.emplace_back(identity, values::SelectMode::Remove);
        return out;
    }
    if (gesture == ClickGesture::Add) {
        const bool marked = std::find(marked_.begin(), marked_.end(), identity) != marked_.end();
        out.emplace_back(identity, marked ? values::SelectMode::Remove : values::SelectMode::Add);
        return out;
    }
    values::RowIdentity anchor;
    const bool have_anchor = values::parse_row_identity(current_, &anchor);
    const bool a_bone = target.kind == values::RowKind::Bone || target.kind == values::RowKind::Ik;
    if (gesture == ClickGesture::Extend && a_bone && have_anchor && anchor.model == target.model) {
        for (const std::string &one : the_range_between(current_, identity))
            out.emplace_back(one, values::SelectMode::Add);
        out.emplace_back(identity, values::SelectMode::Add);
        return out;
    }
    out.emplace_back(identity, gesture == ClickGesture::Extend ? values::SelectMode::Add : values::SelectMode::Replace);
    return out;
}

void StructureView::notify_the_click(const std::string &identity, ClickGesture gesture) {
    if (!row_clicked_)
        return;
    for (const std::pair<std::string, values::SelectMode> &one : the_rows_this_click_names(identity, gesture))
        row_clicked_(one.first, one.second);
}

void StructureView::set_the_current_row(const std::string &identity) {
    if (current_ == identity)
        return;
    current_ = identity;
    emit changed();
    const int index = current_visible_index();
    if (index >= 0)
        emit the_current_row_moved(index);
}

void StructureView::click_the_row(const std::string &identity, ClickGesture gesture) {
    if (the_row_is_a_group(identity)) {
        press_the_indicator(identity);
        return;
    }
    const std::vector<std::pair<std::string, values::SelectMode>> rows = the_rows_this_click_names(identity, gesture);
    set_the_current_row(identity);
    if (!row_clicked_)
        return;
    for (const std::pair<std::string, values::SelectMode> &one : rows)
        row_clicked_(one.first, one.second);
}

void StructureView::row_pressed(const QString &identity, int modifiers) {
    if (list_ != nullptr)
        list_->forceActiveFocus(Qt::MouseFocusReason);
    click_the_row(identity.toStdString(), a_click_gesture_of(modifiers));
}

void StructureView::indicator_pressed(const QString &identity) { press_the_indicator(identity.toStdString()); }

void StructureView::delete_pressed() { ++delete_keys_ignored_; }

void StructureView::right_pressed() {
    if (rows_model_ == nullptr || filter_ == nullptr || current_.empty())
        return;
    const int row = the_row_of(current_);
    if (row < 0)
        return;
    const QModelIndex at = rows_model_->index(row, 0);
    if (!at.data(RowsModel::HasChildrenRole).toBool())
        return;
    if (!at.data(RowsModel::ExpandedRole).toBool()) {
        rows_model_->set_expanded(current_, true);
        filter_->refilter();
        emit changed();
        return;
    }
    const int here = filter_->visible_index_of(row);
    if (here < 0 || here + 1 >= filter_->rowCount())
        return;
    const QModelIndex child = filter_->index(here + 1, 0);
    if (child.data(RowsModel::IndentRole).toInt() <= at.data(RowsModel::IndentRole).toInt())
        return;
    const std::string identity = child.data(RowsModel::IdentityRole).toString().toStdString();
    if (identity.empty() || identity == current_)
        return;
    set_the_current_row(identity);
    if (!the_row_is_a_group(identity))
        notify_the_click(identity, ClickGesture::Replace);
}

void StructureView::left_pressed() {
    if (rows_model_ == nullptr || filter_ == nullptr || current_.empty())
        return;
    const int row = the_row_of(current_);
    if (row < 0)
        return;
    const QModelIndex at = rows_model_->index(row, 0);
    if (at.data(RowsModel::HasChildrenRole).toBool() && at.data(RowsModel::ExpandedRole).toBool()) {
        rows_model_->set_expanded(current_, false);
        filter_->refilter();
        emit changed();
        return;
    }
    const int level = at.data(RowsModel::IndentRole).toInt();
    const int here = filter_->visible_index_of(row);
    if (level <= 0 || here < 0)
        return;
    for (int above = here - 1; above >= 0; --above) {
        const QModelIndex parent = filter_->index(above, 0);
        if (parent.data(RowsModel::IndentRole).toInt() >= level)
            continue;
        const std::string identity = parent.data(RowsModel::IdentityRole).toString().toStdString();
        if (identity.empty() || identity == current_)
            return;
        set_the_current_row(identity);
        if (!the_row_is_a_group(identity))
            notify_the_click(identity, ClickGesture::Replace);
        return;
    }
}

int StructureView::current_visible_index() const {
    const int row = the_row_of(current_);
    return row >= 0 && filter_ != nullptr ? filter_->visible_index_of(row) : -1;
}

void StructureView::move_the_current_row(int delta) {
    if (filter_ == nullptr || filter_->rowCount() <= 0)
        return;
    const int count = filter_->rowCount();
    const int at = current_visible_index();
    const int next = at < 0 ? (delta > 0 ? 0 : count - 1) : std::clamp(at + delta, 0, count - 1);
    if (next == at)
        return;
    const std::string identity = filter_->index(next, 0).data(RowsModel::IdentityRole).toString().toStdString();
    if (identity.empty() || identity == current_)
        return;
    current_ = identity;
    emit changed();
    emit the_current_row_moved(next);
    if (!the_row_is_a_group(identity))
        notify_the_click(identity, ClickGesture::Replace);
}

void StructureView::note_the_list(QObject *item) { list_ = qobject_cast<QQuickItem *>(item); }

void StructureView::note_the_view(int panel_width, int content_x, int content_y) {
    panel_width_ = panel_width;
    content_x_ = content_x;
    content_y_ = content_y;
}

bool StructureView::open_the_row_menu(const QString &identity) {
    const std::string id = identity.toStdString();
    if (the_row_of(id) < 0 || !items_of_)
        return false;
    set_the_current_row(id);
    menu_identity_ = id;
    menu_model_->show(items_of_(id));
    return menu_model_->rowCount() > 0;
}

void StructureView::set_the_column_width(int which, int width) {
    Columns next = columns_;
    if (which == 0)
        next.object = width;
    else if (which == 1)
        next.kind = width;
    else if (which == 2)
        next.keys = width;
    else
        return;
    set_columns(next.object, next.kind, next.keys);
}

QString StructureView::choose_the_menu_item(int item) {
    if (!run_item_ || item < 0 || item >= static_cast<int>(menu_model_->items().size()))
        return QString();
    const RowMenuItem &one = menu_model_->items()[static_cast<std::size_t>(item)];
    if (!one.enabled)
        return QString();
    return QString::fromStdString(run_item_(one.name, menu_identity_));
}

RowMenu StructureView::open_the_menu(const std::string &identity, int item) {
    RowMenu answer;
    answer.identity = identity;
    answer.found = the_row_of(identity) >= 0;
    if (!answer.found || !items_of_)
        return answer;
    set_the_current_row(identity);
    menu_identity_ = identity;
    answer.items = items_of_(identity);
    menu_model_->show(answer.items);
    answer.opened = !answer.items.empty();
    if (!answer.opened || item < 0 || item >= static_cast<int>(answer.items.size()))
        return answer;
    if (!answer.items[static_cast<std::size_t>(item)].enabled)
        return answer;
    answer.chosen = item;
    if (run_item_)
        answer.landed = run_item_(answer.items[static_cast<std::size_t>(item)].name, identity);
    return answer;
}

StructureView::LiveReading StructureView::live_reading() const {
    LiveReading out;
    if (rows_model_ == nullptr) {
        out.missing = {"rows",    "identities", "folded",  "current", "marked",  "paints",
                       "indents", "indicator",  "presses", "columns", "hscroll", "elided"};
        return out;
    }
    QFont normal = QGuiApplication::font();
    QFont bold = normal;
    bold.setBold(true);
    const QFontMetrics normal_metrics(normal);
    const QFontMetrics bold_metrics(bold);

    const int count = rows_model_->rows();
    out.rows = count;
    out.marked = marked_;
    out.folded = folded_rows();
    out.main_identity = the_main_;
    out.identities.reserve(static_cast<std::size_t>(count));
    for (int row = 0; row < count; ++row) {
        const QModelIndex at = rows_model_->index(row, 0);
        const std::string identity = at.data(RowsModel::IdentityRole).toString().toStdString();
        const int level = at.data(RowsModel::IndentRole).toInt();
        out.identities.push_back(identity);
        const bool visible = filter_ == nullptr || filter_->row_is_visible(row);
        if (visible)
            ++out.visible_rows;
        out.indents.push_back(RowIndent{identity, visible ? (level + 1) * kIndentation : -1});
        const SelectionPaint paint = paint_of(identity);
        const bool the_main_row = paint == SelectionPaint::Main;
        out.paints.push_back(PaintedRow{identity, paint, the_main_row});
        if (paint != SelectionPaint::None) {
            ++out.painted_rows;
            out.painted_identities.push_back(identity);
        }
        if (the_main_row)
            ++out.main_rows;
        const QString name = at.data(RowsModel::NameRole).toString();
        const int advance = (the_main_row ? bold_metrics : normal_metrics).horizontalAdvance(name);
        if (advance > columns_.object)
            out.elided.push_back(ElidedName{identity, name.toStdString(), name.toStdString()});
    }
    out.indentation = kIndentation;
    out.current = current_;
    out.has_current = !current_.empty();
    out.rebuilds = rebuilds();
    out.indicator_presses = indicator_presses_;
    out.indicator_toggles = indicator_toggles_;
    out.delete_keys_ignored = delete_keys_ignored_;
    out.columns = columns_;
    out.columns_total = columns_total();
    out.panel_width = panel_width_;
    out.first_column_x = 0;
    out.hscroll.minimum = 0;
    out.hscroll.maximum = std::max(0, columns_total() - panel_width_);
    out.hscroll.page_step = panel_width_;
    out.hscroll.value = content_x_;

    out.current_indent = -1;
    if (current_.empty()) {
        out.missing.push_back("current");
        return out;
    }
    const int row = the_row_of(current_);
    const bool visible = row >= 0 && (filter_ == nullptr || filter_->row_is_visible(row));
    if (row < 0 || !visible) {
        out.missing.push_back("current_indent");
        out.missing.push_back("indicator_rect");
        out.missing.push_back("text_rect");
        return out;
    }
    const QModelIndex at = rows_model_->index(row, 0);
    const int level = at.data(RowsModel::IndentRole).toInt();
    const int placed = filter_ != nullptr ? filter_->visible_index_of(row) : row;
    const int y = placed * kRowHeight - content_y_;
    out.current_indent = (level + 1) * kIndentation;
    if (at.data(RowsModel::HasChildrenRole).toBool())
        out.indicator_rect = QRect(level * kIndentation, y, kIndentation, kRowHeight);
    else
        out.missing.push_back("indicator_rect");
    const QString name = at.data(RowsModel::NameRole).toString();
    const int advance =
        (paint_of(current_) == SelectionPaint::Main ? bold_metrics : normal_metrics).horizontalAdvance(name);
    const int width = the_text_width_of(level, advance, columns_.object);
    out.text_rect = QRect(out.current_indent + 3, y, width, kRowHeight);
    if (width <= 0)
        out.missing.push_back("text_rect");
    return out;
}

QString StructureView::object_column_label() const { return mmdm::gui::tr("structure.column.object"); }

QString StructureView::kind_column_label() const { return mmdm::gui::tr("structure.column.kind"); }

QString StructureView::keys_column_label() const { return mmdm::gui::tr("structure.column.keys"); }

}
}
