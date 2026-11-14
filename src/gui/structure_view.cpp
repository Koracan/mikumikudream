#include "gui/structure_view.h"

#include "gui/language.h"

#include <QtCore/QString>
#include <QtGui/QAction>
#include <QtGui/QGuiApplication>
#include <QtGui/QFont>
#include <QtWidgets/QMenu>

#include <algorithm>
#include <cstddef>

namespace mmdm {
namespace gui {
namespace {

QString a_column_label(const char *key) { return mmdm::gui::tr(key); }

//  一行是哪一种行只有一处说（行模型给的那一类），这里只把它翻成目录里的那一条。
const char *the_kind_key(values::RowClass one) {
    switch (one) {
    case values::RowClass::Model:
        return "structure.kind.model";
    case values::RowClass::DisplayFrame:
        return "structure.kind.display_frame";
    case values::RowClass::SpecialFrame:
        return "structure.kind.special_frame";
    case values::RowClass::Ungrouped:
        return "structure.kind.ungrouped";
    case values::RowClass::MorphCategory:
        return "structure.kind.morph_category";
    case values::RowClass::Controllers:
        return "structure.kind.controllers";
    case values::RowClass::Bone:
        return "structure.kind.bone";
    case values::RowClass::Morph:
        return "structure.kind.morph";
    case values::RowClass::Camera:
        return "structure.kind.camera";
    case values::RowClass::Ik:
        return "structure.kind.ik";
    case values::RowClass::Controller:
        return "structure.kind.controller";
    }
    return "structure.kind.model";
}

QString a_kind_cell(const values::Row &row) { return mmdm::gui::tr(the_kind_key(values::row_class_of(row))); }

}

StructureView::StructureView(QTreeWidget *tree) : tree_(tree) {
    if (tree_ == nullptr)
        return;
    tree_->setObjectName(QString::fromUtf8(tree_object_name()));
    tree_->setHeaderLabels({a_column_label("structure.column.object"), a_column_label("structure.column.kind"),
                            a_column_label("structure.column.keys")});
    tree_->setMinimumWidth(kDefaultObjectWidth + kDefaultKindWidth);
    tree_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Ignored);
    set_columns(columns_.object, columns_.kind, columns_.keys);
    QObject::connect(tree_, &QTreeWidget::itemClicked, tree_, [this](QTreeWidgetItem *item, int) {
        if (item == nullptr || !row_clicked_)
            return;
        const std::string identity = item->data(0, Qt::UserRole).toString().toStdString();
        if (identity.empty())
            return;
        current_ = identity;
        values::SelectMode mode = values::SelectMode::Replace;
        const Qt::KeyboardModifiers held = QGuiApplication::keyboardModifiers();
        if ((held & Qt::ControlModifier) != 0)
            mode = values::SelectMode::Add;
        else if ((held & Qt::ShiftModifier) != 0)
            mode = values::SelectMode::Remove;
        row_clicked_(identity, mode);
    });
}

void StructureView::set_row_clicked(std::function<void(const std::string &, values::SelectMode)> callback) {
    row_clicked_ = std::move(callback);
}

void StructureView::set_the_row_menu(
    std::function<std::vector<RowMenuItem>(const std::string &)> items,
    std::function<std::string(const std::string &name, const std::string &identity)> run) {
    items_of_ = std::move(items);
    run_item_ = std::move(run);
    if (tree_ != nullptr) {
        tree_->setContextMenuPolicy(Qt::CustomContextMenu);
        QObject::connect(tree_, &QTreeWidget::customContextMenuRequested, tree_,
                         [this](const QPoint &at) { show_the_menu_at(at); });
    }
}

StructureView::Columns StructureView::columns() const { return columns_; }

void StructureView::set_columns(int object, int kind, int keys) {
    columns_.object = object < 0 ? columns_.object : object;
    columns_.kind = kind < 0 ? columns_.kind : kind;
    columns_.keys = keys < 0 ? columns_.keys : keys;
    if (tree_ == nullptr)
        return;
    tree_->setColumnWidth(0, columns_.object);
    tree_->setColumnWidth(1, columns_.kind);
    tree_->setColumnWidth(2, columns_.keys);
}

int StructureView::rows() const { return rows_; }

int StructureView::top_level_rows() const { return tree_ == nullptr ? 0 : tree_->topLevelItemCount(); }

std::vector<std::string> StructureView::identities() const {
    std::vector<std::string> out;
    if (tree_ == nullptr)
        return out;
    const QList<QTreeWidgetItem *> all = tree_->findItems(QString(), Qt::MatchContains | Qt::MatchRecursive, 0);
    for (const QTreeWidgetItem *item : all) {
        const std::string identity = item->data(0, Qt::UserRole).toString().toStdString();
        if (!identity.empty())
            out.push_back(identity);
    }
    return out;
}

std::string StructureView::selection_text() const {
    if (tree_ == nullptr)
        return std::string();
    std::string out;
    const QList<QTreeWidgetItem *> chosen = tree_->selectedItems();
    for (const QTreeWidgetItem *item : chosen) {
        const std::string identity = item->data(0, Qt::UserRole).toString().toStdString();
        if (identity.empty())
            continue;
        out += (out.empty() ? "" : ",") + identity;
    }
    return out;
}

void StructureView::show_rows(const values::RowModel &rows, const std::vector<std::string> &marked,
                              const std::string &the_main) {
    if (tree_ == nullptr)
        return;
    tree_->clear();
    rows_ = 0;
    //   The row model is a flat list whose order already puts every row under its parent, so the walk keeps one open
    //   item per level and needs no second index of the rows.
    std::vector<QTreeWidgetItem *> stack;
    for (const values::Row &row : rows.rows) {
        const QString identity = QString::fromStdString(row.identity.text());
        QStringList cells{QString::fromStdString(row.name), a_kind_cell(row),
                          QString::number(static_cast<qlonglong>(row.key_frames.size()))};
        QTreeWidgetItem *item = nullptr;
        if (row.level <= 0 || stack.empty()) {
            item = new QTreeWidgetItem(tree_, cells);
            stack.assign(1, item);
        } else {
            const std::size_t depth = std::min<std::size_t>(static_cast<std::size_t>(row.level), stack.size());
            QTreeWidgetItem *parent = stack[depth - 1];
            item = new QTreeWidgetItem(parent, cells);
            stack.resize(depth);
            stack.push_back(item);
        }
        item->setData(0, Qt::UserRole, identity);
        const bool it_is_marked = std::find(marked.begin(), marked.end(), row.identity.text()) != marked.end();
        if (it_is_marked)
            item->setSelected(true);
        if (row.identity.text() == the_main) {
            QFont bold = item->font(0);
            bold.setBold(true);
            item->setFont(0, bold);
        }
        ++rows_;
    }
    tree_->expandAll();
}

void StructureView::retranslate() {
    if (tree_ == nullptr)
        return;
    tree_->setHeaderLabels({a_column_label("structure.column.object"), a_column_label("structure.column.kind"),
                            a_column_label("structure.column.keys")});
}

QTreeWidgetItem *StructureView::find_the_item(const std::string &identity) const {
    if (tree_ == nullptr)
        return nullptr;
    const QList<QTreeWidgetItem *> all = tree_->findItems(QString(), Qt::MatchContains | Qt::MatchRecursive, 0);
    for (QTreeWidgetItem *item : all) {
        if (item->data(0, Qt::UserRole).toString().toStdString() == identity)
            return item;
    }
    return nullptr;
}

void StructureView::build_the_menu() {
    if (menu_ != nullptr || tree_ == nullptr)
        return;
    menu_ = new QMenu(tree_);
    menu_->setObjectName(QString::fromUtf8("mmdm_structure_row_menu"));
}

std::vector<QAction *> StructureView::put_the_items(const std::vector<RowMenuItem> &items) {
    std::vector<QAction *> actions;
    if (menu_ == nullptr)
        return actions;
    menu_->clear();
    for (const RowMenuItem &one : items) {
        QAction *action = menu_->addAction(QString::fromStdString(one.label));
        action->setObjectName(QString::fromStdString(one.name));
        action->setEnabled(one.enabled);
        action->setCheckable(one.checkable);
        action->setChecked(one.checked);
        actions.push_back(action);
    }
    return actions;
}

void StructureView::show_the_menu_at(const QPoint &at) {
    if (tree_ == nullptr || !items_of_)
        return;
    QTreeWidgetItem *row = tree_->itemAt(at);
    if (row == nullptr)
        return;
    const std::string identity = row->data(0, Qt::UserRole).toString().toStdString();
    if (identity.empty())
        return;
    current_ = identity;
    tree_->setCurrentItem(row);
    const std::vector<RowMenuItem> items = items_of_(identity);
    if (items.empty())
        return;
    build_the_menu();
    const std::vector<QAction *> actions = put_the_items(items);
    for (std::size_t index = 0; index < actions.size(); ++index) {
        //   One item acts on the row the menu was opened for, never on whatever the view holds by the time it is
        //   pressed: the identity travels with the item.
        const std::string name = items[index].name;
        QObject::connect(actions[index], &QAction::triggered, tree_, [this, name, identity] {
            if (run_item_)
                run_item_(name, identity);
        });
    }
    menu_->popup(tree_->viewport()->mapToGlobal(at));
}

RowMenu StructureView::open_the_menu(const std::string &identity, int item) {
    RowMenu out;
    out.identity = identity;
    if (tree_ == nullptr || !items_of_)
        return out;
    QTreeWidgetItem *row = find_the_item(identity);
    if (row == nullptr)
        return out;
    out.found = true;
    current_ = identity;
    tree_->setCurrentItem(row);
    out.items = items_of_(identity);
    build_the_menu();
    (void)put_the_items(out.items);
    out.opened = !out.items.empty();
    if (item < 0 || !out.opened)
        return out;
    if (item >= static_cast<int>(out.items.size()) || !out.items[static_cast<std::size_t>(item)].enabled)
        return out;
    out.chosen = item;
    if (run_item_)
        out.landed = run_item_(out.items[static_cast<std::size_t>(item)].name, identity);
    return out;
}

}
}
