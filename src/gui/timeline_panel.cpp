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

//   日程上的三个时刻（锚 / 到点 / 现在）都是**整数纳秒**：单调钟的纳秒计数（墙钟会被对时挪走，
//   对"欠了多少"这件事没有意义）。
std::int64_t steady_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(
               std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

}  // namespace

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
    //   缺省的 CoarseTimer 在 Windows 上是"可合并定时器"：整毫秒的请求会被抬到系统时钟栅格
    //   （本机 15.625ms）的整数倍上，于是响的时刻不是日程上的时刻。
    timer_->setTimerType(Qt::PreciseTimer);
    timer_->setInterval(beat_interval_ms(kBeatPeriodNs, 0));   // 起拍前的缺省值：一格名义周期（起锚时按日程重设）
    QObject::connect(timer_, &QTimer::timeout, this, [this] {
        tick();
        //   日程在**这一拍干完活之后**推进：这一拍自己花掉的时间算进日程落后里（不是凭空吃掉），
        //   而探针那种直接连调 tick() 的手动走拍不推日程（否则那 n 拍会把日程推到未来好几秒）。
        advance_beat_schedule();
    });
    QObject::connect(play_button_, &QToolButton::clicked, this, [this] { toggle_play(); });
    QObject::connect(slider_, &QSlider::valueChanged, this, [this](int value) {
        if (value == frame_) return;
        apply_frame(value, /*sync_slider=*/false);   // 拖滑块 = 擦洗（与代码调用同一条路）
        if (scrub_callback_) scrub_callback_(frame_);
    });
    refresh();
}

TimelinePanel::~TimelinePanel() = default;

void TimelinePanel::attach_session(TimelineSession *session, int start_frame, int end_frame,
                                   int initial_frame) {
    session_ = session;
    load_end_frame_ = end_frame;
    set_range(start_frame, session != nullptr ? static_cast<int>(session->timeline_end()) : end_frame);
    frame_ = std::max(start_, std::min(end_, initial_frame));
    apply_frame(frame_, /*sync_slider=*/true);
    sync_timer();
}

// 为什么是"每次看"而不是"编辑的时候通知"：控件不该知道"谁改了动作"（那是会话/缝的事），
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

