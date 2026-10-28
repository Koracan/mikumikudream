#include "gui/structure_view.h"

#include "gui/i18n.h"
#include "io/json_writer.h"
#include "session/app_session.h"
#include "session/row_model.h"
#include "session/timeline.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QHash>
#include <QtCore/QString>
#include <QtGui/QFont>
#include <QtGui/QFontMetrics>
#include <QtGui/QGuiApplication>
#include <QtGui/QKeyEvent>
#include <QtWidgets/QAbstractItemView>
#include <QtWidgets/QHeaderView>
#include <QtWidgets/QScrollBar>
#include <QtWidgets/QTreeWidgetItem>

#include <algorithm>
#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

constexpr int kIdentityRole = Qt::UserRole;
constexpr int kKindRole = Qt::UserRole + 1;

std::string identity_of(const QTreeWidgetItem *item) {
    return item == nullptr ? std::string() : item->data(0, kIdentityRole).toString().toStdString();
}

QString kind_label(const Row &row) {
    switch (row.identity.kind) {
    case RowKind::Model:
        return i18n::tr("structure.kind.model");
    case RowKind::Group:
        if (row.special)
            return i18n::tr("structure.kind.special_frame");
        if (row.identity.tag == "ungrouped")
            return i18n::tr("structure.kind.ungrouped");
        if (row.identity.tag.rfind("morph.", 0) == 0)
            return i18n::tr("structure.kind.morph_category");
        return i18n::tr("structure.kind.display_frame");
    case RowKind::Bone:
        return i18n::tr("structure.kind.bone");
    case RowKind::Morph:
        return i18n::tr("structure.kind.morph");
    case RowKind::Camera:
        return i18n::tr("structure.kind.camera");
    case RowKind::Ik:
        return i18n::tr("structure.kind.ik");
    case RowKind::Project:
        return i18n::tr("structure.kind.project");
    }
    return QString();
}

}

StructureTree::StructureTree(QWidget *parent) : QTreeWidget(parent) {}

void StructureTree::keyPressEvent(QKeyEvent *event) {
    if (event != nullptr && event->key() == Qt::Key_Delete) {
        //   结构视图只选不删：删除键被接住，什么也不删。
        ++delete_keys_ignored_;
        event->accept();
        return;
    }
    QTreeWidget::keyPressEvent(event);
}

StructureView::StructureView(StructureTree *tree) : QObject(nullptr), tree_(tree) {
    if (tree_ == nullptr)
        return;
    //   一行可以被标成选中，也可以只是当前行：整组选中靠控件自己的 selection，当前行另带那一格字重。
    tree_->setSelectionMode(QAbstractItemView::ExtendedSelection);
    tree_->setIndentation(kIndentation);
    if (QHeaderView *header = tree_->header()) {
        //   三栏只由人拖与那条窗口算子改：默认值只有这一份，刷新行模型不重算宽度。
        header->setSectionResizeMode(QHeaderView::Interactive);
        header->setStretchLastSection(false);
        header->setMinimumSectionSize(kMinColumnWidth);
    }
    set_columns(kDefaultObjectWidth, kDefaultKindWidth, kDefaultKeysWidth);
    QObject::connect(tree_, &QTreeWidget::currentItemChanged, this,
                     [this](QTreeWidgetItem *current, QTreeWidgetItem *previous) {
                         if (updating_ || current == nullptr)
                             return;
                         notify_a_click(current, previous);
                     });
}

StructureView::Columns StructureView::columns() const {
    Columns out;
    if (tree_ == nullptr || tree_->header() == nullptr)
        return out;
    out.object = tree_->header()->sectionSize(0);
    out.kind = tree_->header()->sectionSize(1);
    out.keys = tree_->header()->sectionSize(2);
    return out;
}

int StructureView::set_columns(int object, int kind, int keys) {
    if (tree_ == nullptr || tree_->header() == nullptr)
        return 0;
    const Columns before = columns();
    const int wanted[3] = {object, kind, keys};
    for (int column = 0; column < 3; ++column)
        tree_->header()->resizeSection(column, qBound(kMinColumnWidth, wanted[column], kMaxColumnWidth));
    const Columns after = columns();
    const int changed = (after.object != before.object ? 1 : 0) + (after.kind != before.kind ? 1 : 0) +
                        (after.keys != before.keys ? 1 : 0);
    if (changed != 0)
        tree_->sync_the_scroll_ranges();
    return changed;
}

