#include "gui/window.h"

#include "gui/language.h"
#include "gui/reading_text.h"

#include "io/data_sink_text.h"
#include "operators/row_model.h"
#include "operators/values.h"

#include <algorithm>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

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
    return was.gizmo != now.gizmo || was.grid != now.grid || was.axes != now.axes || was.bones != now.bones;
}

bool physics_moved(const TheProjection &was, const TheProjection &now) { return was.physics != now.physics; }

bool attached_moved(const TheProjection &was, const TheProjection &now) { return was.attached != now.attached; }

bool preview_moved(const TheProjection &was, const TheProjection &now) { return was.preview != now.preview; }

bool history_moved(const TheProjection &was, const TheProjection &now) {
    return was.can_undo != now.can_undo || was.can_redo != now.can_redo;
}

}

const char *const MainWindow::kACellNoRowNames = "(a cell of the projection with no row in the publish table)";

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
        {"menus", [](const TheProjection &was, const TheProjection &now) { return was.menus != now.menus; },
         &MainWindow::tell_menus},
        {"readings",
         [](const TheProjection &was, const TheProjection &now) {
             return was.state_reading != now.state_reading || was.properties_reading != now.properties_reading;
         },
         &MainWindow::tell_readings},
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
        one.identity = row.identity.text();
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

    const TimelineValue &timeline = the.edit().project().timeline();
    now.start_frame = static_cast<int>(timeline.start_frame());
    now.max_key_frame = static_cast<int>(operators::max_key_frame(the.edit()));
    now.fps = the.edit().fps();
    now.playhead = static_cast<int>(the.view().cursor());
    now.playing = the.view().playing();

    now.gizmo = the.view().display().gizmo;
    now.grid = the.view().display().grid;
    now.axes = the.view().display().axes;
    now.bones = the.view().overlay();
    now.physics = the.edit().project().session().physics;
    now.attached = the.view().attached();
    now.preview = the.view().preview();
    now.can_undo = undo_is_available(the.history());
    now.can_redo = redo_is_available(the.history());

    for (const MenuAction &row : menu_actions()) {
        TheProjection::Menu cell;
        cell.name = row.name;
        bool checkable = false;
        one_row_of_table(row, &checkable, &cell.checked);
        cell.enabled = row_can_act(row);
        now.menus.push_back(std::move(cell));
    }

    const session::AppViewFlags &panels = the.view().panels();
    now.viewport_shown = panels.viewport;
    now.timeline_shown = panels.timeline;
    now.structure_shown = panels.structure;
    now.properties_shown = panels.properties;
    now.console_shown = panels.console;
    now.help_shown = panels.help;

    now.language = language_code(language());
    now.help = help_text_;
    now.status = notice_.empty() ? status_text() : notice_;

    operators::OperatorResult state;
    operators::OperatorResult selection;
    io::TextSink state_sink;
    io::TextSink properties_sink;
    if (host_.call("state", operators::Params(), state, &state_sink) == operators::CallStatus::Ran)
        now.state_reading = state_sink.take();
    if (host_.call("properties", operators::Params(), selection, &properties_sink) == operators::CallStatus::Ran)
        now.properties_reading = properties_sink.take();
    now.title =
        (mmdm::gui::tr("window.title") + (truth_cell(now.state_reading, "dirty") ? QString::fromUtf8(" *") : QString()))
            .toStdString();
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
    menu_model_->retranslate();
    translate_scene();
    rows_model_->retranslate();
    structure_->retranslate();
    time_view_->retranslate();
    properties_->retranslate();
    console_->retranslate();
    emit language_changed();
}

void MainWindow::tell_panels(const TheProjection &, const TheProjection &now) {
    published_.viewport_shown = now.viewport_shown;
    published_.timeline_shown = now.timeline_shown;
    published_.structure_shown = now.structure_shown;
    published_.properties_shown = now.properties_shown;
    published_.console_shown = now.console_shown;
    published_.help_shown = now.help_shown;
    console_->set_visible(now.console_shown);
    emit panels_changed();
}

void MainWindow::tell_display(const TheProjection &, const TheProjection &now) {
    published_.gizmo = now.gizmo;
    published_.grid = now.grid;
    published_.axes = now.axes;
    published_.bones = now.bones;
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
    published_.start_frame = now.start_frame;
    published_.max_key_frame = now.max_key_frame;
    published_.fps = now.fps;
    published_.playhead = now.playhead;
    published_.playing = now.playing;
    if (played != now.playing)
        emit playing_changed();
}

void MainWindow::tell_menus(const TheProjection &, const TheProjection &now) {
    for (const TheProjection::Menu &cell : now.menus)
        menu_model_->set_cells(cell.name, cell.checked, cell.enabled);
    published_.menus = now.menus;
}

void MainWindow::tell_readings(const TheProjection &, const TheProjection &now) {
    published_.state_reading = now.state_reading;
    published_.properties_reading = now.properties_reading;
    if (!now.properties_shown)
        return;
    properties_->refresh(now.state_reading, now.properties_reading);
}

std::vector<std::string> MainWindow::unpublished_cells() {
    const TheProjection now = projection_now();
    std::vector<std::string> cells;
    for (const ThePublish &row : publish_table()) {
        if (row.moved(published_, now))
            cells.push_back(row.cell);
    }
    if (cells.empty() && !(now == published_))
        cells.push_back(kACellNoRowNames);
    return cells;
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

void MainWindow::one_row_of_table(const MenuAction &row, bool *checkable, bool *checked) const {
    const session::Session &the = host_.session();
    const session::View &view = the.view();
    *checkable = row_holds_a_cell(row);
    *checked = false;
    if (!*checkable)
        return;
    if (row.command == "set_preview") {
        for (const ActionArg &arg : row.args) {
            if (arg.name == "name")
                *checked = !arg.value.empty() && view.preview() == arg.value;
        }
    } else if (row.command == "switch_physics") {
        *checked = the.edit().project().session().physics;
    } else if (row.command == "attach_view") {
        *checked = view.attached();
    } else if (row.command == "play_pause") {
        *checked = view.playing();
    } else if (row.command == "switch_panel") {
        for (const ActionArg &arg : row.args) {
            session::AppPanel which = session::AppPanel::Viewport;
            if (arg.name == "panel" && session::app_panel_from_name(arg.value, &which)) {
                const bool *cell = session::panel_cell(&view.panels(), which);
                *checked = cell != nullptr && *cell;
            }
        }
    } else if (row.command == "render_display") {
        for (const ActionArg &arg : row.args) {
            if (arg.name == "gizmo")
                *checked = view.display().gizmo;
            else if (arg.name == "grid")
                *checked = view.display().grid;
            else if (arg.name == "axes")
                *checked = view.display().axes;
            else if (arg.name == "overlay")
                *checked = view.overlay();
        }
    }
}

}
}
