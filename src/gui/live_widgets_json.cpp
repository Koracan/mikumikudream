#include "gui/shell.h"

#include "gui/console_panel.h"
#include "gui/properties_panel.h"
#include "gui/time_view.h"
#include "io/json_writer.h"
#include "report/digest.h"

namespace mmdm::gui {

std::string MainWindow::live_widgets_json() const {
    std::string out = "{";
    out += json::quote("refreshes") + ":" + json::integer(static_cast<long long>(the_widget_refreshes_));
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
               json::quote(session::nominal_beat_period_ms_text()) + "}";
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
               json::quote(live.pose_line) + "," + json::quote("visible") + ":{" + json::quote("bone") + ":" +
               (live.visible.bone ? "true" : "false") + "," + json::quote("transform") + ":" +
               (live.visible.transform ? "true" : "false") + "," + json::quote("morph") + ":" +
               (live.visible.morph ? "true" : "false") + "," + json::quote("camera") + ":" +
               (live.visible.camera ? "true" : "false") + "}," + json::quote("has_morph") + ":" +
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
        //   相机那一页也是这一面板的一格：它在 properties 里面，不另立一个顶层格。
        out += "]," + json::quote("camera") + ":{" + json::quote("has_camera") + ":" +
               (live.has_camera ? "true" : "false") + "," + json::quote("line") + ":" + json::quote(live.camera_line) +
               "," + json::quote("perspective") + ":" + (live.camera_perspective ? "true" : "false") + "," +
               json::quote("values") + ":[";
        for (std::size_t k = 0; k < live.camera_values.size(); ++k) {
            if (k != 0)
                out += ",";
            out += "{" + json::quote("component") + ":" + json::quote(live.camera_values[k].first) + "," +
                   json::quote("value") + ":" + json::number(live.camera_values[k].second) + "}";
        }
        out += "]}}";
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
    out += "}";
    return out;
}

}