std::vector<QTreeWidgetItem *> StructureView::all_items() const {
    std::vector<QTreeWidgetItem *> out;
    if (tree_ == nullptr)
        return out;
    std::function<void(QTreeWidgetItem *)> walk = [&](QTreeWidgetItem *item) {
        out.push_back(item);
        for (int index = 0; index < item->childCount(); ++index)
            walk(item->child(index));
    };
    for (int index = 0; index < tree_->topLevelItemCount(); ++index)
        walk(tree_->topLevelItem(index));
    return out;
}

QTreeWidgetItem *StructureView::item_of(const std::string &identity) const {
    for (QTreeWidgetItem *item : all_items()) {
        if (identity_of(item) == identity)
            return item;
    }
    return nullptr;
}

void StructureView::refresh(AppSession &session) {
    if (tree_ == nullptr)
        return;
    TimelineSession *live = session.timeline_session();
    const int the_model = static_cast<int>(session.state().current_model.index);
    const RowModel model =
        live == nullptr ? RowModel() : build_row_model(live->scene(), the_model, session.suggested_project_name());
    std::vector<QTreeWidgetItem *> items = all_items();
    bool same = items.size() == model.rows.size();
    for (std::size_t index = 0; same && index < items.size(); ++index)
        same = identity_of(items[index]) == model.rows[index].identity.text();
    const bool previous = updating_;
    updating_ = true;
    if (same) {
        //   同一份行模型（身份与顺序都没变）就只是把这一刻的读数写回那几个格子：一次选择不该把树拆了重搭
        //   （那会把信号里还在用的那一项删掉）。
        for (std::size_t index = 0; index < items.size(); ++index) {
            const Row &row = model.rows[index];
            const QString name = QString::fromStdString(row.name);
            items[index]->setText(0, name);
            items[index]->setToolTip(0, name);
            items[index]->setText(1, kind_label(row));
            items[index]->setText(2, QString::number(static_cast<qulonglong>(row.key_frames.size())));
        }
        sync_selection(session);
        updating_ = previous;
        return;
    }
    std::vector<std::string> folded;
    for (QTreeWidgetItem *item : items) {
        if (item->childCount() > 0 && !item->isExpanded())
            folded.push_back(identity_of(item));
    }
    tree_->clear();
    QHash<QString, QTreeWidgetItem *> by_identity;
    for (const Row &row : model.rows) {
        const QString identity = QString::fromStdString(row.identity.text());
        QTreeWidgetItem *parent_item =
            row.parent.empty() ? nullptr : by_identity.value(QString::fromStdString(row.parent), nullptr);
        QTreeWidgetItem *item = parent_item != nullptr ? new QTreeWidgetItem(parent_item) : new QTreeWidgetItem(tree_);
        const QString name = QString::fromStdString(row.name);
        item->setText(0, name);
        item->setToolTip(0, name);
        item->setText(1, kind_label(row));
        item->setText(2, QString::number(static_cast<qulonglong>(row.key_frames.size())));
        item->setData(0, kIdentityRole, identity);
        item->setData(0, kKindRole, QString::fromUtf8(row_kind_name(row.identity.kind)));
        by_identity.insert(identity, item);
    }
    for (QTreeWidgetItem *item : all_items())
        item->setExpanded(true);
    for (const std::string &identity : folded) {
        if (QTreeWidgetItem *item = item_of(identity))
            item->setExpanded(false);
    }
    sync_selection(session);
    updating_ = previous;
}

