#pragma once

#include "gui_next/action_table.h"

#include <QtCore/QAbstractListModel>
#include <QtCore/QHash>
#include <QtCore/QString>

#include <map>
#include <string>
#include <vector>

class QSortFilterProxyModel;

namespace mmdm {
namespace gui {

//   One row of this window's menus as the QML menu shows it: the stable name it answers to, the menu it stands in, the
//   words this language gives it, and the three cells the session answers.
struct MenuRow {
    std::string name;
    std::string menu;
    std::string label;
    std::string status_tip;
    std::string shortcut_text;
    bool checkable = false;
    bool checked = false;
    bool enabled = true;
    bool separator_before = false;
};

//   The menu table read once, and the two cells that move (the tick and whether a row can act). One menu is one
//   filtered view of this table, so the four menus and the rows inside them have one home.
class MenuModel : public QAbstractListModel {
    Q_OBJECT
  public:
    enum Role {
        NameRole = Qt::UserRole + 1,
        MenuRole,
        LabelRole,
        StatusTipRole,
        ShortcutRole,
        CheckableRole,
        CheckedRole,
        EnabledRole,
        SeparatorBeforeRole,
    };

    explicit MenuModel(QObject *parent = nullptr);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role) const override;
    QHash<int, QByteArray> roleNames() const override;

    void build_from_the_table();
    void retranslate();
    void set_the_cells(const std::string &name, bool checked, bool enabled);

    const MenuRow *find(const std::string &name) const;
    int rows_in_the_menu(const std::string &menu) const;
    Q_INVOKABLE QObject *rows_of_the_menu(const QString &menu);

  private:
    std::vector<MenuRow> rows_;
    std::map<std::string, QSortFilterProxyModel *> filters_;
};

}
}
