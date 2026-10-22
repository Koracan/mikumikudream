#include "gui/timeline_panel.h"

#include "gui/i18n.h"

#include <QtCore/QSignalBlocker>
#include <QtCore/QTimer>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QLabel>
#include <QtWidgets/QSlider>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <string>

namespace mmdm {
namespace gui {

const char *const TimelinePanel::kSliderName = "mmdm_timeline_slider";
const char *const TimelinePanel::kPlayName = "mmdm_timeline_play";
const char *const TimelinePanel::kFrameName = "mmdm_timeline_frame";
const char *const TimelinePanel::kTimeName = "mmdm_timeline_time";
const char *const TimelinePanel::kDataName = "mmdm_timeline_data";

namespace {

std::string plain(const QString &text) { return text.toUtf8().toStdString(); }

std::int64_t steady_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

}

TimelinePanel::TimelinePanel(QWidget *parent) : QWidget(parent) {
    setMinimumHeight(96);

    QVBoxLayout *outer = new QVBoxLayout(this);
    outer->setContentsMargins(6, 4, 6, 4);
    outer->setSpacing(2);

    QHBoxLayout *row = new QHBoxLayout();
    row->setSpacing(6);
    play_button_ = new QToolButton(this);
    play_button_->setObjectName(QString::fromUtf8(kPlayName));
    play_button_->setText(i18n::tr("timeline.play"));
    play_button_->setToolTip(i18n::tr("timeline.play_tooltip"));
    row->addWidget(play_button_);

    slider_ = new QSlider(Qt::Horizontal, this);
    slider_->setObjectName(QString::fromUtf8(kSliderName));
    slider_->setRange(start_, end_);
    slider_->setSingleStep(1);
    slider_->setPageStep(10);
    row->addWidget(slider_, 1);

    frame_label_ = new QLabel(this);
    frame_label_->setObjectName(QString::fromUtf8(kFrameName));
    row->addWidget(frame_label_);
    time_label_ = new QLabel(this);
    time_label_->setObjectName(QString::fromUtf8(kTimeName));
    row->addWidget(time_label_);
    outer->addLayout(row);

    data_label_ = new QLabel(this);
    data_label_->setObjectName(QString::fromUtf8(kDataName));
    data_label_->setText(i18n::tr("timeline.hint"));
    outer->addWidget(data_label_);

    timer_ = new QTimer(this);
    // Windows 可合并定时器：整毫秒的请求会被抬到系统时钟栅格。

    timer_->setTimerType(Qt::PreciseTimer);
    timer_->setInterval(beat_interval_ms(kBeatPeriodNs, 0));
    QObject::connect(timer_, &QTimer::timeout, this, [this] {
        tick();
        advance_beat_schedule();
    });
    QObject::connect(play_button_, &QToolButton::clicked, this, [this] { toggle_play(); });
    QObject::connect(slider_, &QSlider::valueChanged, this, [this](int value) {
        if (value == frame_)
            return;
        apply_frame(value, false);
        if (scrub_callback_)
            scrub_callback_(frame_);
    });
    refresh();
}

TimelinePanel::~TimelinePanel() = default;

void TimelinePanel::attach_session(TimelineSession *session, int start_frame, int end_frame, int initial_frame,
                                   bool seek) {
    session_ = session;
    load_end_frame_ = end_frame;
    set_range(start_frame, session != nullptr ? static_cast<int>(session->timeline_end()) : end_frame);
    frame_ = std::max(start_, std::min(end_, initial_frame));
    if (seek)
        apply_frame(frame_, true);
    else
        show_frame(frame_);
    sync_timer();
}

void TimelinePanel::show_frame(int frame) {
    frame_ = std::max(start_, std::min(end_, frame));
    if (slider_ != nullptr && slider_->value() != frame_) {
        const QSignalBlocker blocker(*slider_);
        slider_->setValue(frame_);
    }
    refresh();
}

void TimelinePanel::sync_range_from_session() {
    if (session_ == nullptr)
        return;
    const Scene &scene = session_->scene();
    const int start = static_cast<int>(scene.timeline.start);
    const int end = static_cast<int>(scene.timeline.end);
    if (start == start_ && end == end_)
        return;
    start_ = start;
    end_ = std::max(start_, end);
    if (slider_ != nullptr) {
        const QSignalBlocker blocker(*slider_);
        slider_->setRange(start_, end_);
    }
    frame_ = std::max(start_, std::min(end_, frame_));
}

void TimelinePanel::detach_session() {
    session_ = nullptr;
    frame_ = 0;
    start_ = 0;
    end_ = 0;
    load_end_frame_ = 0;
    playing_ = false;
    if (timer_ != nullptr && timer_->isActive())
        timer_->stop();
    sync_timer();
    if (slider_ != nullptr) {
        const QSignalBlocker blocker(*slider_);
        slider_->setRange(0, 0);
        slider_->setValue(0);
    }
    report_ = Report{};
    refresh();
}

void TimelinePanel::set_range(int start_frame, int end_frame) {
    start_ = start_frame;
    end_ = std::max(start_frame, end_frame);
    if (slider_ != nullptr) {
        //   控件跟上会话，不许反过来：改范围时 Qt 会把越界的值夹回来并发出 valueChanged，那一条接的是
        //   apply_frame（求值到这一帧）。改范围不是"挪游标"，所以这里把信号挡住 —— 推世界是装配的事。
        const QSignalBlocker blocker(*slider_);
        slider_->setRange(start_, end_);
    }
    frame_ = std::max(start_, std::min(end_, frame_));
    refresh();
}

void TimelinePanel::apply_frame(int frame, bool sync_slider) {
    frame_ = std::max(start_, std::min(end_, frame));
    if (sync_slider && slider_ != nullptr && slider_->value() != frame_) {
        const QSignalBlocker blocker(*slider_);
        slider_->setValue(frame_);
    }
    if (session_ != nullptr) {
        const TimelineFrameSample &sample = session_->go_to(static_cast<FrameIndex>(frame_));
        report_.cache = sample.cache;
        report_.identity = sample.identity.text();
        report_.digest = sample.frames.digest;
        report_.bone_sha256 = sample.frames.bone_sha256;
        report_.vertex_sha256 = sample.frames.vertex_sha256;
        report_.edit_identity = sample.edit_identity;
        report_.error = session_->last_error();
    }
    refresh();
}

void TimelinePanel::set_frame(int frame) { apply_frame(frame, true); }

void TimelinePanel::play() {
    playing_ = true;
    sync_timer();
    refresh();
}

void TimelinePanel::pause() {
    playing_ = false;
    sync_timer();
    refresh();
}

void TimelinePanel::toggle_play() {
    if (playing_) {
        pause();
    } else {
        play();
    }
}

void TimelinePanel::sync_timer() {
    if (timer_ == nullptr)
        return;
    const bool wanted = playing_ || resident_beat_ != nullptr;
    if (wanted && !timer_->isActive()) {
        arm_beat_clock();
        timer_->start();
    }
    if (!wanted && timer_->isActive())
        timer_->stop();
}

void TimelinePanel::arm_beat_clock() {
    if (timer_ == nullptr)
        return;
    beat_anchor_ns_ = steady_ns();
    beat_count_ = 0;
    schedule_lag_ms_ = 0;
    timer_->setInterval(beat_interval_ms(beat_due_ns(beat_anchor_ns_, 1), beat_anchor_ns_));
}

void TimelinePanel::advance_beat_schedule() {
    if (timer_ == nullptr)
        return;
    const std::int64_t now_ns = steady_ns();
    const int walked = beat_count_ + 1;
    const std::int64_t due_ns = beat_due_ns(beat_anchor_ns_, walked);
    if (now_ns - due_ns >= kBeatPeriodNs) {
        beat_anchor_ns_ = now_ns - walked * kBeatPeriodNs;
        schedule_lag_ms_ = 0;
    } else {
        schedule_lag_ms_ = beat_schedule_lag_ms(now_ns, due_ns);
    }
    beat_count_ = walked;
    timer_->setInterval(beat_interval_ms(beat_due_ns(beat_anchor_ns_, beat_count_ + 1), now_ns));
}

void TimelinePanel::set_resident_beat(std::function<void()> beat) {
    resident_beat_ = std::move(beat);
    sync_timer();
}

void TimelinePanel::tick() {
    if (!playing_) {
        if (resident_beat_)
            resident_beat_();
        return;
    }
    const int live_end = session_ != nullptr ? static_cast<int>(session_->timeline_end()) : end_;
    if (frame_ >= live_end) {
        pause();
        return;
    }
    if (session_ == nullptr) {
        apply_frame(frame_ + 1, true);
        return;
    }
    const TimelineFrameSample &sample = session_->advance();
    if (!session_->last_error().empty()) {
        report_.error = session_->last_error();
        pause();
        return;
    }
    frame_ = session_->display_frame();
    report_.cache = sample.cache;
    report_.identity = sample.identity.text();
    report_.digest = sample.frames.digest;
    report_.bone_sha256 = sample.frames.bone_sha256;
    report_.vertex_sha256 = sample.frames.vertex_sha256;
    report_.edit_identity = sample.edit_identity;
    report_.error = session_->last_error();
    if (slider_ != nullptr && slider_->value() != frame_) {
        const QSignalBlocker blocker(*slider_);
        slider_->setValue(frame_);
    }
    refresh();
    if (scrub_callback_)
        scrub_callback_(frame_);
}

void TimelinePanel::refresh() {
    sync_range_from_session();
    report_.frame = frame_;
    report_.start_frame = start_;
    report_.end_frame = end_;
    report_.load_end_frame = load_end_frame_;
    report_.playing = playing_;
    report_.interval_ms = nominal_beat_period_ms_text();
    report_.has_session = session_ != nullptr;
    report_.slider_value = slider_ == nullptr ? 0 : slider_->value();
    const FrameTime time = frame_time(static_cast<FrameIndex>(frame_));
    report_.time_text = std::to_string(time.numerator) + "/" + std::to_string(time.denominator);
    report_.seconds_text = frame_time_seconds_text(static_cast<FrameIndex>(frame_), kTimeBaseInteger);
    const std::string seconds_display =
        display_text(frame_time_seconds_value(static_cast<FrameIndex>(frame_), kTimeBaseInteger));
    report_.edit_records = session_ == nullptr ? 0 : session_->edit_records_written();
    if (session_ == nullptr)
        report_.cache = "none";

    if (session_ == nullptr) {
        if (frame_label_ != nullptr)
            frame_label_->setText(i18n::tr("timeline.no_session_short"));
        if (time_label_ != nullptr)
            time_label_->setText(i18n::tr("timeline.no_session_short"));
        if (play_button_ != nullptr)
            play_button_->setText(i18n::tr("timeline.play"));
        if (data_label_ != nullptr) {
            data_label_->setText(i18n::tr("timeline.no_session"));
        }
        return;
    }
    if (frame_label_ != nullptr) {
        frame_label_->setText(i18n::tr("timeline.frame").arg(frame_).arg(start_).arg(end_));
    }
    if (time_label_ != nullptr) {
        time_label_->setText(i18n::tr("timeline.time").arg(seconds_display.c_str()).arg(kTimelineFPS));
    }
    if (play_button_ != nullptr) {
        play_button_->setText(playing_ ? i18n::tr("timeline.pause") : i18n::tr("timeline.play"));
    }
    if (data_label_ != nullptr) {
        if (session_ != nullptr) {
            data_label_->setText(i18n::tr("timeline.data")
                                     .arg(frame_)
                                     .arg(report_.cache.c_str())
                                     .arg(QString::fromStdString(report_.identity)));
        } else {
            data_label_->setText(i18n::tr("timeline.data_no_model").arg(frame_));
        }
    }
}

QString TimelinePanel::report_line() const {
    return QString::fromUtf8("[OK] gui timeline panel: slider=%1 value=%2 frame=%3 start=%4 end=%5 playing=%6 "
                             "interval_ms=%7 beat_count=%8 schedule_lag_ms=%9 time=%10 seconds=%11 cache=%12 "
                             "has_session=%13 edit_records=%14 bone=%15 vertex=%16 digest=%17 error=%18 load_end=%19 "
                             "identity=%20 ")
        .arg(slider_ == nullptr ? 0 : 1)
        .arg(report_.slider_value)
        .arg(report_.frame)
        .arg(report_.start_frame)
        .arg(report_.end_frame)
        .arg(report_.playing ? 1 : 0)
        .arg(QString::fromStdString(report_.interval_ms))
        .arg(beat_count_)
        .arg(schedule_lag_ms_)
        .arg(QString::fromStdString(report_.time_text))
        .arg(QString::fromStdString(report_.seconds_text))
        .arg(QString::fromStdString(report_.cache))
        .arg(report_.has_session ? 1 : 0)
        .arg(static_cast<qlonglong>(report_.edit_records))
        .arg(QString::fromStdString(report_.bone_sha256))
        .arg(QString::fromStdString(report_.vertex_sha256))
        .arg(QString::fromStdString(report_.digest))
        .arg(QString::fromStdString(report_.error))
        .arg(report_.load_end_frame)
        .arg(QString::fromStdString(report_.identity));
}

}
}