void StructureView::sync_selection(AppSession &session) {
    if (tree_ == nullptr)
        return;
    const AppState state = session.state();
    //   整组选中读的是会话那一格身份数组；主选中是它最后那一根，也就是控件的当前行。
    //   身份带模型：树里摆的是当前模型那一支行，选中项的名字也按它拼。
    const int the_model = static_cast<int>(state.current_model.index);
    std::vector<std::string> selected;
    if (state.has_model) {
        for (const int bone : state.selected_bone_indices)
            selected.push_back(row_identity_text(RowKind::Bone, bone, std::string(), the_model));
        for (const int morph : state.selected_morph_indices)
            selected.push_back(row_identity_text(RowKind::Morph, morph, std::string(), the_model));
    }
    std::string wanted;
    if (state.has_model) {
        if (state.selected_bone >= 0)
            wanted = row_identity_text(RowKind::Bone, state.selected_bone, std::string(), the_model);
        else if (!state.selected_morph_indices.empty())
            wanted = row_identity_text(RowKind::Morph, state.selected_morph_indices.back(), std::string(), the_model);
        else
            wanted = row_identity_text(RowKind::Model, 0, std::string(), the_model);
    }
    QTreeWidgetItem *main_item = wanted.empty() ? nullptr : item_of(wanted);
    const bool previous = updating_;
    updating_ = true;
    //   当前行要先落：控件落当前行时会清掉别的选中，整组得在它之后才画得上去。
    //   折叠是窗口私有的状态：刷新不替人展开一个组（选中项落在折起来的组里时它就那么待着）。
    tree_->setCurrentItem(main_item);
    for (QTreeWidgetItem *item : all_items()) {
        const bool in_the_set = std::find(selected.begin(), selected.end(), identity_of(item)) != selected.end();
        item->setSelected(in_the_set);
        //   那一格字重说的是"整组里当家的那一行"：集合空的时候没有当家的，也就没有这一格。
        const bool marked = in_the_set && item == main_item;
        if (item->font(0).bold() != marked) {
            QFont font = item->font(0);
            font.setBold(marked);
            for (int column = 0; column < 3; ++column)
                item->setFont(column, font);
        }
    }
    updating_ = previous;
}

StructureView::Activation StructureView::activate(const std::string &identity, SelectMode mode) {
    QTreeWidgetItem *item = item_of(identity);
    if (item == nullptr)
        return Activation::Unknown;
    const std::string kind = item->data(0, kKindRole).toString().toStdString();
    if (kind == row_kind_name(RowKind::Group)) {
        const bool previous = updating_;
        updating_ = true;
        item->setExpanded(!item->isExpanded());
        updating_ = previous;
        return Activation::Folded;
    }
    const bool previous = updating_;
    updating_ = true;
    for (QTreeWidgetItem *parent = item->parent(); parent != nullptr; parent = parent->parent())
        parent->setExpanded(true);
    tree_->setCurrentItem(item);
    tree_->scrollToItem(item);
    updating_ = previous;
    notify(identity, mode);
    return Activation::Selected;
}

void StructureView::notify_a_click(QTreeWidgetItem *current, QTreeWidgetItem *previous) {
    const std::string kind = current->data(0, kKindRole).toString().toStdString();
    //   工程那一行不是可加的骨：点它不改选中（与组行同一支）。
    if (kind == row_kind_name(RowKind::Group) || kind == row_kind_name(RowKind::Project))
        return;
    //   模型行选的是模型本身：它不是一个可以加进去的骨。
    if (kind == row_kind_name(RowKind::Model)) {
        notify(identity_of(current), SelectMode::Replace);
        return;
    }
    const Qt::KeyboardModifiers modifiers = QGuiApplication::keyboardModifiers();
    if ((modifiers & Qt::ShiftModifier) != 0) {
        notify_a_range(current, previous);
        return;
    }
    notify(identity_of(current), (modifiers & Qt::ControlModifier) != 0 ? SelectMode::Add : SelectMode::Replace);
}

void StructureView::notify_a_range(QTreeWidgetItem *current, QTreeWidgetItem *previous) {
    const std::vector<QTreeWidgetItem *> items = all_items();
    int anchor = -1;
    int target = -1;
    for (std::size_t index = 0; index < items.size(); ++index) {
        if (items[index] == previous)
            anchor = static_cast<int>(index);
        if (items[index] == current)
            target = static_cast<int>(index);
    }
    const std::string kind = current->data(0, kKindRole).toString().toStdString();
    const bool a_bone = kind == row_kind_name(RowKind::Bone) || kind == row_kind_name(RowKind::Ik);
    if (anchor < 0 || target < 0 || !a_bone) {
        notify(identity_of(current), SelectMode::Add);
        return;
    }
    const int from = anchor < target ? anchor : target;
    const int to = anchor < target ? target : anchor;
    for (int index = from; index <= to; ++index) {
        if (items[static_cast<std::size_t>(index)] == current)
            continue;
        const std::string row_kind =
            items[static_cast<std::size_t>(index)]->data(0, kKindRole).toString().toStdString();
        if (row_kind != row_kind_name(RowKind::Bone) && row_kind != row_kind_name(RowKind::Ik))
            continue;
        notify(identity_of(items[static_cast<std::size_t>(index)]), SelectMode::Add);
    }
    //   最后点的那一根决定主选中，所以它永远最后交出去。
    notify(identity_of(current), SelectMode::Add);
}

