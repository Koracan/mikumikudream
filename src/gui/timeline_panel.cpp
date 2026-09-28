// 票 15：时间轴控件的实现（设计理由见 timeline_panel.h）。
#include "gui/timeline_panel.h"

#include <QtCore/QSignalBlocker>
#include <QtCore/QTimer>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QLabel>
#include <QtWidgets/QSlider>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>

#include <algorithm>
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

}  // namespace

TimelinePanel::TimelinePanel(QWidget *parent) : QWidget(parent) {
    // 与票 13 的占位同一个最小高度（冒烟判的是"可见 + 尺寸非零 + 在布局里"，这里不改变那条契约）。
    setMinimumHeight(96);

    QVBoxLayout *outer = new QVBoxLayout(this);
    outer->setContentsMargins(6, 4, 6, 4);
    outer->setSpacing(2);

    QHBoxLayout *row = new QHBoxLayout();
    row->setSpacing(6);
    play_button_ = new QToolButton(this);
    play_button_->setObjectName(QString::fromUtf8(kPlayName));
    play_button_->setText(QString::fromUtf8("播放"));
    play_button_->setToolTip(QString::fromUtf8("播放 / 暂停（每一滴答推进一帧；%1 ms）")
                                 .arg(playback_timer_interval_ms()));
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
    data_label_->setText(QString::fromUtf8("时间轴：拖动滑块逐帧擦洗，或点播放（数据来自求值器，"
                                           "无头出口 --timeline-dump）"));
    outer->addWidget(data_label_);

    timer_ = new QTimer(this);
    timer_->setInterval(playback_timer_interval_ms());   // 33 ms：**只是 Qt 的节拍**，不参与语义
    QObject::connect(timer_, &QTimer::timeout, this, [this] { tick(); });
    QObject::connect(play_button_, &QToolButton::clicked, this, [this] { toggle_play(); });
    QObject::connect(slider_, &QSlider::valueChanged, this, [this](int value) {
        if (value == frame_) return;
        apply_frame(value, /*sync_slider=*/false);   // 拖滑块 = 擦洗（与代码调用同一条路）
    });
    refresh();
}

TimelinePanel::~TimelinePanel() = default;

void TimelinePanel::attach_session(TimelineSession *session, int start_frame, int end_frame,
                                   int initial_frame) {
    session_ = session;
    set_range(start_frame, end_frame);
    frame_ = std::max(start_, std::min(end_, initial_frame));
    apply_frame(frame_, /*sync_slider=*/true);
}

void TimelinePanel::detach_session() {
    session_ = nullptr;
    refresh();
}

void TimelinePanel::set_range(int start_frame, int end_frame) {
    start_ = start_frame;
    end_ = std::max(start_frame, end_frame);
    if (slider_ != nullptr) slider_->setRange(start_, end_);
    frame_ = std::max(start_, std::min(end_, frame_));
    refresh();
}

void TimelinePanel::apply_frame(int frame, bool sync_slider) {
    frame_ = std::max(start_, std::min(end_, frame));
    if (sync_slider && slider_ != nullptr && slider_->value() != frame_) {
        // 程序改帧号时**不要**再被 valueChanged 弹回来（那是同一件事的两条路，会互相咬）。
        const QSignalBlocker blocker(*slider_);
        slider_->setValue(frame_);
    }
    if (session_ != nullptr) {
        const TimelineFrameSample &sample = session_->go_to(static_cast<FrameIndex>(frame_));
        report_.cache = sample.cache;
        report_.fingerprint = sample.frames.fingerprint;
        report_.bone_sha256 = sample.frames.bone_sha256;
        report_.vertex_sha256 = sample.frames.vertex_sha256;
        report_.edit_sha256 = sample.edit_sha256;
        report_.error = session_->last_error();
    }
    refresh();
}

void TimelinePanel::set_frame(int frame) { apply_frame(frame, /*sync_slider=*/true); }

void TimelinePanel::play() {
    playing_ = true;
    if (timer_ != nullptr && !timer_->isActive()) timer_->start();
    refresh();
}

