#pragma once

#include "session/timeline.h"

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

    //   seek=false：只让游标那一格跟上，不把世界推到这一帧（推世界是装配的事，不是控件的事）。
    void attach_session(TimelineSession *session, int start_frame, int end_frame, int initial_frame, bool seek = true);
    void show_frame(int frame);
    //   已经挂在这一份会话上时，"游标跟上"只是移游标：重挂会再走一次 set_range / sync_timer，那不是移游标。
    bool attached_to(const TimelineSession *session) const { return session_ == session; }
    void detach_session();

    void set_range(int start_frame, int end_frame);
    int start_frame() const { return start_; }
    int end_frame() const { return end_; }
    int load_end_frame() const { return load_end_frame_; }

    void set_scrub_callback(std::function<void(int)> callback) { scrub_callback_ = std::move(callback); }

    void set_resident_beat(std::function<void()> beat);

    void set_frame(int frame);
    int frame() const { return frame_; }
    void play();
    void pause();
    void toggle_play();
    bool playing() const { return playing_; }
    void tick();

    int schedule_lag_ms() const { return schedule_lag_ms_; }
    int beat_count() const { return beat_count_; }

    struct Report {
        int frame = 0;
        int start_frame = 0;
        int end_frame = 0;
        int load_end_frame = 0;
        bool playing = false;
        std::string interval_ms;
        std::string time_text;
        std::string seconds_text;
        std::string cache;
        std::string identity;
        std::string digest;
        std::string bone_sha256;
        std::string vertex_sha256;
        std::string edit_identity;
        long long edit_records = 0;
        bool has_session = false;
        std::string error;
        int slider_value = 0;
    };
    const Report &report() const { return report_; }
    QString report_line() const;

  private:
    void apply_frame(int frame, bool sync_slider);
    void refresh();
    void sync_range_from_session();
    void sync_timer();
    void arm_beat_clock();
    void advance_beat_schedule();

    QSlider *slider_ = nullptr;
    QToolButton *play_button_ = nullptr;
    QLabel *frame_label_ = nullptr;
    QLabel *time_label_ = nullptr;
    QLabel *data_label_ = nullptr;
    QTimer *timer_ = nullptr;
    TimelineSession *session_ = nullptr;
    int start_ = 0;
    int end_ = 0;
    int load_end_frame_ = 0;
    int frame_ = 0;
    bool playing_ = false;
    std::function<void()> resident_beat_;
    std::int64_t beat_anchor_ns_ = 0;
    int beat_count_ = 0;
    int schedule_lag_ms_ = 0;
    std::function<void(int)> scrub_callback_;
    Report report_;
};

}
}
