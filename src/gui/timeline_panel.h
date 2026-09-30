// 票 15：时间轴**控件**那一半（objectName = mmdm_timeline —— 票 13 的占位在这里被换成真的，
// 没有新起第二份同名的东西）。
//
// 它做三件事（票面第 1 条）：
//   * 显示当前帧 + 它的**精确时刻**（帧号 -> 时刻的唯一实现在 timeline.h 的 frame_time()）；
//   * 逐帧擦洗：滑块与「跳到第 N 帧」走的是**同一条** set_frame()；
//   * 播放/暂停：QTimer 每一滴答推进一帧（playback_timer_interval_ms() = 33ms），
//     推进用的就是数据路径的 TimelineSession::advance()（= go_to(上一帧 + 1)）。
//
// ★ 数据不在这里 ★：帧号 -> 骨/顶点指纹的求值在 gui/timeline.h（无头可验，见 --timeline-dump）。
// 这个控件只负责「把会话算出来的那一帧原样显示出来」；没有会话时它照样能显示帧号/时刻并播放游标
// （装载模型/动作的入口是票 20 的活，本票不发明一条假的装载路径）。
//
// 一条纪律写死在这里：控件**只读**会话（go_to / advance），没有任何写路径 —— 擦洗不写编辑数据、
// 不进撤销栈（票面第 5 条）。这条不是口号：tests/test_15_timeline.py 拿 --timeline-probe 跑一遍
// 真实数据的擦洗，然后断言编辑数据的只读摘要一个字节都没变。
#pragma once

#include "gui/timeline.h"

#include <QtCore/QString>
#include <QtWidgets/QWidget>

#include <functional>
#include <string>

class QLabel;
class QSlider;
class QTimer;
class QToolButton;

namespace mmdm {
namespace gui {

class TimelinePanel : public QWidget {
public:
    explicit TimelinePanel(QWidget *parent = nullptr);
    ~TimelinePanel() override;

    // 关键子控件的 objectName（唯一一份；探针与文档都取这里）。
    static const char *const kSliderName;
    static const char *const kPlayName;
    static const char *const kFrameName;
    static const char *const kTimeName;
    static const char *const kDataName;

    // 挂一个会话（**不拥有**它；调用方保证活到窗口关闭）。start/end 是时间轴的可见范围，
    // initial_frame 是打开时停在哪一帧。
    void attach_session(TimelineSession *session, int start_frame, int end_frame, int initial_frame);
    void detach_session();

    void set_range(int start_frame, int end_frame);
    int start_frame() const { return start_; }
    // ★ 票 36（ii）：end_frame() 现在是**活**范围的末帧（Scene::timeline.end）★
    // 它跟着会话走（sync_range_from_session()，每个 refresh() 都看一次）：编辑让动作变短之后，
    // 播放/擦洗就停在新末帧上，而不是停在**装载记录**上。
    // 票 15 记录过的那条边界语义（"末帧 = 装载记录"）由这里取代 —— 理由与原始输出在
    // docs/build/qt-gui.md §14.9 的更新段与 §19.3；装载记录仍然看得见（load_end_frame()，诊断用）。
    int end_frame() const { return end_; }
    int load_end_frame() const { return load_end_frame_; }   // 装载记录（诊断；编辑之后与 end_frame() 不同）

    // ★ 票 04：**用户那条线**的擦洗通知 ★
    //
    // 滑块被拖动（valueChanged）与播放的每一滴答之后，本控件已经让**同一份会话** go_to/advance 过了；
    // 这个回调只是把"游标换了"这件事告诉调用方（窗口）—— 窗口据此把视口那批字节换成**这一帧**的
    // 蒙皮结果（否则人拖滑块时画面不动：那是票 04 要补的洞）。
    // 纪律：它**不是**命令（不追加命令日志 —— 一次擦洗只是一次视图刷新），也**不**改编辑数据；
    // 程序化的 set_frame() / attach_session() **不**触发它（否则一次命令会多刷一次视口）。
    void set_scrub_callback(std::function<void(int)> callback) { scrub_callback_ = std::move(callback); }

    void set_frame(int frame);            // 擦洗（滑块与代码走同一条路）
    int frame() const { return frame_; }
    void play();                          // 播放：起定时器
    void pause();                         // 暂停：停定时器（游标留在原地）
    void toggle_play();
    bool playing() const { return playing_; }
    void tick();                          // 定时器的一滴答（探针不依赖真实时间，直接调它）

    // 「界面上真的显示的那份数据」的报告（探针原样打出来；期望值由**外面的**测试判）。
    struct Report {
        int frame = 0;
        int start_frame = 0;
        int end_frame = 0;                // **活**范围（跟随会话）
        int load_end_frame = 0;           // 装载记录（诊断；编辑之后两者会不同）
        bool playing = false;
        int interval_ms = 0;
        std::string time_text;            // "5/30"（秒是 frame_time_seconds_text 的 %.17g）
        std::string seconds_text;
        std::string cache;                // "hit" / "miss" / "off" / "none"（没有会话）
        std::string fingerprint;
        std::string bone_sha256;
        std::string vertex_sha256;
        std::string edit_sha256;
        long long edit_records = 0;
        bool has_session = false;
        std::string error;                // 会话报错 / 越界（点名）
        int slider_value = 0;
    };
    const Report &report() const { return report_; }
    QString report_line() const;          // 一行可核对（schema 固定）

private:
    void apply_frame(int frame, bool sync_slider);
    void refresh();
    // ★ 票 36（ii）：把可见范围拉回会话的**活**范围（每个 refresh() 都看一次；变了才动滑块）★
    void sync_range_from_session();

    QSlider *slider_ = nullptr;
    QToolButton *play_button_ = nullptr;
    QLabel *frame_label_ = nullptr;
    QLabel *time_label_ = nullptr;
    QLabel *data_label_ = nullptr;
    QTimer *timer_ = nullptr;
    TimelineSession *session_ = nullptr;
    int start_ = 0;
    int end_ = 0;                     // 活范围（跟随会话）
    int load_end_frame_ = 0;          // 装载记录（诊断）
    int frame_ = 0;
    bool playing_ = false;
    // ★ 票 04：用户擦洗 / 播放之后的那个通知（空 = 没人要；默认空 ⇒ 行为与票 15 一字不差）★
    std::function<void(int)> scrub_callback_;
    Report report_;
};

} // namespace gui
} // namespace mmdm
