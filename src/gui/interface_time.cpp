#include "gui/interface_support.h"

#include "gui/key_widgets.h"
#include "gui/language.h"
#include "gui/time_view.h"
#include "gui/window.h"

#include "operators/rig_family.h"
#include "operators/row_model.h"
#include "operators/values.h"
#include "operators/viewport_scene.h"
#include "operators/world.h"
#include "session/phase_ledger.h"
#include "session/view_write.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QString>
#include <QtGui/QKeyEvent>

#include <algorithm>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::AnswerWith;
using operators::DataType;
using operators::Params;

std::string the_time_view_text(const TimeView &view) {
    const TimeView::Display display = view.display();
    std::string drawn;
    for (const TimelineRow &one : view.rows())
        drawn += (drawn.empty() ? "" : ",") + a_quoted(one.identity);
    return std::string("{\"zoom\":") + an_integer(display.px_per_frame) +
           ",\"scroll\":" + an_integer(display.scroll_frame) + ",\"scroll_row\":" + an_integer(display.scroll_row) +
           ",\"filter\":" + a_quoted(row_filter_name(display.filter)) +
           ",\"rows\":" + an_integer(static_cast<long long>(view.rows().size())) +
           ",\"start\":" + an_integer(view.start_frame()) + ",\"end\":" + an_integer(view.end_frame()) +
           ",\"frame\":" + an_integer(view.frame()) + ",\"playing\":" + (view.playing() ? "true" : "false") +
           ",\"line_x\":" + an_integer(view.line_x()) + ",\"drawn\":[" + drawn + "]}";
}

}

