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
        // ★ 票 04：**人**拖动滑块之后告诉窗口一次（窗口据此把视口那批字节换成这一帧的）★
        // 程序化的 set_frame()/attach_session() 不走这里（它们由那条命令自己的 apply_outcome 收尾）。
        if (scrub_callback_) scrub_callback_(frame_);
    });
    refresh();
}

TimelinePanel::~TimelinePanel() = default;

void TimelinePanel::attach_session(TimelineSession *session, int start_frame, int end_frame,
                                   int initial_frame) {
    session_ = session;
    // ★ 票 36（ii）：end_frame 参数是**装载记录**（调用方给了会话刚装载时那个值）★
    // 它是诊断；可见范围取**活**范围（装载这一刻两者相同，编辑之后才会分开 —— 见
    // sync_range_from_session()）。这样"调用方传进来的是记录"这件事再也咬不到播放范围。
    load_end_frame_ = end_frame;
    set_range(start_frame, session != nullptr ? static_cast<int>(session->timeline_end()) : end_frame);
    frame_ = std::max(start_, std::min(end_, initial_frame));
    apply_frame(frame_, /*sync_slider=*/true);
}

// ★ 票 36（ii）：可见范围 = 会话的**活**范围（Scene::timeline 的 start/end）★
//
// 每一次 refresh() 都看一次；只有变了才动（免得每滴答都去碰滑块，也免得和用户抢滑块）。
// 为什么是"每次看"而不是"编辑的时候通知"：控件不该知道"谁改了动作"（那是会话/缝的事），
// 而活范围是会话**现读**的派生量（timeline.h：不存第二份真值）—— 看它就是看真值。
void TimelinePanel::sync_range_from_session() {
    if (session_ == nullptr) return;
    const Scene &scene = session_->scene();
    const int start = static_cast<int>(scene.timeline.start);
    const int end = static_cast<int>(scene.timeline.end);
    if (start == start_ && end == end_) return;
    start_ = start;
    end_ = std::max(start_, end);
    if (slider_ != nullptr) {
        const QSignalBlocker blocker(*slider_);       // 程序改范围时不许弹回去（同 apply_frame 的理由）
        slider_->setRange(start_, end_);
    }
    frame_ = std::max(start_, std::min(end_, frame_));
}

// ★★ 票 07：脱会话 = 控件侧的旧状态**一起**复位 ★★
//
// 为什么这不是"顺手清理"：会话已经空了（`新建工程`），控件还在复述**上一次**的帧号与滑块位置
//（票 04 的探针原文 `[TIMELINE] matched=0 has_session=0`）—— 那正是"控件与结论必须是同一份"的反面：
// 屏幕上那个数不再有任何生产者。于是这里把游标 / 范围 / 装载记录 / 播放状态 / 上一帧的指纹一起清掉，
// 标签改说"没有会话"（refresh() 那一支），判据是 `[TIMELINE] matched=1 has_session=0` 加上
// `[TIMELINE-LIVE]` 行里**活标签**的原文（tests/test_64_window_input_parity.py）。
void TimelinePanel::detach_session() {
    session_ = nullptr;
    frame_ = 0;
    start_ = 0;
    end_ = 0;
    load_end_frame_ = 0;
    playing_ = false;
    if (timer_ != nullptr && timer_->isActive()) timer_->stop();
    if (slider_ != nullptr) {
        const QSignalBlocker blocker(*slider_);   // 复位不是"人拖了滑块"
        slider_->setRange(0, 0);
        slider_->setValue(0);
    }
    report_ = Report{};   // 上一帧的 cache / 指纹 / 错误一个都不留（没有会话 ⇒ cache="none"）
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
    // ★ 票 36（ii）：末尾取**活**范围 ★（不是 attach 时抄下来的装载记录）
    // 删掉末帧的键之后装载记录还停在旧值 ⇒ 播放会跑到**已经没有键的帧**上（用户可见的错）。
    // 「播放到末尾必须暂停（不回绕、不越界）」这条纪律没变 —— 变的只是"末尾"的定义。
    const int live_end = session_ != nullptr ? static_cast<int>(session_->timeline_end()) : end_;
    if (frame_ >= live_end) {
        pause();
        return;
    }
    // ★ 票 04：播放的每一滴答走**数据路径**的 TimelineSession::advance() ★（票面第 3 条）
    // advance() = go_to(会话上一帧 + 1)，并且它自己按**活**范围守住"越过末帧"那条（越了 → 点名 + 不推进）。
    // 会话缺席时（没有装载过东西）控件仍然可以推进它自己的游标 —— 那是票 15 的形状，不变。
    if (session_ == nullptr) {
        apply_frame(frame_ + 1, /*sync_slider=*/true);
        return;
    }
    const TimelineFrameSample &sample = session_->advance();
    if (!session_->last_error().empty()) {
        // 会话拒绝了这一步（越过活末帧）：游标留在原地、**暂停**，并把点名留给 report().error。
        report_.error = session_->last_error();
        pause();
        return;
    }
    frame_ = session_->display_frame();
    report_.cache = sample.cache;
    report_.fingerprint = sample.frames.fingerprint;
    report_.bone_sha256 = sample.frames.bone_sha256;
    report_.vertex_sha256 = sample.frames.vertex_sha256;
    report_.edit_sha256 = sample.edit_sha256;
    report_.error = session_->last_error();
    if (slider_ != nullptr && slider_->value() != frame_) {
        const QSignalBlocker blocker(*slider_);
        slider_->setValue(frame_);
    }
    refresh();
    // ★ 票 04：播放的每一滴答也要把视口那批字节带到这一帧（人看着它动）★
    if (scrub_callback_) scrub_callback_(frame_);
}

