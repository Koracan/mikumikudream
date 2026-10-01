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
        int bone = -1;             // -1 = 模型那一行
        std::string name;
        std::string kind;          // "PMX 模型" / "骨"
    };
    static std::vector<Row> list_rows(AppSession &session);
    static const char *object_name() { return "mmdm_outliner_tree"; }

    void refresh(AppSession &session);

    // 返回 false = 控件里没有这一行（调用方**点名**拒绝，不许静默）。
    bool activate_row(int row);

    int rows_in_widget() const;          // QTreeWidget::topLevelItemCount()
    int selected_row() const;            // 当前行号（-1 = 没有）
    int selected_bone() const;           // 当前行 -> 骨下标（-1 = 模型行 / 没有行）
    std::string selected_name() const;   // 当前行的文本
    bool row_matches(int row) const;     // 活控件里第 row 行真的存在吗

    void set_row_callback(std::function<void(int bone)> callback) { callback_ = std::move(callback); }
    bool wired() const { return static_cast<bool>(callback_); }

    static int bone_for_row(int row) { return row <= 0 ? -1 : row - 1; }

private:
    int row_of_item(const QTreeWidgetItem *item) const;
    void notify_row(int row);

    QTreeWidget *tree_ = nullptr;
    bool updating_ = false;               // true = 这次改动是程序化的（不触发回调）
    std::function<void(int)> callback_;
};

}  // namespace gui
}  // namespace mmdm
