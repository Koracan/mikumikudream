// 票 13：主窗口骨架（菜单 / 面板 / 时间轴占位 / 视口占位）与它的**无头冒烟**。
//
// 两条纪律写在代码里（它们是本票验收的依据，也是后面 14～20 不断加控件时的护栏）：
//
//   1) **每个关键控件都有 objectName**，冒烟只按名字找控件（findChild）——
//      不许靠指针、下标或截图：GUI 的胶水要能在无头环境被验证（spec 的 19/20 条用户故事）。
//   2) **关键控件的清单只有一份**（key_widgets()）：控件被删掉、被改名、没挂进布局（尺寸 0）
//      或没进 show() 的可见树，冒烟都会**逐条点名**那个 objectName 并让进程以非零码退出。
//
// 票 13 刻意**不画 3D**：视口当时是一个占位 widget，票 14 已按计划把它换成 QRhiWidget
// （默认 D3D11 + 后端断言，见 src/gui/viewport.h）；时间轴仍是占位（票 15 接擦洗与播放）。
// 这里只要求「骨架真的成树」—— 控件树与 objectName 从票 13 起**一个字都没变**。
#pragma once

#include <QtCore/QString>
#include <QtCore/QVector>
#include <QtWidgets/QMainWindow>

namespace mmdm {
namespace gui {

// 关键控件分两类（判据不同，别混成一种）：
//   Node   = 只要求「按 objectName 找得到」且「有内容」。菜单属于这一类：QMenu 只有在弹出时才
//            被赋予几何，拿它的 width()/height() 做断言等于在断言 Qt 的内部时机，不是断言我们的树。
//   Widget = 找得到 + **可见** + **尺寸非零**。控件建了却没进布局（或没被 show() 带上）会在这里红。
enum class KeyKind { Node, Widget };

struct KeyWidget {
    const char* name;  // objectName —— 冒烟的查找键，也是红的时候点名的东西
    KeyKind kind;
    const char* what;  // 人话：报错文本里告诉人这是哪个控件
};

// 关键控件清单（唯一一份）。冒烟、报错文本、文档都取这里。
const QVector<KeyWidget>& key_widgets();

// 票 14：视口控件的类型（完整定义在 gui/viewport.h；这里只要一个前向声明）。
class Viewport;

// 票 15：时间轴控件的类型（完整定义在 gui/timeline_panel.h）。票 13 的占位换成了它，
// objectName 仍然是 mmdm_timeline（冒烟契约一个字都没变）。
class TimelinePanel;

// 票 13 的主窗口骨架。
class MainWindow : public QMainWindow {
public:
    explicit MainWindow(QWidget* parent = nullptr);

    // 票 14：视口控件（objectName = mmdm_viewport）。返回的就是构造函数里创建的那**一个**控件；
    // 冒烟仍然按 objectName 找（key_widgets() 那份清单一个字都没变），所以改名/改结构照样会红 ——
    // 两者不会漂。为什么不做成 findChild<Viewport*>：本仓不开 AUTOMOC、控件类没有 Q_OBJECT
    // （findChild 的模板参数要求它），直接给指针比再找一次更诚实。
    Viewport* viewport() const { return viewport_; }

    // 票 15：时间轴控件（objectName = mmdm_timeline）。理由同 viewport()：
    // 本仓不开 AUTOMOC、控件类没有 Q_OBJECT，findChild<Viewport*> 过不了静态断言，
    // 直接给指针比再找一次更诚实；冒烟仍然按 objectName 找（key_widgets() 那份清单）。
    TimelinePanel* timeline() const { return timeline_; }

private:
    Viewport* viewport_ = nullptr;
    TimelinePanel* timeline_ = nullptr;
};

// 菜单栏上每个菜单的标题（去掉助记符 &），逗号分隔；没有菜单栏时空串。
QString menu_titles(const QMainWindow& window);

// 无头冒烟（**只读**：不显示窗口、不写文件、不等待输入、不碰求值/物理）。
// 返回空串 = 绿；否则是逐条点名的多行失败文本（缺哪个 objectName / 期望什么 / 实际拿到什么）。
QString smoke_report(const QMainWindow& window);

// 绿的时候打在日志里的那一行一条：每个关键控件一行（objectName [人话]: visible=1 size=WxH / found=1 actions=N）。
// 它和 smoke_report() 走同一套查找逻辑 —— 报告里印出来的就是断言时看的那棵树。
QString widget_dump(const QMainWindow& window);

}  // namespace gui
}  // namespace mmdm
