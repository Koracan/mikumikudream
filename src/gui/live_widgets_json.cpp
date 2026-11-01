#include "gui/shell.h"

#include "gui/console_panel.h"
#include "gui/properties_panel.h"
#include "gui/time_view.h"
#include "gui/viewport.h"
#include "io/json_writer.h"
#include "report/digest.h"

namespace mmdm::gui {

std::string MainWindow::live_widgets_json() const {
    std::string out = "{";
    out += json::quote("driven_handovers") + ":" + json::integer(static_cast<long long>(driven_handovers_)) + "," +
           json::quote("beat_handovers") + ":" + json::integer(static_cast<long long>(beat_handovers_)) + "," +
           json::quote("geometry_handovers") + ":" + json::integer(static_cast<long long>(geometry_handovers_));
    out += "," + json::quote("viewport") + ":";
    if (viewport_ == nullptr) {
        out += "null";
    } else {
        const ViewportScene &scene = viewport_->scene();
        out += "{" + json::quote("frame") + ":" + json::integer(scene.frame) + "," + json::quote("identity") + ":" +
               json::quote(scene.identity) + "," + json::quote("instances") + ":" +
               json::integer(static_cast<long long>(scene.instances.size())) + "," +
               json::quote("camera_matrix_sha256") + ":" + json::quote(scene.camera_matrix_sha256) + "," +
               json::quote("pixel_width") + ":" + json::integer(static_cast<long long>(viewport_->width())) + "," +
               json::quote("pixel_height") + ":" + json::integer(static_cast<long long>(viewport_->height())) + "," +
               json::quote("batch_width") + ":" + json::integer(static_cast<long long>(batch_width_)) + "," +
               json::quote("batch_height") + ":" + json::integer(static_cast<long long>(batch_height_));
        out += "," + json::quote("batch_sha256") + ":" + json::quote(viewport_scene_digest(scene)) + "}";
    }
    out += "," + json::quote("time_view") + ":";
    if (time_view_ == nullptr) {
        out += "null";
    } else {
        const TimeView::Report &report = time_view_->report();
        out += "{" + json::quote("has_session") + ":" + std::string(report.has_session ? "true" : "false") + "," +
               json::quote("frame") + ":" + json::integer(report.frame) + "," + json::quote("start_frame") + ":" +
               json::integer(report.start_frame) + "," + json::quote("end_frame") + ":" +
               json::integer(report.end_frame) + "," + json::quote("rows") + ":" + json::integer(report.rows) + "," +
               json::quote("zoom") + ":" + json::integer(report.zoom) + "," + json::quote("scroll") + ":" +
               json::integer(report.scroll_frame) + "," + json::quote("filter_all") + ":" +
               (report.filter_all ? "true" : "false") + "," + json::quote("line_x") + ":" +
               json::integer(report.line_x) + "," + json::quote("interval_ms") + ":" +
               json::quote(nominal_beat_period_ms_text()) + "," + json::quote("beat_count") + ":" +
               json::integer(time_view_->beat_count()) + "," + json::quote("schedule_lag_ms") + ":" +
               json::integer(time_view_->schedule_lag_ms()) + "}";
    }
    out += "," + json::quote("properties") + ":";
    if (properties_ == nullptr) {
        out += "null";
    } else {
        const PropertiesPanel::LiveFields live = properties_->live_fields();
        out += "{" + json::quote("has_bone") + ":" + (live.has_bone ? "true" : "false") + "," + json::quote("bone") +
               ":" + json::integer(live.bone) + "," + json::quote("bone_name") + ":" + json::quote(live.bone_name) +
               "," + json::quote("frame") + ":" + json::integer(live.frame) + "," + json::quote("fields") + ":" +
               json::integer(static_cast<long long>(live.fields)) + "," + json::quote("pose_line") + ":" +
               json::quote(live.pose_line) + "," + json::quote("has_morph") + ":" +
               (live.has_morph ? "true" : "false") + "," + json::quote("morph") + ":" + json::quote(live.morph) + "," +
               json::quote("morph_weight") + ":" + json::number(live.morph_weight) + "," + json::quote("values") + ":[";
        for (std::size_t k = 0; k < live.values.size(); ++k) {
            if (k != 0)
                out += ",";
            const bool open = k < live.enabled.size() && live.enabled[k];
            out += "{" + json::quote("component") + ":" + json::quote(live.values[k].first) + "," +
                   json::quote("value") + ":" + json::number(live.values[k].second) + "," + json::quote("enabled") +
                   ":" + (open ? "true" : "false") + "}";
        }
        out += "]}";
    }
    out += "," + json::quote("help") + ":{";
    {
        const std::string text = help_panel_text().toStdString();
        std::size_t lines = 0;
        for (const char ch : text) {
            if (ch == '\n')
                ++lines;
        }
        out += json::quote("bytes") + ":" + json::integer(static_cast<long long>(text.size())) + "," +
               json::quote("lines") + ":" + json::integer(static_cast<long long>(lines)) + "," + json::quote("sha256") +
               ":" + json::quote(mmdm::sha256_of_text(text)) + "," + json::quote("panel_visible") + ":" +
               (help_display_.panel_visible ? "true" : "false") + "," + json::quote("display") + ":" +
               json::quote(help_display_.display) + "}";
    }
    out += "," + json::quote("console") + ":";
    if (console_ == nullptr) {
        out += "null";
    } else {
        out += "{" + json::quote("visible") + ":" + (console_->visible() ? "true" : "false") + "," +
               json::quote("executions") + ":" + json::integer(console_->executions()) + "," +
               json::quote("text_sha256") + ":" +
               json::quote(mmdm::sha256_of_text(console_->panel_text().toStdString())) + "}";
    }
    out += "," + json::quote("pixels") + ":";
    {
        const int widget_width = viewport_ != nullptr ? viewport_->width() : 0;
        const int widget_height = viewport_ != nullptr ? viewport_->height() : 0;
        const int assembly_width = session_.viewport_width();
        const int assembly_height = session_.viewport_height();
        const int picking_width = session_.gizmo().viewport_width();
        const int picking_height = session_.gizmo().viewport_height();
        const bool matched = widget_width > 0 && widget_height > 0 && assembly_width == widget_width &&
                             assembly_height == widget_height && picking_width == widget_width &&
                             picking_height == widget_height;
        out += "{" + json::quote("widget_width") + ":" + json::integer(widget_width) + "," +
               json::quote("widget_height") + ":" + json::integer(widget_height) + "," + json::quote("assembly_width") +
               ":" + json::integer(assembly_width) + "," + json::quote("assembly_height") + ":" +
               json::integer(assembly_height) + "," + json::quote("picking_width") + ":" +
               json::integer(picking_width) + "," + json::quote("picking_height") + ":" +
               json::integer(picking_height) + "," + json::quote("matched") + ":" + (matched ? "true" : "false") + "}";
    }
    out += "}";
    return out;
}

}