bool StructureView::send_key(int key) {
    if (tree_ == nullptr)
        return false;
    const long long before = tree_->delete_keys_ignored();
    QKeyEvent event(QEvent::KeyPress, key, Qt::NoModifier);
    QCoreApplication::sendEvent(tree_, &event);
    return tree_->delete_keys_ignored() != before;
}

void StructureView::notify(const std::string &identity, SelectMode mode) {
    if (callback_)
        callback_(identity, mode);
}

StructureView::LiveReading StructureView::live_reading(AppSession &session) {
    LiveReading out;
    if (tree_ == nullptr)
        return out;
    const std::vector<QTreeWidgetItem *> items = all_items();
    out.rows = items.size();
    const auto hidden = [](const QTreeWidgetItem *item) {
        for (const QTreeWidgetItem *parent = item->parent(); parent != nullptr; parent = parent->parent()) {
            if (!parent->isExpanded())
                return true;
        }
        return false;
    };
    for (QTreeWidgetItem *item : items) {
        out.identities.push_back(identity_of(item));
        if (!hidden(item))
            ++out.visible_rows;
        if (item->childCount() > 0 && !item->isExpanded())
            out.folded.push_back(identity_of(item));
        //   这一行退了多少像素：折起来的组里那些行控件没有摆出来，量不到就报 -1。
        const QRect placed = tree_->visualRect(tree_->indexFromItem(item));
        out.row_indents.push_back(RowIndent{identity_of(item), placed.isValid() ? placed.x() : -1});
        if (item->isSelected()) {
            ++out.selected_rows;
            out.selected_row_identities.push_back(identity_of(item));
        }
        if (item->font(0).bold()) {
            ++out.main_mark_rows;
            if (out.main_mark_identity.empty())
                out.main_mark_identity = identity_of(item);
        }
    }
    out.indentation = tree_->indentation();
    QTreeWidgetItem *current = tree_->currentItem();
    if (current != nullptr) {
        out.has_selection = true;
        out.selected_identity = identity_of(current);
    }
    const AppState state = session.state();
    const int the_model = static_cast<int>(state.current_model.index);
    for (const int bone : state.selected_bone_indices)
        out.selected_identities.push_back(row_identity_text(RowKind::Bone, bone, std::string(), the_model));
    for (const int morph : state.selected_morph_indices)
        out.selected_identities.push_back(row_identity_text(RowKind::Morph, morph, std::string(), the_model));
    if (state.has_model) {
        if (state.selected_bone >= 0)
            out.session_selected_identity =
                row_identity_text(RowKind::Bone, state.selected_bone, std::string(), the_model);
        else if (!state.selected_morph_indices.empty())
            out.session_selected_identity =
                row_identity_text(RowKind::Morph, state.selected_morph_indices.back(), std::string(), the_model);
        else
            out.session_selected_identity = row_identity_text(RowKind::Model, 0, std::string(), the_model);
    }
    out.selection_matches_the_session = out.has_selection && out.selected_identity == out.session_selected_identity;
    TimelineSession *live = session.timeline_session();
    const RowModel model = live == nullptr ? RowModel()
                                           : build_row_model(live->scene(), static_cast<int>(state.current_model.index),
                                                             session.suggested_project_name());
    out.row_model_rows = model.rows.size();
    out.identities_match_the_row_model = model.rows.size() == out.identities.size();
    for (std::size_t index = 0; out.identities_match_the_row_model && index < model.rows.size(); ++index) {
        if (model.rows[index].identity.text() != out.identities[index])
            out.identities_match_the_row_model = false;
    }
    out.delete_keys_ignored = tree_->delete_keys_ignored();
    out.columns = columns();
    out.columns_total = out.columns.object + out.columns.kind + out.columns.keys;
    out.panel_width = tree_->viewport() != nullptr ? tree_->viewport()->width() : 0;
    out.first_column_x = tree_->columnViewportPosition(0);
    if (const QScrollBar *bar = tree_->horizontalScrollBar()) {
        out.hscroll.minimum = bar->minimum();
        out.hscroll.maximum = bar->maximum();
        out.hscroll.page_step = bar->pageStep();
        out.hscroll.value = bar->value();
    }
    //   名字那一栏画不下的行：把它的完整名字与它此刻带着的悬停提示一起交出来。
    //   量的是这一行自己的字（主选中那一行重一格，换用树自己的字量会把它的宽度算小）。
    for (QTreeWidgetItem *item : items) {
        const QString name = item->text(0);
        const QFontMetrics metrics(item->font(0).resolve(tree_->font()));
        if (metrics.horizontalAdvance(name) > out.columns.object)
            out.elided_names.push_back(
                ElidedName{identity_of(item), name.toStdString(), item->toolTip(0).toStdString()});
    }
    return out;
}