// 为什么这不是"顺手清理"：会话已经空了（`新建工程`），控件还在复述**上一次**的帧号与滑块位置
void TimelinePanel::detach_session() {
    session_ = nullptr;
    frame_ = 0;
    start_ = 0;
    end_ = 0;
    load_end_frame_ = 0;
    playing_ = false;
    if (timer_ != nullptr && timer_->isActive()) timer_->stop();
    sync_timer();   // 没有会话 ⇒ 停（常驻那一拍也一样：没有会话就没有世界可以走）
    if (slider_ != nullptr) {
        const QSignalBlocker blocker(*slider_);   // 复位不是"人拖了滑块"
        slider_->setRange(0, 0);
        slider_->setValue(0);
    }
    report_ = Report{};   // 上一帧的 cache / 摘要 / 错误一个都不留（没有会话 ⇒ cache="none"）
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

void TimelinePanel::set_frame(int frame) { apply_frame(frame, /*sync_slider=*/true); }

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

//   节拍器开合的**唯一**一处：播放中要转（推帧），装了常驻那一拍也要转（实时预览下没播放时续走世界）。
//   不装常驻那一拍 ⇒ 与从前逐字相同：没播放就不转。
//   「不追补」就落在这里：节拍器漏掉的滴答（卡了 / 窗口不可见那一段 / 最小化那一段）**不会被补回来**，
//   每一拍只走一拍 —— 落后的现实时间丢掉，步长绝不放大。
void TimelinePanel::sync_timer() {
    if (timer_ == nullptr) return;
    //   常驻那一拍**不**看控件自己有没有挂上会话：挂上是"有人点名要外观"那一步的事（窗口的命令路 /
    //   端口点名那条收尾），而常驻循环属于会话与窗口 —— 装它的那一刻由窗口说了算，它自己每一拍都会
    //   先问一遍"这一拍该不该走"。
    const bool wanted = playing_ || resident_beat_ != nullptr;
    if (wanted && !timer_->isActive()) {
        arm_beat_clock();   // 每一次真的开动节拍器都重新起锚：上一段停掉的那点时间不欠、也不补
        timer_->start();
    }
    if (!wanted && timer_->isActive()) timer_->stop();
}

//   起锚：第 1 拍 = 锚 + 一格名义周期；日子从这一刻重新算（已走拍数也从头数）。
void TimelinePanel::arm_beat_clock() {
    if (timer_ == nullptr) return;
    beat_anchor_ns_ = steady_ns();
    beat_count_ = 0;
    schedule_lag_ms_ = 0;
    timer_->setInterval(beat_interval_ms(beat_due_ns(beat_anchor_ns_, 1), beat_anchor_ns_));
}

//   这一拍走完了：先把它记进日程（第几号 + 它迟到多少），再交出下一次的间隔。
//
//   落后到**一整格**时把日程重锚到"现在"：欠账丢掉，下一拍还只等一格名义周期 —— 绝不连发
//   （补回来的形状就是"事件循环被占住之后忽然快一阵"）。重锚只挪锚，不重置拍号：已走拍数那一格
//   数的是钟真的走了几拍，不是"这条日程从哪开始"。
void TimelinePanel::advance_beat_schedule() {
    if (timer_ == nullptr) return;
    const std::int64_t now_ns = steady_ns();
    const int walked = beat_count_ + 1;
    const std::int64_t due_ns = beat_due_ns(beat_anchor_ns_, walked);
    if (now_ns - due_ns >= kBeatPeriodNs) {
        beat_anchor_ns_ = now_ns - walked * kBeatPeriodNs;   // 第 walked 拍就落在"现在"这一格上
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
        //   没在播放：这一拍轮到常驻那一半（实时预览下续走世界）。推帧那一半在下面那条路上，
        //   同一个 tick 里只有一件 —— 推帧本身已经把那一帧的物理量带上了，两件都做会走两遍。
        if (resident_beat_) resident_beat_();
        return;
    }
    const int live_end = session_ != nullptr ? static_cast<int>(session_->timeline_end()) : end_;
    if (frame_ >= live_end) {
        pause();
        return;
    }
    if (session_ == nullptr) {
        apply_frame(frame_ + 1, /*sync_slider=*/true);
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
    if (scrub_callback_) scrub_callback_(frame_);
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
    //   上面那一格是**读数**（探针按它判，逐位往返）；标签是给人看的，所以这里另走显示那条格式化 ——
    //   值仍然是 frame_time_seconds_value 那一个（一处算值、两处格式化）。
    const std::string seconds_display =
        display_text(frame_time_seconds_value(static_cast<FrameIndex>(frame_), kTimeBaseInteger));
    report_.edit_records = session_ == nullptr ? 0 : session_->edit_records_written();
    if (session_ == nullptr) report_.cache = "none";

    if (session_ == nullptr) {
        if (frame_label_ != nullptr) frame_label_->setText(i18n::tr("timeline.no_session_short"));
        if (time_label_ != nullptr) time_label_->setText(i18n::tr("timeline.no_session_short"));
        if (play_button_ != nullptr) play_button_->setText(i18n::tr("timeline.play"));
        if (data_label_ != nullptr) {
            data_label_->setText(i18n::tr("timeline.no_session"));
        }
        return;   // 下面那几行（帧号 / 时刻 / 播放按钮 / 数据行）只在有会话时有意义
    }
    if (frame_label_ != nullptr) {
        frame_label_->setText(i18n::tr("timeline.frame")
                                  .arg(frame_)
                                  .arg(start_)
                                  .arg(end_));
    }
    if (time_label_ != nullptr) {
        time_label_->setText(i18n::tr("timeline.time")
                                 .arg(seconds_display.c_str())
                                 .arg(kTimelineFPS));
    }
    if (play_button_ != nullptr) {
        play_button_->setText(playing_ ? i18n::tr("timeline.pause") : i18n::tr("timeline.play"));
    }
    if (data_label_ != nullptr) {
        if (session_ != nullptr) {
            //   这一行显示的是**身份**（这一帧是哪一帧），不是内容摘要：
            //   它与"..算没算过那几个哈希"无关，于是常驻那一拍上面板重画不再催着谁去算一份摘要。
            data_label_->setText(i18n::tr("timeline.data")
                                     .arg(frame_)
                                     .arg(report_.cache.c_str())
                                     .arg(QString::fromStdString(report_.identity)));
        } else {
            data_label_->setText(i18n::tr("timeline.data_no_model")
                                     .arg(frame_));
        }
    }
}

QString TimelinePanel::report_line() const {
    //   钟自己的三个数挨着：名义节拍周期 / 已走拍数 / 日程落后（后两个现问钟要，见 beat_count()）。
    return QString::fromUtf8(
               "[OK] gui timeline panel: slider=%1 value=%2 frame=%3 start=%4 end=%5 playing=%6 "
               "interval_ms=%7 beat_count=%8 schedule_lag_ms=%9 time=%10 seconds=%11 cache=%12 "
               "has_session=%13 edit_records=%14 bone=%15 vertex=%16 digest=%17 error=%18 load_end=%19 "
               "identity=%20 "
               )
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

}  // namespace gui
}  // namespace mmdm
