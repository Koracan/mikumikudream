#include "gui/window.h"

#include "gui/curve_section.h"
#include "gui/language.h"

#include "io/data_sink_text.h"
#include "operators/calls.h"
#include "operators/row_model.h"
#include "operators/values.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <ctime>
#endif

namespace mmdm {
namespace gui {
namespace {

class StateReadingSink : public io::TextSink {
  public:
    bool dirty() const { return dirty_; }

    void key(std::string_view name) override {
        io::TextSink::key(name);
        key_ = name;
    }

    void truth(bool value) override {
        io::TextSink::truth(value);
        if (key_ == "dirty")
            dirty_ = value;
    }

  private:
    std::string_view key_;
    bool dirty_ = false;
};

//   The cells two rows of the publish table share: the rows of the table with the selection they are drawn with, and the
//   playhead the clock moves between two scopes.
bool rows_moved(const TheProjection &was, const TheProjection &now) {
    return was.rows != now.rows || was.marked != now.marked || was.main != now.main ||
           was.selected_keys != now.selected_keys;
}

bool playhead_moved(const TheProjection &was, const TheProjection &now) {
    return rows_moved(was, now) || was.start_frame != now.start_frame || was.max_key_frame != now.max_key_frame ||
           was.fps != now.fps || was.playhead != now.playhead || was.playing != now.playing;
}

bool display_moved(const TheProjection &was, const TheProjection &now) {
    return was.gizmo != now.gizmo || was.grid != now.grid || was.axes != now.axes || was.overlay != now.overlay;
}

bool physics_moved(const TheProjection &was, const TheProjection &now) { return was.physics != now.physics; }

bool attached_moved(const TheProjection &was, const TheProjection &now) { return was.attached != now.attached; }

bool preview_moved(const TheProjection &was, const TheProjection &now) { return was.preview != now.preview; }

bool history_moved(const TheProjection &was, const TheProjection &now) {
    return was.can_undo != now.can_undo || was.can_redo != now.can_redo;
}

}

const std::vector<MainWindow::ThePublish> &MainWindow::publish_table() {
    static const std::vector<ThePublish> rows = {
        {"title", [](const TheProjection &was, const TheProjection &now) { return was.title != now.title; },
         &MainWindow::tell_title},
        {"status", [](const TheProjection &was, const TheProjection &now) { return was.status != now.status; },
         &MainWindow::tell_status},
        {"help", [](const TheProjection &was, const TheProjection &now) { return was.help != now.help; },
         &MainWindow::tell_help},
        {"language", [](const TheProjection &was, const TheProjection &now) { return was.language != now.language; },
         &MainWindow::tell_language},
        {"panels",
         [](const TheProjection &was, const TheProjection &now) {
             return was.viewport_shown != now.viewport_shown || was.timeline_shown != now.timeline_shown ||
                    was.structure_shown != now.structure_shown || was.properties_shown != now.properties_shown ||
                    was.console_shown != now.console_shown || was.help_shown != now.help_shown;
         },
         &MainWindow::tell_panels},
        {"display", display_moved, &MainWindow::tell_display},
        {"physics", physics_moved, &MainWindow::tell_physics},
        {"attached", attached_moved, &MainWindow::tell_attached},
        {"preview", preview_moved, &MainWindow::tell_preview},
        {"history", history_moved, &MainWindow::tell_history},
        {"rows", rows_moved, &MainWindow::tell_rows},
        {"timeline", playhead_moved, &MainWindow::tell_timeline},
        {"readings",
         [](const TheProjection &was, const TheProjection &now) {
             return was.state_reading != now.state_reading || was.properties_reading != now.properties_reading;
         },
         &MainWindow::tell_readings},
        {"curve", [](const TheProjection &was, const TheProjection &now) { return was.curve != now.curve; },
         &MainWindow::tell_curve},
    };
    return rows;
}

//   The whole projection of this instant: every fact the scene shows, read from the three values the session stands on,
//   from the language this run speaks, and from the two cells this window owns. The two readings are the door's answer
//   about those same values, so no cell here is a conclusion of the window's own.
TheProjection MainWindow::projection_now() {
    TheProjection now;
    const session::Session &the = host_.session();
    const values::RowModel &rows = operators::rows_of(the.edit());

    for (const values::Row &row : rows.rows) {
        TheProjection::Row one;
        one.identity = row.identity;
        one.name = row.name;
        one.parent = row.parent;
        one.indent = row.level;
        one.kind = values::row_class_of(row);
        one.aggregate = values::row_is_aggregate(row);
        for (const FrameIndex frame : row.key_frames)
            one.keys.push_back(static_cast<int>(frame));
        now.rows.push_back(std::move(one));
    }
    const values::SelectionRows selected = values::selection_rows_of(the.edit(), the.view().selection(), rows);
    now.marked = selected.members;
    now.main = selected.main;
    now.selected_keys = the.view().selection().keys;
    now.curve = curve_reading_now();

    const TimelineValue &timeline = the.edit().project().timeline();
    now.start_frame = static_cast<int>(timeline.start_frame());
    now.max_key_frame = static_cast<int>(operators::max_key_frame(the.edit()));
    now.fps = the.edit().fps();
    now.playhead = static_cast<int>(the.view().cursor());
    now.playing = the.view().playing();

    now.gizmo = the.view().display().gizmo;
    now.grid = the.view().display().grid;
    now.axes = the.view().display().axes;
    now.overlay = the.view().overlay();
    now.physics = the.edit().project().session().physics;
    now.attached = the.view().attached();
    now.preview = the.view().preview();
    now.can_undo = undo_is_available(the.history());
    now.can_redo = redo_is_available(the.history());

    const session::AppViewFlags &panels = the.view().panels();
    now.viewport_shown = panels.viewport;
    now.timeline_shown = panels.timeline;
    now.structure_shown = panels.structure;
    now.properties_shown = panels.properties;
    now.console_shown = panels.console;
    now.help_shown = panels.help;

    now.language = language_code(language());
    now.help = help_text_;
    //   The status line is the session's readings and nothing else: what this window has to say is a row of its own stack.
    now.status = status_text();

    StateReadingSink state_sink;
    io::TextSink properties_sink;
    const auto state_error = host_.call(operators::op::state{}, state_sink);
    if (!state_error)
        now.state_reading = state_sink.take();
    const bool dirty = !state_error && state_sink.dirty();
    const auto selection_error = host_.call(operators::op::properties{}, properties_sink);
    if (!selection_error)
        now.properties_reading = properties_sink.take();
    now.title = (mmdm::gui::tr("window.title") + (dirty ? QString::fromUtf8(" *") : QString())).toStdString();
    return now;
}

//   One cell told to the scene, and the record of what it now shows written in the same place: a cell a row never tells
//   stays at the value the scene was last told, which is what makes the self-test's whole-projection compare able to name
//   a row that never says so. The record is written before the scene is told, because a binding the tell re-runs reads
//   that record: a signal sent first would hand every reader the cell from before the move.
void MainWindow::tell_title(const TheProjection &, const TheProjection &now) {
    published_.title = now.title;
    emit title_text_changed();
    if (window_ != nullptr)
        window_->setTitle(QString::fromStdString(now.title));
}

void MainWindow::tell_status(const TheProjection &, const TheProjection &now) {
    published_.status = now.status;
    emit status_text_changed();
}

void MainWindow::tell_help(const TheProjection &, const TheProjection &now) {
    published_.help = now.help;
    emit help_text_changed();
}

void MainWindow::tell_language(const TheProjection &, const TheProjection &now) {
    published_.language = now.language;
    translate_scene();
    rows_model_->retranslate();
    structure_->retranslate();
    time_view_->retranslate();
    properties_->retranslate();
    emit language_changed();
    emit export_popup_changed();
}

void MainWindow::tell_panels(const TheProjection &, const TheProjection &now) {
    published_.viewport_shown = now.viewport_shown;
    published_.timeline_shown = now.timeline_shown;
    published_.structure_shown = now.structure_shown;
    published_.properties_shown = now.properties_shown;
    published_.console_shown = now.console_shown;
    published_.help_shown = now.help_shown;
    emit panels_changed();
}

void MainWindow::tell_display(const TheProjection &, const TheProjection &now) {
    published_.gizmo = now.gizmo;
    published_.grid = now.grid;
    published_.axes = now.axes;
    published_.overlay = now.overlay;
    emit display_changed();
}

void MainWindow::tell_physics(const TheProjection &, const TheProjection &now) {
    published_.physics = now.physics;
    emit physics_changed();
}

void MainWindow::tell_attached(const TheProjection &, const TheProjection &now) {
    published_.attached = now.attached;
    emit attached_changed();
}

void MainWindow::tell_preview(const TheProjection &, const TheProjection &now) {
    published_.preview = now.preview;
    emit preview_changed();
}

void MainWindow::tell_history(const TheProjection &, const TheProjection &now) {
    published_.can_undo = now.can_undo;
    published_.can_redo = now.can_redo;
    emit history_changed();
}

void MainWindow::tell_rows(const TheProjection &, const TheProjection &now) {
    const values::RowModel &rows = operators::rows_of(host_.session().edit());
    rows_model_->show_rows(rows, now.marked, now.main, now.selected_keys);
    structure_->show_rows(rows, now.marked, now.main);
    published_.rows = now.rows;
    published_.marked = now.marked;
    published_.main = now.main;
    //   The key set is a cell of this same publish row: the row delegates paint their keys red from it, so a publish that
    //   forgot to take it would leave a key red after the set was emptied.
    published_.selected_keys = now.selected_keys;
}

void MainWindow::tell_timeline(const TheProjection &was, const TheProjection &now) {
    //   The playback is a cell of this row and not a row of its own: the record this row writes is the one the caller
    //   compared against, so the value from before the write is kept here and the signal is said only when it moved.
    const bool played = was.playing;
    time_view_->set_marked(now.marked, now.main);
    time_view_->show_rows(now.start_frame, now.max_key_frame, now.playhead, now.playing, now.fps);
    if (CurveSection *section = curve())
        section->show_cursor(now.playhead);
    published_.start_frame = now.start_frame;
    published_.max_key_frame = now.max_key_frame;
    published_.fps = now.fps;
    published_.playhead = now.playhead;
    published_.playing = now.playing;
    if (played != now.playing)
        emit playing_changed();
}

void MainWindow::tell_readings(const TheProjection &, const TheProjection &now) {
    published_.state_reading = now.state_reading;
    published_.properties_reading = now.properties_reading;
    if (!now.properties_shown)
        return;
    properties_->refresh(now.state_reading, now.properties_reading);
}

MainWindow::PublishTiming MainWindow::publish_timing() const {
    PublishTiming timing;
    timing.publishes = publishes_;
    timing.scopes = scopes_;
    timing.notifies = notifies_;
    timing.samples = publish_samples_;
    timing.last_us = publish_us_last_;
    std::vector<long long> samples = publish_samples_us();
    if (!samples.empty()) {
        std::sort(samples.begin(), samples.end());
        const std::size_t last = samples.size() - 1;
        const std::size_t p95 = static_cast<std::size_t>((samples.size() * 95 + 99) / 100) - 1;
        timing.median_us = samples[last / 2];
        timing.p95_us = samples[p95 < last ? p95 : last];
    }
    return timing;
}

std::vector<long long> MainWindow::publish_samples_us() const {
    std::vector<long long> samples;
    samples.reserve(static_cast<std::size_t>(publish_samples_));
    const int oldest = publish_samples_ < kTheRingSize ? 0 : publish_us_at_;
    for (long long at = 0; at < publish_samples_; ++at) {
        samples.push_back(publish_us_[(oldest + static_cast<int>(at)) % kTheRingSize]);
    }
    return samples;
}

namespace {

//   How far one measurement of this thread's cycle rate spins, how many loop turns go by between two reads of the
//   counter, and how many measurements are taken. The counter's own calls are the stretch it does not count, so it is
//   read once per block of plain work; and the fastest of a few measurements is the one no turn of the scheduler sits in.
constexpr std::int64_t kTheCalibrationUs = 400;
constexpr int kTheCalibrationBlock = 100000;
constexpr int kTheCalibrationTries = 3;

//   The cycles this thread has run: the one counter Windows moves for a stretch shorter than its timer tick, which is
//   where the user and kernel times a thread is given stand still. POSIX has that counter in nanoseconds instead, so
//   the same calibration below measures a rate of 1000 per microsecond and the two readers stay one implementation.
unsigned long long cycles_this_thread_has_run() {
#ifdef _WIN32
    unsigned long long cycles = 0;
    ::QueryThreadCycleTime(::GetCurrentThread(), &cycles);
    return cycles;
#else
    timespec now{};
    ::clock_gettime(CLOCK_THREAD_CPUTIME_ID, &now);
    return static_cast<unsigned long long>(now.tv_sec) * 1000000000ULL + static_cast<unsigned long long>(now.tv_nsec);
#endif
}

//   Windows publishes a thread's cycle count and no rate for it, so the two are put side by side once, before the first
//   publish that is timed: the fastest of a few short spins, because a spin that was taken off the CPU midway spends
//   wall time this thread was not running for and would read a rate too low.
std::uint64_t cycles_per_microsecond() {
    static const std::uint64_t measured = [] {
        std::uint64_t fastest = 1;
        for (int try_at = 0; try_at < kTheCalibrationTries; ++try_at) {
            volatile std::uint64_t work = 1;
            const unsigned long long first = cycles_this_thread_has_run();
            const std::chrono::steady_clock::time_point started = std::chrono::steady_clock::now();
            unsigned long long last = first;
            long long elapsed_us = 0;
            while (elapsed_us < kTheCalibrationUs) {
                for (int turn = 0; turn < kTheCalibrationBlock; ++turn)
                    work = work * 3 + static_cast<std::uint64_t>(turn);
                last = cycles_this_thread_has_run();
                const std::chrono::steady_clock::time_point now = std::chrono::steady_clock::now();
                elapsed_us = std::chrono::duration_cast<std::chrono::microseconds>(now - started).count();
            }
            const std::uint64_t rate = (last - first) / static_cast<std::uint64_t>(elapsed_us);
            if (rate > fastest)
                fastest = rate;
        }
        return fastest;
    }();
    return measured;
}

//   The whole microseconds of this thread's own CPU time between two of its cycle counts.
long long microseconds_of_cpu_time(unsigned long long from, unsigned long long to) {
    return static_cast<long long>((to - from) / cycles_per_microsecond());
}

}

void MainWindow::record_publish(long long micros) {
    publish_us_last_ = micros;
    publish_us_[publish_us_at_] = micros;
    publish_us_at_ = (publish_us_at_ + 1) % kTheRingSize;
    if (publish_samples_ < kTheRingSize)
        ++publish_samples_;
}

//   The one publish: recompute the projection, compare it whole with the one the scene was told last, and tell the cells
//   that moved. A publish does no device work, waits for no other thread and starts no event loop.
void MainWindow::publish_projection() {
    if (publishing_)
        return;
    drop_the_curve_draft_if_its_key_left();
    //   The publish reading is this thread's own CPU time, and the rate its cycle count is read at is measured before
    //   the first publish that is timed.
    cycles_per_microsecond();
    publishing_ = true;
    const unsigned long long cycles_at_start = cycles_this_thread_has_run();
    const TheProjection now = projection_now();
    ++publishes_;
    //   Every question is asked of the record as this publish found it, before any row writes it: two rows that stand on
    //   the same cells (the timeline draws the rows the selection picks) would otherwise hide a move from each other.
    std::vector<const ThePublish *> moved;
    for (const ThePublish &row : publish_table()) {
        if (row.moved(published_, now))
            moved.push_back(&row);
    }
    for (const ThePublish *row : moved) {
        ++notifies_;
        (this->*row->tell)(published_, now);
    }
    publishing_ = false;
    record_publish(microseconds_of_cpu_time(cycles_at_start, cycles_this_thread_has_run()));
}

void MainWindow::catch_up() { publish_projection(); }

//   A language call names one cell of the projection, so it takes the same entry: the publish re-reads every label from
//   the catalog once it has seen the cell move.
void MainWindow::retranslate() { publish_projection(); }

void MainWindow::note_scope_closed(const operators::OperatorScopeReport &) {
    ++scopes_;
    //   The clock's own scope moves the world one beat and publishes nothing: the picture is the beat's business and the
    //   scene reads the playhead the beat wrote. A publish of its own would be a second look at the same frame. A scope
    //   that closes while this window is publishing is one of the two readings a publish asks the door for, and what it
    //   reads is already the projection being compared.
    if (publishing_ || in_beat_ || reading_export_progress_)
        return;
    publish_projection();
}

}
}
