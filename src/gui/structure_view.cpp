#include "gui/structure_view.h"

#include "gui/language.h"

#include <QtGui/QFont>
#include <QtGui/QFontMetrics>
#include <QtGui/QGuiApplication>
#include <QtQuick/QQuickItem>

#include <algorithm>
#include <cstddef>

namespace mmdm {
namespace gui {
namespace {

//   The text a row draws inside its own column: the column's right edge minus the panel's inset, the space the row
//   already spent on its levels and the three pixels between the symbol and the name. A name wider than this is elided,
//   and the reading says so by the metric alone.
int text_width_of(int level, int name_advance, int object_column, int panel_inset) {
    const int left = panel_inset + (level + 1) * StructureView::kIndentation + 3;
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
    rebuild_parents();
    beginFilterChange();
    endFilterChange(QSortFilterProxyModel::Direction::Rows);
}

void StructureRowsFilter::rebuild_parents() const {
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
        rebuild_parents();
    return row_is_visible(row);
}

bool StructureRowsFilter::row_is_visible(int row) const {
    const QAbstractItemModel *source = sourceModel();
    if (source == nullptr || row < 0)
        return true;
    if (parents_.size() != static_cast<std::size_t>(source->rowCount()))
        rebuild_parents();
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

void StructureView::set_rows_model(QObject *model) {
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

void StructureView::set_row_clicked(std::function<void(const values::RowIdentity &, values::SelectMode)> callback) {
    row_clicked_ = std::move(callback);
}

void StructureView::set_row_menu(std::function<std::vector<RowMenuItem>(const values::RowIdentity &)> items,
                                 std::function<std::string(const std::string &, const values::RowIdentity &)> run) {
    items_of_ = std::move(items);
    run_item_ = std::move(run);
}

bool StructureView::row_named_in_entry(const QString &identity, values::RowIdentity *out) {
    return values::parse_row_identity(identity.toStdString(), out);
}

void StructureView::show_rows(const values::RowModel &rows, const std::vector<values::RowIdentity> &marked,
                              const std::optional<values::RowIdentity> &main) {
    marked_ = marked;
    main_ = main;
    order_.clear();
    at_row_.clear();
    order_.reserve(rows.rows.size());
    for (const values::Row &row : rows.rows) {
        at_row_[row.identity] = static_cast<int>(order_.size());
        order_.push_back(row.identity);
    }
    if (main) {
        set_current_row(*main);
    } else if (current_) {
        current_.reset();
        emit changed();
    }
    emit changed();
}

void StructureView::retranslate() {
    emit language_changed();
    emit changed();
}

bool StructureView::is_marked(const values::RowIdentity &identity) const {
    return std::find_if(marked_.begin(), marked_.end(),
                        [&identity](const values::RowIdentity &one) { return one == identity; }) != marked_.end();
}

int StructureView::row_of(const values::RowIdentity &identity) const {
    const auto found = at_row_.find(identity);
    return found == at_row_.end() ? -1 : found->second;
}

bool StructureView::row_is_a_group(const values::RowIdentity &identity) const {
    return identity.kind == values::RowKind::Group;
}

SelectionPaint StructureView::paint_of(const values::RowIdentity &identity) const {
    if (!is_marked(identity))
        return SelectionPaint::None;
    return main_ && *main_ == identity ? SelectionPaint::Main : SelectionPaint::Member;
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
        out.push_back(rows_model_->identity_of(row).text());
    }
    return out;
}

bool StructureView::press_indicator(const values::RowIdentity &identity) {
    if (rows_model_ == nullptr)
        return false;
    const int row = row_of(identity);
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

std::vector<values::RowIdentity> StructureView::range_between(const values::RowIdentity &anchor,
                                                              const values::RowIdentity &target) const {
    std::vector<values::RowIdentity> out;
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
        const values::RowIdentity &identity = order_[static_cast<std::size_t>(index)];
        if (identity.kind != values::RowKind::Bone)
            continue;
        out.push_back(identity);
    }
    return out;
}

std::vector<std::pair<values::RowIdentity, values::SelectMode>>
StructureView::rows_this_click_names(const values::RowIdentity &identity, ClickGesture gesture) const {
    std::vector<std::pair<values::RowIdentity, values::SelectMode>> out;
    if (gesture == ClickGesture::Remove) {
        out.emplace_back(identity, values::SelectMode::Remove);
        return out;
    }
    if (gesture == ClickGesture::Add) {
        const bool marked = is_marked(identity);
        out.emplace_back(identity, marked ? values::SelectMode::Remove : values::SelectMode::Add);
        return out;
    }
    const bool a_bone = identity.kind == values::RowKind::Bone;
    if (gesture == ClickGesture::Extend && a_bone && current_ && current_->model == identity.model) {
        for (const values::RowIdentity &one : range_between(*current_, identity))
            out.emplace_back(one, values::SelectMode::Add);
        out.emplace_back(identity, values::SelectMode::Add);
        return out;
    }
    out.emplace_back(identity, gesture == ClickGesture::Extend ? values::SelectMode::Add : values::SelectMode::Replace);
    return out;
}

void StructureView::notify_click(const values::RowIdentity &identity, ClickGesture gesture) {
    if (!row_clicked_)
        return;
    for (const std::pair<values::RowIdentity, values::SelectMode> &one : rows_this_click_names(identity, gesture))
        row_clicked_(one.first, one.second);
}

void StructureView::set_current_row(const values::RowIdentity &identity) {
    if (current_ && *current_ == identity)
        return;
    current_ = identity;
    emit changed();
    const int index = current_visible_index();
    if (index >= 0)
        emit current_row_moved(index);
}

void StructureView::click_row(const values::RowIdentity &identity, ClickGesture gesture) {
    if (row_is_a_group(identity)) {
        press_indicator(identity);
        return;
    }
    const std::vector<std::pair<values::RowIdentity, values::SelectMode>> rows =
        rows_this_click_names(identity, gesture);
    set_current_row(identity);
    if (!row_clicked_)
        return;
    for (const std::pair<values::RowIdentity, values::SelectMode> &one : rows)
        row_clicked_(one.first, one.second);
}

void StructureView::row_pressed(const QString &identity, int modifiers) {
    values::RowIdentity row;
    if (!row_named_in_entry(identity, &row))
        return;
    if (list_ != nullptr)
        list_->forceActiveFocus(Qt::MouseFocusReason);
    click_row(row, a_click_gesture_of(modifiers));
}

void StructureView::indicator_pressed(const QString &identity) {
    values::RowIdentity row;
    if (row_named_in_entry(identity, &row))
        press_indicator(row);
}

void StructureView::delete_pressed() { ++delete_keys_ignored_; }

int StructureView::current_visible_index() const {
    if (!current_)
        return -1;
    const int row = row_of(*current_);
    return row >= 0 && filter_ != nullptr ? filter_->visible_index_of(row) : -1;
}

void StructureView::move_current_row(int delta) {
    if (filter_ == nullptr || filter_->rowCount() <= 0)
        return;
    const int count = filter_->rowCount();
    const int at = current_visible_index();
    const int next = at < 0 ? (delta > 0 ? 0 : count - 1) : std::clamp(at + delta, 0, count - 1);
    if (next == at)
        return;
    values::RowIdentity identity;
    if (!row_named_in_entry(filter_->index(next, 0).data(RowsModel::IdentityRole).toString(), &identity))
        return;
    if (current_ && *current_ == identity)
        return;
    current_ = identity;
    emit changed();
    emit current_row_moved(next);
    if (!row_is_a_group(identity))
        notify_click(identity, ClickGesture::Replace);
}

void StructureView::note_list(QObject *item) { list_ = qobject_cast<QQuickItem *>(item); }

void StructureView::note_view(int panel_width, int content_x, int content_y) {
    panel_width_ = panel_width;
    content_x_ = content_x;
    content_y_ = content_y;
}

bool StructureView::open_row_menu(const QString &identity) {
    values::RowIdentity row;
    if (!row_named_in_entry(identity, &row) || row_of(row) < 0 || !items_of_)
        return false;
    set_current_row(row);
    menu_identity_ = row;
    menu_model_->show(items_of_(row));
    return menu_model_->rowCount() > 0;
}

void StructureView::set_column_width(int which, int width) {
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

QString StructureView::choose_menu_item(int item) {
    if (!run_item_ || !menu_identity_ || item < 0 || item >= static_cast<int>(menu_model_->items().size()))
        return QString();
    const RowMenuItem &one = menu_model_->items()[static_cast<std::size_t>(item)];
    if (!one.enabled)
        return QString();
    return QString::fromStdString(run_item_(one.name, *menu_identity_));
}

RowMenu StructureView::open_menu(const values::RowIdentity &identity, int item) {
    RowMenu answer;
    answer.identity = identity.text();
    answer.found = row_of(identity) >= 0;
    if (!answer.found || !items_of_)
        return answer;
    set_current_row(identity);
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

StructureView::LiveReading StructureView::live_reading(int panel_inset) const {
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
    out.marked.reserve(marked_.size());
    for (const values::RowIdentity &one : marked_)
        out.marked.push_back(one.text());
    out.folded = folded_rows();
    out.main_identity = main_ ? main_->text() : std::string();
    out.identities.reserve(static_cast<std::size_t>(count));
    for (int row = 0; row < count; ++row) {
        const QModelIndex at = rows_model_->index(row, 0);
        const std::string identity = rows_model_->identity_of(row).text();
        const int level = at.data(RowsModel::IndentRole).toInt();
        out.identities.push_back(identity);
        const bool visible = filter_ == nullptr || filter_->row_is_visible(row);
        if (visible)
            ++out.visible_rows;
        out.indents.push_back(RowIndent{identity, visible ? (level + 1) * kIndentation : -1});
        const SelectionPaint paint = paint_of(rows_model_->identity_of(row));
        const bool main_row = paint == SelectionPaint::Main;
        out.paints.push_back(PaintedRow{identity, paint, main_row});
        if (paint != SelectionPaint::None) {
            ++out.painted_rows;
            out.painted_identities.push_back(identity);
        }
        if (main_row)
            ++out.main_rows;
        const QString name = at.data(RowsModel::NameRole).toString();
        const int advance = (main_row ? bold_metrics : normal_metrics).horizontalAdvance(name);
        if (advance > columns_.object)
            out.elided.push_back(ElidedName{identity, name.toStdString(), name.toStdString()});
    }
    out.indentation = kIndentation;
    out.current = current_ ? current_->text() : std::string();
    out.has_current = current_.has_value();
    out.rebuilds = rebuilds();
    out.indicator_presses = indicator_presses_;
    out.indicator_toggles = indicator_toggles_;
    out.delete_keys_ignored = delete_keys_ignored_;
    out.columns = columns_;
    out.columns_total = columns_total();
    out.panel_width = panel_width_;
    out.first_column_x = panel_inset;
    out.hscroll.minimum = 0;
    out.hscroll.maximum = std::max(0, columns_total() - panel_width_);
    out.hscroll.page_step = panel_width_;
    out.hscroll.value = content_x_;

    out.current_indent = -1;
    if (!current_) {
        out.missing.push_back("current");
        return out;
    }
    const int row = row_of(*current_);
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
        out.indicator_rect =
            QRect(panel_inset + (level + 1) * kIndentation + 3 - kIndicatorBand, y, kIndicatorBand, kRowHeight);
    else
        out.missing.push_back("indicator_rect");
    const QString name = at.data(RowsModel::NameRole).toString();
    const int advance =
        (paint_of(*current_) == SelectionPaint::Main ? bold_metrics : normal_metrics).horizontalAdvance(name);
    const int width = text_width_of(level, advance, columns_.object, panel_inset);
    out.text_rect = QRect(panel_inset + out.current_indent + 3, y, width, kRowHeight);
    if (width <= 0)
        out.missing.push_back("text_rect");
    return out;
}

QString StructureView::object_column_label() const { return mmdm::gui::tr("structure.column.object"); }

QString StructureView::kind_column_label() const { return mmdm::gui::tr("structure.column.kind"); }

QString StructureView::keys_column_label() const { return mmdm::gui::tr("structure.column.keys"); }

}
}
#include "moc_structure_view.cpp"