void TimelinePanel::refresh() {
    sync_range_from_session();      // ★ 票 36（ii）：可见范围跟着会话的活范围走 ★
    report_.frame = frame_;
    report_.start_frame = start_;
    report_.end_frame = end_;
    report_.load_end_frame = load_end_frame_;
    report_.playing = playing_;
    report_.interval_ms = playback_timer_interval_ms();
    report_.has_session = session_ != nullptr;
    report_.slider_value = slider_ == nullptr ? 0 : slider_->value();
    const FrameTime time = frame_time(static_cast<FrameIndex>(frame_));
    report_.time_text = std::to_string(time.numerator) + "/" + std::to_string(time.denominator);
    report_.seconds_text = frame_time_seconds_text(static_cast<FrameIndex>(frame_), kTimeBaseInteger);
    report_.edit_records = session_ == nullptr ? 0 : session_->edit_records_written();
    if (session_ == nullptr) report_.cache = "none";

    // ★ 票 07：没有会话时**三个标签都直说"没有会话"** —— 不再显示上一次的帧号/时刻/滑块位置
    //（那些数此刻没有任何生产者；判据读的是**活标签**的原文，见 detach_session() 的注释）。★
    if (session_ == nullptr) {
        if (frame_label_ != nullptr) frame_label_->setText(QString::fromUtf8("没有会话"));
        if (time_label_ != nullptr) time_label_->setText(QString::fromUtf8("没有会话"));
        if (play_button_ != nullptr) play_button_->setText(QString::fromUtf8("播放"));
        if (data_label_ != nullptr) {
            data_label_->setText(QString::fromUtf8("没有会话：File → 新建工程 / 导入 PMX · VMD"
                                                   "（时间轴只读会话，没有会话就没有可擦洗的帧）"));
        }
        return;   // 下面那几行（帧号 / 时刻 / 播放按钮 / 数据行）只在有会话时有意义
    }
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
               "bone=%13 vertex=%14 fingerprint=%15 error=%16 load_end=%17 "
               // ★ 票 36（ii）：load_end = **装载记录**的末帧（end 那个是**活**范围）★
               // 放在**最后**：票 15 的解析器只认到 interval_ms，追加字段不会动它。
               )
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
        .arg(QString::fromStdString(report_.error))
        .arg(report_.load_end_frame);
}

}  // namespace gui
}  // namespace mmdm