void register_the_time_calls() {
    add_operator(a_call_with_data(
        "time_view", "the rows, the columns and the keys the time view shows", {},
        AnswerData{
            "the rows, the columns and the keys the time view shows, with the cells it is scrolled and zoomed by",
            {{"zoom", DataType::Integer},
             {"scroll", DataType::Integer},
             {"scroll_row", DataType::Integer},
             {"filter", DataType::Text},
             {"rows", DataType::Integer},
             {"start", DataType::Integer},
             {"end", DataType::Integer},
             {"frame", DataType::Integer},
             {"playing", DataType::Boolean},
             {"line_x", DataType::Integer},
             {"drawn", DataType::List, false, {}, "the identity of each row the grid draws"}}},
        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("time_view", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_view: this window has no time view widget; nothing was read");
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text = the_time_view_text(*view);
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_display", "how the time view is drawn: its zoom, its first frame column, its first row and its filter",
        {
            {"zoom", false, "pixels per whole frame, a whole number above zero (the zoom)", "",
             operators::ParamType::Integer},
            {"scroll", false, "the leftmost frame column the grid shows, zero or more", "",
             operators::ParamType::Integer},
            {"scroll_row", false, "the first row the grid shows, counted in visible rows, zero or more", "",
             operators::ParamType::Integer},
            {"filter", false,
             "selected = only the rows the structure view has selected, plus what they hang under and"
             " the model row (the default), with_keys = the rows that have a key or that the selection"
             " stands on, all = every row of the row model",
             "selected,with_keys,all", operators::ParamType::Text},
        },
        AnswerData{
            "the rows, the columns and the keys the time view shows, with the cells it is scrolled and zoomed by",
            {{"zoom", DataType::Integer},
             {"scroll", DataType::Integer},
             {"scroll_row", DataType::Integer},
             {"filter", DataType::Text},
             {"rows", DataType::Integer},
             {"start", DataType::Integer},
             {"end", DataType::Integer},
             {"frame", DataType::Integer},
             {"playing", DataType::Boolean},
             {"line_x", DataType::Integer},
             {"drawn", DataType::List, false, {}, "the identity of each row the grid draws"}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("time_display", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_display: this window has no time view widget; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            int zoom = -1;
            int scroll = -1;
            int scroll_row = -1;
            int filter = -1;
            for (const std::pair<const char *, int *> one :
                 {std::make_pair("zoom", &zoom), std::make_pair("scroll", &scroll),
                  std::make_pair("scroll_row", &scroll_row)}) {
                if (!operators::param_named(params, one.first))
                    continue;
                const std::string bad = operators::param_integer(params, "time_display", one.first, one.second);
                if (!bad.empty()) {
                    answer.refuse(bad + "; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
            }
            if (operators::param_named(params, "filter")) {
                const std::string name = operators::param_text(params, "filter");
                RowFilter parsed = RowFilter::Selected;
                if (!row_filter_named(name, &parsed)) {
                    answer.refuse("time_display: refusing: '" + name + "' is not a row filter (" +
                                  row_filter_names_text(", ") + "); nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                filter = static_cast<int>(parsed);
            }
            view->set_display(zoom, scroll, scroll_row, filter);
            answer.reading.text = the_time_view_text(*view);
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_key", "type one key into the time view and answer what it did",
        {
            {"key", true, "which key to type (the values cell lists the one this view judges)", "delete",
             operators::ParamType::Text},
        },
        AnswerData{"the key this call typed, how many presses it took and what it landed on",
                   {{"key", DataType::Text},
                    {"presses", DataType::Integer},
                    {"landed", DataType::Text, false, {}, "the call the press ran, empty when it ran none"}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("time_key", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string key = operators::param_text(params, "key");
            if (key != "delete") {
                answer.refuse("time_key: refusing: '" + key +
                              "' is not a key this view judges (the"
                              " one is delete); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_key: this window has no time view widget; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string before = window->the_last_answer_command();
            const long long presses_before = view->delete_presses();
            view->send_key(Qt::Key_Delete);
            answer.reading.text =
                std::string("{\"key\":") + a_quoted(key) +
                ",\"presses\":" + an_integer(view->delete_presses() - presses_before) + ",\"landed\":" +
                a_quoted(before == window->the_last_answer_command() ? std::string()
                                                                     : window->the_last_answer_command()) +
                "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_frame", "type into the frame box of the time view and answer the frame it took",
        {
            {"text", true, "the text the frame box holds, unchanged (the refusal quotes it back)", "",
             operators::ParamType::Text},
        },
        AnswerData{"the text this call typed and the frame the box took",
                   {{"text", DataType::Text}, {"frame", DataType::Integer}}},
        [](const Params &params, const EditData &, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            MainWindow *window = the_window_of_this_run();
            TimeView *time_view = window != nullptr ? window->time_view() : nullptr;
            if (time_view == nullptr) {
                answer.refuse("time_frame: this run has no time view, so there is no frame box;"
                              " nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string text = operators::param_text(params, "text");
            const TimeView::FrameSubmission submitted = time_view->submit_frame_text(QString::fromStdString(text));
            if (!submitted.ok) {
                answer.refuse("time_frame: refusing: " + submitted.problem);
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.view() = session::write_the_cursor(view, submitted.frame);
            answer.reading.text =
                std::string("{\"text\":") + a_quoted(text) + ",\"frame\":" + an_integer(submitted.frame) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_cell", "click the key one row of the time view stands on at this frame",
        {
            {"row", true,
             "which row's key to click, by the identity the row model gives it (bone:<index>,"
             " ik:<index>, morph:<index>, camera:0, model:0, group:<display frame index>,"
             " group:ungrouped, group:morph.<category>; a row of a later model carries that model's"
             " prefix, model:1/bone:3)",
             "", operators::ParamType::Text},
            {"frame", true, "the frame the diamond stands on, as a whole number", "", operators::ParamType::Integer},
        },
        AnswerData{"the cell this call clicked: its row, its frame, and whether that frame folds a whole group",
                   {{"row", DataType::Text}, {"frame", DataType::Integer}, {"aggregate", DataType::Boolean}}},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            MainWindow *window = the_window_of_this_run();
            TimeView *time_view = window != nullptr ? window->time_view() : nullptr;
            if (time_view == nullptr) {
                answer.refuse("time_cell: this run has no time view, so there is no cell to click;"
                              " nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string identity = operators::param_text(params, "row");
            int frame = 0;
            const std::string bad = operators::param_integer(params, "time_cell", "frame", &frame);
            if (!bad.empty()) {
                answer.refuse(bad + "; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const values::RowModel &rows = operators::the_rows_of(edit);
            if (find_row(rows, identity) == nullptr) {
                answer.refuse("time_cell: refusing: the row '" + identity + "' is not in this session's row model (" +
                              std::to_string(rows.rows.size()) + " row(s)); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const TimeView::CellClick landed = time_view->click_cell(identity, frame);
            if (landed == TimeView::CellClick::Unknown) {
                answer.refuse("time_cell: refusing: the row '" + identity + "' holds no key on frame " +
                              std::to_string(frame) +
                              ", so there is no diamond there; nothing was"
                              " done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            session::Selection selection = view.selection();
            selection.key.present = landed == TimeView::CellClick::Selected;
            selection.key.row = identity;
            selection.key.frame = frame;
            session::View next = session::write_the_selection(view, selection);
            next = session::write_the_cursor(next, frame);
            answer.view() = next;
            answer.reading.text = std::string("{\"row\":") + a_quoted(identity) + ",\"frame\":" + an_integer(frame) +
                                  ",\"aggregate\":" + (landed == TimeView::CellClick::Aggregate ? "true" : "false") +
                                  "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "play", "advance the playback by this many ticks and answer the frame it stands on",
        {
            {"ticks", true,
             "how many ticks to advance (a positive whole number: zero ticks advance nothing and are"
             " refused)",
             "", operators::ParamType::Integer},
        },
        AnswerData{"how far this call advanced the playback and where it landed",
                   {{"ticks", DataType::Integer},
                    {"frame", DataType::Integer},
                    {"start", DataType::Integer},
                    {"end", DataType::Integer}}},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            int ticks = 0;
            const std::string bad = operators::param_integer(params, "play", "ticks", &ticks);
            if (!bad.empty() || ticks <= 0) {
                answer.refuse(bad.empty() ? "play: refusing: 0 ticks advance nothing; nothing was done"
                                          : bad + "; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const int end = static_cast<int>(edit.camera_keys().size() > 0
                                                 ? edit.camera_keys().at(edit.camera_keys().size() - 1).frame
                                                 : edit.start_frame());
            const int start = static_cast<int>(edit.start_frame());
            int frame = static_cast<int>(view.cursor()) + ticks;
            frame = frame < start ? start : (frame > end ? end : frame);
            answer.view() = session::write_the_cursor(view, frame);
            answer.reading.text = std::string("{\"ticks\":") + an_integer(ticks) + ",\"frame\":" + an_integer(frame) +
                                  ",\"start\":" + an_integer(start) + ",\"end\":" + an_integer(end) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "beat_viewport",
        "hand the viewport one beat: assemble the batch of bytes this frame stands on and let the picture catch up", {},
        AnswerData{"what one beat of the viewport walked, whether the world moved, and the batch it handed over",
                   {{"beat", DataType::Text},
                    {"playing", DataType::Boolean},
                    {"world_advanced", DataType::Boolean},
                    {"world_carried", DataType::Boolean},
                    {"world_moves", DataType::Integer},
                    {"assembled", DataType::Boolean},
                    {"frame", DataType::Integer},
                    {"pixels", DataType::Text},
                    {"picture", DataType::Text},
                    {"drawn", DataType::Boolean},
                    {"draws", DataType::Integer}}},
        [](const Params &, const EditData &edit, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            session::View stepped = view;
            std::string walked = "idle";
            if (view.playing()) {
                const int start = static_cast<int>(edit.start_frame());
                const int end = static_cast<int>(operators::the_end_of_the_timeline(edit));
                int frame = static_cast<int>(view.cursor()) + 1;
                if (frame > end)
                    frame = start;
                stepped = session::write_the_cursor(view, frame);
                walked = "walked";
            }
            answer.view() = stepped;
            //   The beat hands this batch to the one widget that draws it. The pixel pair is that widget's own; a
            //   beat that has no pair assembles nothing, because assembly needs the aspect the camera is laid out
            //   with and 0x0 is not an aspect.
            MainWindow *window = the_window_of_this_run();
            Viewport *viewport = window != nullptr ? window->viewport() : nullptr;
            if (viewport == nullptr) {
                answer.refuse("beat_viewport: refusing: this window has no viewport widget, so the batch of this"
                              " beat has nowhere to be drawn; nothing was drawn");
                answer.reading.text = answer.refusal;
                return answer;
            }
            std::string no_canvas;
            const ViewportSite site = the_canvas_of_the_window(&no_canvas);
            if (!site.known()) {
                answer.refuse("beat_viewport: refusing: " + no_canvas +
                              ", and a batch is assembled for a pair of pixels; nothing was drawn");
                answer.reading.text = answer.refusal;
                return answer;
            }
            //   A stop still runs the world: the real-time preview carries its world one frame on every beat, and the
            //   playback is the only beat that moves the cursor instead.
            operators::WorldBeat advanced;
            if (!stepped.playing()) {
                //   照着真实时间推进世界的那一步有它自己的账：一停住播放，每拍的账就只剩这一步与装配。
                const values::PhaseTimer advancing(values::Phase::RealTimeWorldAdvance);
                advanced = operators::the_world_advances_one_beat(edit, stepped);
            }
            //   The gate: the key is every input this beat's assembly reads -- the edit data the picture stands on, the
            //   view's own picture projection, the canvas the batch is laid out for, and how far the world has moved: a
            //   world that took a step hands over a picture the widget does not hold, even when every cell of the view
            //   stands still. That count only grows, where the stepper's own step count starts over with every build.
            const long long world_moves = operators::the_world_account().moves;
            const std::string batch =
                edit.identity().hex() + "/" + stepped.picture_key().hex() + "/" + an_integer(world_moves);
            const bool nothing_to_assemble = viewport->holds_the_batch(batch, site);
            if (nothing_to_assemble) {
                //   这一拍没有可装配的一批：只数一次，耗时为 0 是这件事本身的意思。
                values::phase_note_us(values::Phase::ViewportBeatSkipped, 0.0);
            } else {
                session::SessionSceneRequest request;
                request.width = site.width;
                request.height = site.height;
                request.overlay = stepped.overlay();
                //   The overlay belongs to the model the selection stands on, and the selection names it by its
                //   identity while assembly wants its position: the one door that turns the one into the other.
                const std::size_t selected =
                    operators::the_index_of_the_model(edit, stepped.selection().model_identity);
                request.selected_model = selected < edit.models() ? selected : 0;
                for (const BoneIndex bone : stepped.selection().bones)
                    request.selected_bones.push_back(bone);
                request.selected_controller = stepped.selection().controller;
                request.main_bone = stepped.selection().main_bone();
                request.camera_selected = stepped.selection().on_the_scene_camera;
                const session::ViewportScene scene = session::assemble_viewport_scene(request, edit, stepped);
                if (!scene.ok) {
                    answer.refuse("beat_viewport: refusing: this beat's batch was not assembled: " + scene.error);
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                std::vector<operators::HandleWire> wires;
                if (stepped.display().gizmo) {
                    wires = operators::the_handle_wires(
                        operators::the_handles_of(edit, stepped, static_cast<FrameIndex>(scene.frame), site));
                }
                viewport->take_the_batch(scene, stepped.display(), wires, batch, site);
            }
            answer.reading.text = std::string("{\"beat\":") + a_quoted(walked) +
                                  ",\"playing\":" + (stepped.playing() ? "true" : "false") +
                                  ",\"world_advanced\":" + (advanced.advanced ? "true" : "false") +
                                  ",\"world_carried\":" + (advanced.carried ? "true" : "false") +
                                  ",\"world_moves\":" + an_integer(world_moves) +
                                  ",\"assembled\":" + (nothing_to_assemble ? "false" : "true") +
                                  ",\"frame\":" + an_integer(viewport->last_frame()) + ",\"pixels\":" +
                                  a_quoted(std::to_string(site.width) + "x" + std::to_string(site.height)) +
                                  ",\"picture\":" + a_quoted(viewport->last_picture()) +
                                  ",\"drawn\":" + (viewport->report().ok ? "true" : "false") +
                                  ",\"draws\":" + an_integer(viewport->report().frames) + "}";
            return answer;
        }));
}

}
}