void TimelinePanel::pause() {
    playing_ = false;
    if (timer_ != nullptr && timer_->isActive()) timer_->stop();
    refresh();
}

void TimelinePanel::toggle_play() {
    if (playing_) {
        pause();
    } else {
        play();
    }
}

void TimelinePanel::tick() {
    if (!playing_) return;   // 暂停之后定时器就算漏了一拍也不许推进（游标留在原地）
    if (frame_ >= end_) {
        // 播放到末尾必须**暂停**（不回绕、不越界）—— 与数据路径的 advance() 同一条纪律。
        pause();
        return;
    }
    apply_frame(frame_ + 1, /*sync_slider=*/true);
}

void TimelinePanel::refresh() {
    report_.frame = frame_;
    report_.start_frame = start_;
    report_.end_frame = end_;
    report_.playing = playing_;
    report_.interval_ms = playback_timer_interval_ms();
    report_.has_session = session_ != nullptr;
    report_.slider_value = slider_ == nullptr ? 0 : slider_->value();
    const FrameTime time = frame_time(static_cast<FrameIndex>(frame_));
    report_.time_text = std::to_string(time.numerator) + "/" + std::to_string(time.denominator);
    report_.seconds_text = frame_time_seconds_text(static_cast<FrameIndex>(frame_), kTimeBaseInteger);
    report_.edit_records = session_ == nullptr ? 0 : session_->edit_records_written();
    if (session_ == nullptr) report_.cache = "none";

    if (frame_label_ != nullptr) {
        frame_label_->setText(QString::fromUtf8("帧 %1 / [%2..%3]")
                                  .arg(frame_)
                                  .arg(start_)
                                  .arg(end_));
    }
    if (time_label_ != nullptr) {
        time_label_->setText(QString::fromUtf8("t = %1 s（= %2 帧 / %3 fps）")
                                 .arg(report_.seconds_text.c_str())
                                 .arg(frame_)
                                 .arg(kTimelineFPS));
    }
    if (play_button_ != nullptr) {
        play_button_->setText(playing_ ? QString::fromUtf8("暂停") : QString::fromUtf8("播放"));
    }
    if (data_label_ != nullptr) {
        if (session_ != nullptr) {
            data_label_->setText(QString::fromUtf8("帧 %1：cache=%2 bone=%3 vertex=%4 fingerprint=%5")
                                     .arg(frame_)
                                     .arg(report_.cache.c_str())
                                     .arg(QString::fromStdString(report_.bone_sha256.substr(0, 16)))
                                     .arg(QString::fromStdString(report_.vertex_sha256.substr(0, 16)))
                                     .arg(QString::fromStdString(report_.fingerprint.substr(0, 16))));
        } else {
            data_label_->setText(QString::fromUtf8("帧 %1（没有装载模型：帧号/时刻照样是真的；"
                                                   "数据见 --timeline-dump）")
                                     .arg(frame_));
        }
    }
}

QString TimelinePanel::report_line() const {
    return QString::fromUtf8(
               "[OK] gui timeline panel: slider=%1 value=%2 frame=%3 start=%4 end=%5 playing=%6 "
               "interval_ms=%7 time=%8 seconds=%9 cache=%10 has_session=%11 edit_records=%12 "
               "bone=%13 vertex=%14 fingerprint=%15 error=%16")
        .arg(slider_ == nullptr ? 0 : 1)
        .arg(report_.slider_value)
        .arg(report_.frame)
        .arg(report_.start_frame)
        .arg(report_.end_frame)
        .arg(report_.playing ? 1 : 0)
        .arg(report_.interval_ms)
        .arg(QString::fromStdString(report_.time_text))
        .arg(QString::fromStdString(report_.seconds_text))
        .arg(QString::fromStdString(report_.cache))
        .arg(report_.has_session ? 1 : 0)
        .arg(static_cast<qlonglong>(report_.edit_records))
        .arg(QString::fromStdString(report_.bone_sha256))
        .arg(QString::fromStdString(report_.vertex_sha256))
        .arg(QString::fromStdString(report_.fingerprint))
        .arg(QString::fromStdString(report_.error));
}

}  // namespace gui
}  // namespace mmdm
