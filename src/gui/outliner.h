// 票 03（.scratch/gui-wiring）：**大纲面板**（模型 → 骨骼两级）。
//
// 三条纪律（与票 13/15 同一条形状）：
//
//   ① **不新建控件**：它粘在 shell.cpp 已经建好的那一棵 QTreeWidget 上（objectName =
//      mmdm_outliner_tree，票 13 的键位契约**一个字都没动**）。于是"大纲真的列了东西"这件事
//      仍然被冒烟的那一条（visible + 尺寸非零 + 在布局里）看着。
//   ② **行是现读会话的**：行清单 = 1 个模型 + N 根骨（N 从会话的 Scene 现读，**不是**缓存的一份
//      名单）。会话换了（新建 / 导入 / 打开工程）之后，行跟着变。
//   ③ **点一行 = 一条命令**（ADR-0007）：控件这条线只把"用户点了第几行"交给回调，回调是
//      shell.cpp 接上去的一条 AppSession 命令（select_bone / select_model）。控件自己**不**改
//      会话状态 —— 反证 B（"只改控件状态、不进会话结论"）就钉在这一条上。
//
// 行的映射（**唯一一份**，控件与探针都读它）：
//   行 0        = 模型（选中它 = 骨的选择清空：selected_bone = -1）
//   行 r (r>=1) = 骨 r-1
// 于是"行数 = 1 + N"与"点第 r 行 ⇒ 会话选中骨 r-1"是同一句话的两种说法。
#pragma once

#include <QtCore/QString>
#include <QtWidgets/QTreeWidget>

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

// 前向声明（在全局作用域：Qt 的类，不是 mmdm::gui 里的同名类型）。
class QTreeWidgetItem;

namespace mmdm {
namespace gui {

class AppSession;

class OutlinerPanel {
public:
    // 粘到既有控件上（**不**新建控件；objectName 仍然是 mmdm_outliner_tree）。
    explicit OutlinerPanel(QTreeWidget *tree);

    // 一行（现读会话：名字与类型都从会话那一份 Scene 来）。
    struct Row {
        int row = 0;
        int bone = -1;             // -1 = 模型那一行
        std::string name;
        std::string kind;          // "PMX 模型" / "骨"
    };
    // 行清单（**唯一一份**）—— 行数 = 1 + 骨数。
    // 参数是**非 const** 的 AppSession：行的名字与骨数是从那份会话里**现读**的（借出来的是可变的
    // 那一份 —— 这条路上一个字节都不写）。
    static std::vector<Row> list_rows(AppSession &session);
    static const char *object_name() { return "mmdm_outliner_tree"; }

    // 把会话**现读**的行填进控件（程序化改动不触发回调：那会变成"刷新 -> 命令 -> 刷新"的环）。
    void refresh(AppSession &session);

    // 「点第 row 行」：真的把控件那一行设成当前行 ⇒ 控件自己的信号 ⇒ 回调 ⇒ 一条命令。
    // 返回 false = 控件里没有这一行（调用方**点名**拒绝，不许静默）。
    bool activate_row(int row);

    // 控件这一侧的字据（探针读的就是它们；都是**活控件**上现读的，不是本类算的）。
    int rows_in_widget() const;          // QTreeWidget::topLevelItemCount()
    int selected_row() const;            // 当前行号（-1 = 没有）
    int selected_bone() const;           // 当前行 -> 骨下标（-1 = 模型行 / 没有行）
    std::string selected_name() const;   // 当前行的文本
    bool row_matches(int row) const;     // 活控件里第 row 行真的存在吗

    // 回调：点了一行（-1 = 模型那一行）。shell.cpp 接的是两条 AppSession 命令。
    void set_row_callback(std::function<void(int bone)> callback) { callback_ = std::move(callback); }
    bool wired() const { return static_cast<bool>(callback_); }

    // 行 -> 骨（**唯一**一份映射；测试与探针按它算期望值）。
    static int bone_for_row(int row) { return row <= 0 ? -1 : row - 1; }

private:
    // 控件里的第几行（**唯一**一份：当前行与"点第 k 行"都走它）。-1 = 不在树里。
    int row_of_item(const QTreeWidgetItem *item) const;
    // 这一下交给**同一条**线（回调 -> 一条命令）—— 信号那一路与 activate_row 那一路都走它。
    void notify_row(int row);

    QTreeWidget *tree_ = nullptr;
    bool updating_ = false;               // true = 这次改动是程序化的（不触发回调）
    std::function<void(int)> callback_;
};

}  // namespace gui
}  // namespace mmdm
