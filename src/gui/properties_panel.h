// 票 03（.scratch/gui-wiring）：**属性面板** —— 选中骨在**当前帧**的位姿（可就地编辑）。
//
// 四条纪律：
//
//   ① **显示的是现读的位姿**：七个数值框里的数来自会话（求值器 + 与 keypose/拖拽**同一份**
//      键空间换算，见 gui/gizmo_session.h 的 pose_fields()）。帧一变 / 选中骨一变，数就变。
//   ② **控件只接线**（ADR-0007）：它不写任何编辑数据。用户在框里敲一个数（editingFinished）
//      或探针把框改掉（commit_field）之后，走的都是**同一条**线：回调 -> shell.cpp 接的
//      一条 AppSession 命令（edit_pose）-> 写回缝。
//   ③ **不新建关键控件**：它粘在 shell.cpp 已经建好的 mmdm_properties_body 上（票 13 的契约
//      一个字都没动），并且把票 01 那个 mmdm_properties_state 标签**留在原处**（[PANEL] 行的判据）。
//   ④ 分量名单只有一份（gui/gizmo_session.h 的 pose_components()）—— 这里的框是按它建的，
//      命令的校验与"换四元数哪一个数"也取它。三处各写一份必然漂。
#pragma once

#include <QtCore/QString>

#include <cstddef>
#include <functional>
#include <map>
#include <string>

// 前向声明（全局作用域：Qt 的类）。
class QDoubleSpinBox;
class QLabel;
class QWidget;

namespace mmdm {
namespace gui {

class AppSession;

class PropertiesPanel {
public:
    // 粘到既有控件上（**不**新建控件；body 的 objectName 仍然是 mmdm_properties_body）。
    explicit PropertiesPanel(QWidget *body);
    ~PropertiesPanel();

    static const char *body_object_name() { return "mmdm_properties_body"; }
    static const char *state_label_object_name() { return "mmdm_properties_state"; }
    // 一个数值框的 objectName（分量名 -> 控件名；唯一一份拼写）。
    static std::string field_object_name(const std::string &component);

    // 把会话**现读**的东西填进控件：状态标签（票 01 那一份）+ 七个数值框 + 位姿说明那一行。
    // 没有选中骨时：框**禁用**、位姿说明那一行点名说清（不是留着上一次的数假装还有效）。
    void refresh(AppSession &session);

    // 「改一个数」：**真的**把那个框改成 value，然后走同一条线（回调 -> 命令）。
    // 返回 false = 没有这样一个框（分量名不认识）—— 这时仍然把请求交给命令那条线去**点名拒绝**
    //（于是"每一条 op 恰好一行命令日志"这条判据在失败路径上也成立）。
    bool commit_field(const std::string &component, double value);

    // 控件这一侧的字据（探针读的就是它们；都是**活控件**上现读的值）。
    struct LiveFields {
        bool has_bone = false;                     // 那些框现在是"有东西可显示"的状态吗（enabled）
        int bone = -1;
        std::string bone_name;
        int frame = -1;
        std::size_t fields = 0;                    // 建出来的数值框个数（= pose_components().size()）
        std::vector<std::pair<std::string, double>> values;   // 按名字现读（与结论逐字可比）
        std::string pose_line;                     // 位姿那一行的**原文**（"骨 #2 '支点' 第 0 帧…"）
        std::string problem;                       // 读不出来时的点名（没选中骨时那一行就是它）
    };
    LiveFields live_fields() const;

    // 回调：改了哪个分量、改成了多少。shell.cpp 接的是 AppSession::edit_pose（**唯一**的写回命令）。
    void set_edit_callback(std::function<void(const std::string &component, double value)> callback) {
        callback_ = std::move(callback);
    }
    bool wired() const { return static_cast<bool>(callback_); }
    // 「控件那条线真的在吗」的对照臂：把回调摘掉（反证用；正常路径不调它）。
    void clear_edit_callback() { callback_ = nullptr; }

private:
    void fire(const std::string &component, double value);
    void build_fields(QWidget *body);
    void set_state_text(const QString &text);

    QWidget *body_ = nullptr;
    QLabel *state_label_ = nullptr;      // 票 01 的那一格（mmdm_properties_state）
    QLabel *pose_label_ = nullptr;       // 位姿那一行（"骨 #2 '支点' 第 0 帧" / "未选中骨"）
    std::map<std::string, QDoubleSpinBox *> fields_;
    std::size_t field_count_ = 0;
    // "控件此刻**显示**的是哪根骨的哪一帧"——这不是会话状态的第二份（那是 refresh() 从会话现读
    // 之后**画在屏幕上**的东西，与数值框里那几个数同一性质）。探针拿它与结论比：
    // 面板没有跟着会话走 ⇒ 这里就对不上（"控件与探针读同一个结论"那条契约）。
    int shown_bone_ = -1;
    std::string shown_bone_name_;
    int shown_frame_ = -1;
    // ★ 票 09 修的一个洞 ★：refresh() 是**程序化**刷新，它不许变成"又发一条命令"。
    //   为什么原来不够：editingFinished 也会在控件**被禁用**（= 失去焦点）时发出来，而 refresh() 在
    //   "没有选中骨"那一支会把七个框 setEnabled(false) —— 于是"选中骨 -> 清空选择"的那条路
    //   （票 09 的「物理预览」会重建会话 ⇒ 选择清空）会凭空发一条 edit_pose 命令：命令日志长
    //   **两行**、结论被覆盖成那一条改数（票 01 的"每条 trigger 恰好一行"当场红）。
    //   这不是新的判据，是既有契约（"程序化改动不发命令"）在那个洞上的补齐。
    bool refreshing_ = false;
    std::function<void(const std::string &, double)> callback_;
};

}  // namespace gui
}  // namespace mmdm
