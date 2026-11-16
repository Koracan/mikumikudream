#include "gui_next/menu_model.h"

#include "gui_next/keymap.h"
#include "gui_next/language.h"

#include <QtCore/QSortFilterProxyModel>

namespace mmdm {
namespace gui {

MenuModel::MenuModel(QObject *parent) : QAbstractListModel(parent) {}

int MenuModel::rowCount(const QModelIndex &parent) const {
    return parent.isValid() ? 0 : static_cast<int>(rows_.size());
}

QVariant MenuModel::data(const QModelIndex &index, int role) const {
    if (!index.isValid() || index.row() < 0 || index.row() >= static_cast<int>(rows_.size()))
        return QVariant();
    const MenuRow &row = rows_[static_cast<std::size_t>(index.row())];
    switch (role) {
    case NameRole:
        return QString::fromStdString(row.name);
    case MenuRole:
        return QString::fromStdString(row.menu);
    case LabelRole:
        return QString::fromStdString(row.label);
    case StatusTipRole:
        return QString::fromStdString(row.status_tip);
    case ShortcutRole:
        return QString::fromStdString(row.shortcut_text);
    case CheckableRole:
        return row.checkable;
    case CheckedRole:
        return row.checked;
    case EnabledRole:
        return row.enabled;
    case SeparatorBeforeRole:
        return row.separator_before;
    default:
        return QVariant();
    }
}

QHash<int, QByteArray> MenuModel::roleNames() const {
    return {{NameRole, "name"},           {MenuRole, "menu"},         {LabelRole, "label"},
            {StatusTipRole, "statusTip"}, {ShortcutRole, "shortcut"}, {CheckableRole, "checkable"},
            {CheckedRole, "checked"},     {EnabledRole, "enabled"},   {SeparatorBeforeRole, "separatorBefore"}};
}

void MenuModel::build_from_the_table() {
    beginResetModel();
    rows_.clear();
    for (const MenuAction &row : the_menu_actions()) {
        MenuRow one;
        one.name = row.name;
        one.menu = row.menu;
        one.label = an_action_label(row.name).toStdString();
        one.status_tip = an_action_tip(row.name).toStdString();
        one.checkable = the_row_holds_a_cell(row);
        one.enabled = true;
        //   The combination a row carries is the keymap's own answer, so the menu and the keyboard read one table.
        if (const KeyRow *key = find_a_key_row_of_a_menu_row(row.name))
            one.shortcut_text = key_combination_text(*key);
        one.separator_before = row.separator_before;
        rows_.push_back(std::move(one));
    }
    endResetModel();
}

void MenuModel::retranslate() {
    for (std::size_t at = 0; at < rows_.size(); ++at) {
        rows_[at].label = an_action_label(rows_[at].name).toStdString();
        rows_[at].status_tip = an_action_tip(rows_[at].name).toStdString();
        const QModelIndex at_the_row = index(static_cast<int>(at), 0);
        emit dataChanged(at_the_row, at_the_row, {LabelRole, StatusTipRole});
    }
}

void MenuModel::set_the_cells(const std::string &name, bool checked, bool enabled) {
    for (std::size_t at = 0; at < rows_.size(); ++at) {
        if (rows_[at].name != name)
            continue;
        if (rows_[at].checked == checked && rows_[at].enabled == enabled)
            return;
        const bool the_check_moved = rows_[at].checked != checked;
        rows_[at].checked = checked;
        rows_[at].enabled = enabled;
        const QModelIndex at_the_row = index(static_cast<int>(at), 0);
        emit dataChanged(at_the_row, at_the_row,
                         the_check_moved ? QList<int>{CheckedRole, EnabledRole} : QList<int>{EnabledRole});
        return;
    }
}

const MenuRow *MenuModel::find(const std::string &name) const {
    for (const MenuRow &row : rows_) {
        if (row.name == name)
            return &row;
    }
    return nullptr;
}

int MenuModel::rows_in_the_menu(const std::string &menu) const {
    int entries = 0;
    for (const MenuRow &row : rows_) {
        if (row.menu != menu)
            continue;
        entries += 1;
        if (row.separator_before)
            entries += 1;
    }
    return entries;
}

QObject *MenuModel::rows_of_the_menu(const QString &menu) {
    const std::string name = menu.toStdString();
    const auto found = filters_.find(name);
    if (found != filters_.end())
        return found->second;
    QSortFilterProxyModel *filter = new QSortFilterProxyModel(this);
    filter->setSourceModel(this);
    filter->setFilterRole(MenuRole);
    filter->setFilterFixedString(menu);
    filter->setDynamicSortFilter(true);
    filters_[name] = filter;
    return filter;
}

}
}
