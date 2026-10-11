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

    static const char *const kSliderName;
    static const char *const kPlayName;
    static const char *const kFrameName;
    static const char *const kTimeName;
    static const char *const kDataName;

    void attach_session(TimelineSession *session, int start_frame, int end_frame, int initial_frame);
    void detach_session();

    void set_range(int start_frame, int end_frame);
    int start_frame() const { return start_; }
    int end_frame() const { return end_; }
    int load_end_frame() const { return load_end_frame_; }   // 装载记录（诊断；编辑之后与 end_frame() 不同）

    // 纪律：它**不是**命令（不追加命令日志 —— 一次擦洗只是一次视图刷新），也**不**改编辑数据；
    void set_scrub_callback(std::function<void(int)> callback) { scrub_callback_ = std::move(callback); }

    //   常驻那一拍（实时预览）：**没在播放**时这一滴答做的事由窗口说 —— 它同时看得见"这一格是不是实时
    //   预览"、"世界站在哪儿"与"窗口可见不可见"。装了它，节拍器在没播放时也转；卸掉它 ⇒ 停
    //   （导出预览下必停就是这一条）。**同一个 tick 里推帧与常驻互斥**：播放中走推帧那条路，
    //   没播放才轮到它。
    void set_resident_beat(std::function<void()> beat);

    void set_frame(int frame);            // 擦洗（滑块与代码走同一条路）
    int frame() const { return frame_; }
    void play();                          // 播放：起定时器
    void pause();                         // 暂停：停定时器（游标留在原地）
    void toggle_play();
    bool playing() const { return playing_; }
    void tick();                          // 定时器的一滴答（探针不依赖真实时间，直接调它）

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
        //   **身份**：这一帧是哪一帧（帧号 / 预览态 / 会话侧序号 / 条数）。**面板那一行显示的就是它**。
    std::string identity;
    //   它读到的那一帧的**内容摘要**（有就是有、没有就是空）：只进 report_line（诊断那行），
    //   **不**进面板显示的那一行。它不催着谁去算什么：只读那份已经算出来的读数。
    std::string fingerprint;
        std::string bone_sha256;
        std::string vertex_sha256;
        std::string edit_identity;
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
    void sync_range_from_session();
    //   节拍器什么时候转：播放中，或者"常驻那一拍"装着（实时预览下没播放也要往下走）。
    void sync_timer();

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
    std::function<void()> resident_beat_;   // 没播放时的那一拍（空 = 没装：节拍器在没播放时不转）
    std::function<void(int)> scrub_callback_;
    Report report_;
};

} // namespace gui
} // namespace mmdm