namespace {

std::string elided_list(const StructureView::LiveReading &reading) {
    std::string out;
    for (const StructureView::ElidedName &name : reading.elided_names) {
        if (!out.empty())
            out += ",";
        out += "{" + json::quote("identity") + ":" + json::quote(name.identity) + "," + json::quote("name") + ":" +
               json::quote(name.name) + "," + json::quote("tooltip") + ":" + json::quote(name.tooltip) + "}";
    }
    return out;
}

std::string indent_list(const StructureView::LiveReading &reading) {
    std::string out = "[";
    for (std::size_t index = 0; index < reading.row_indents.size(); ++index) {
        if (index != 0)
            out += ",";
        out += "{" + json::quote("identity") + ":" + json::quote(reading.row_indents[index].identity) + "," +
               json::quote("indent") + ":" + json::integer(reading.row_indents[index].indent) + "}";
    }
    return out + "]";
}

std::string quote_list(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t index = 0; index < values.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::quote(values[index]);
    }
    out += "]";
    return out;
}

}

std::string structure_reading_json(const std::string &surface, const StructureView::LiveReading &reading) {
    return std::string("{") + json::quote("surface") + ":" + json::quote(surface) + "," + json::quote("has_window") +
           ":true," + json::quote("rows") + ":" + json::integer(static_cast<long long>(reading.rows)) + "," +
           json::quote("visible_rows") + ":" + json::integer(static_cast<long long>(reading.visible_rows)) + "," +
           json::quote("identities") + ":" + quote_list(reading.identities) + "," + json::quote("folded") + ":" +
           quote_list(reading.folded) + "," + json::quote("has_selection") + ":" +
           (reading.has_selection ? "true" : "false") + "," + json::quote("selected_identity") + ":" +
           json::quote(reading.selected_identity) + "," + json::quote("selected_identities") + ":" +
           quote_list(reading.selected_identities) + "," + json::quote("selected_rows") + ":" +
           json::integer(static_cast<long long>(reading.selected_rows)) + "," + json::quote("selected_row_identities") +
           ":" + quote_list(reading.selected_row_identities) + "," + json::quote("main_mark_rows") + ":" +
           json::integer(static_cast<long long>(reading.main_mark_rows)) + "," + json::quote("main_mark_identity") +
           ":" + json::quote(reading.main_mark_identity) + "," + json::quote("indentation") + ":" +
           json::integer(reading.indentation) + "," + json::quote("row_indents") + ":" + indent_list(reading) + "," +
           json::quote("session_selected_identity") + ":" + json::quote(reading.session_selected_identity) + "," +
           json::quote("selection_matches_the_session") + ":" +
           (reading.selection_matches_the_session ? "true" : "false") + "," + json::quote("row_model_rows") + ":" +
           json::integer(static_cast<long long>(reading.row_model_rows)) + "," +
           json::quote("identities_match_the_row_model") + ":" +
           (reading.identities_match_the_row_model ? "true" : "false") + "," + json::quote("delete_keys_ignored") +
           ":" + json::integer(reading.delete_keys_ignored) + "," + json::quote("columns") + ":{" +
           json::quote("object") + ":" + json::integer(reading.columns.object) + "," + json::quote("kind") + ":" +
           json::integer(reading.columns.kind) + "," + json::quote("keys") + ":" + json::integer(reading.columns.keys) +
           "}," + json::quote("columns_total") + ":" + json::integer(reading.columns_total) + "," +
           json::quote("panel_width") + ":" + json::integer(reading.panel_width) + "," + json::quote("first_column_x") +
           ":" + json::integer(reading.first_column_x) + "," + json::quote("hscroll") + ":{" + json::quote("minimum") +
           ":" + json::integer(reading.hscroll.minimum) + "," + json::quote("maximum") + ":" +
           json::integer(reading.hscroll.maximum) + "," + json::quote("page_step") + ":" +
           json::integer(reading.hscroll.page_step) + "," + json::quote("value") + ":" +
           json::integer(reading.hscroll.value) + "}," + json::quote("elided_names") + ":[" + elided_list(reading) +
           "]}";
}

}
}
