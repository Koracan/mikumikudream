#pragma once

#include <QtCore/QString>
#include <QtWidgets/QTreeWidget>

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

class QTreeWidgetItem;

namespace mmdm {
namespace gui {

class AppSession;

class OutlinerPanel {
  public:
    explicit OutlinerPanel(QTreeWidget *tree);

    struct Row {
        int row = 0;
        int bone = -1;
        std::string name;
        std::string kind;
    };
    static std::vector<Row> list_rows(AppSession &session);
    static const char *object_name() { return "mmdm_outliner_tree"; }

    void refresh(AppSession &session);

    bool activate_row(int row);

    int rows_in_widget() const;
    int selected_row() const;
    int selected_bone() const;
    std::string selected_name() const;
    bool row_matches(int row) const;

    void set_row_callback(std::function<void(int bone)> callback) { callback_ = std::move(callback); }
    bool wired() const { return static_cast<bool>(callback_); }

    static int bone_for_row(int row) { return row <= 0 ? -1 : row - 1; }

  private:
    int row_of_item(const QTreeWidgetItem *item) const;
    void notify_row(int row);

    QTreeWidget *tree_ = nullptr;
    bool updating_ = false;
    std::function<void(int)> callback_;
};

}
}
