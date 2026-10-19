#include "operators/interface_layer_operators.h"

#include "gui/interface_layer_operators.h"

#include "gui/screenshot.h"
#include "gui/session_executor.h"
#include "gui/shell.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>
#include <QtWidgets/QWidget>

#include <string>
#include <utility>

#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

namespace mmdm {
namespace gui {

const char* const kTheWindowReadingOperatorName = "window";
const char* const kTheScreenshotOperatorName = "screenshot";

namespace {

std::string the_screenshot_needs_a_path(const std::string& label)
{
    return label + " needs path: a .png file to write the window into (an empty path writes nothing);"
                   " nothing was done";
}

OperatorResult capture_the_window(QWidget& window, const std::string& path, const std::string& label,
                                  const std::string& surface)
{
    OperatorResult out;
    if (path.empty()) {
        out.refuse(the_screenshot_needs_a_path(label));
        return out;
    }
    ScreenshotRequest request;
    request.path = QString::fromStdString(path);
    request.label = QString::fromStdString(label);
    request.width = window.width();
    request.height = window.height();
    const ScreenshotOutcome shot = capture_screenshot(window, request);
    if (!shot.ok) {
        std::string why = shot.failure.toStdString();
        const std::string marker = "[FAIL] ";
        if (why.compare(0, marker.size(), marker) == 0) why.erase(0, marker.size());
        out.refuse(why + "; nothing was done");
        return out;
    }
    const long long bytes = static_cast<long long>(shot.bytes);
    const std::string size = std::to_string(shot.width) + "x" + std::to_string(shot.height);
    const std::string grab = std::to_string(shot.grab_width) + "x" + std::to_string(shot.grab_height);
    const std::string conclusion =
        label + ": the whole window in front of this session is written to " + path + " (" +
        std::to_string(bytes) + " bytes, sha256 " + shot.sha256.toStdString() + ", " + size +
        (shot.normalized
             ? "; the pixels grab() handed over are " + grab +
                   " and were resampled to this window's own size (normalized=true)"
             : "; the pixels grab() handed over are already this window's own size"
               " (normalized=false)") +
        ")";
    out.ok = true;
    out.log.assign(1, log_line(LogLevel::Ok, conclusion));
    out.data_json = std::string("{\"surface\":") + json::quote(surface) +
                    ",\"has_window\":true,\"path\":" + json::quote(path) +
                    ",\"bytes\":" + json::integer(bytes) +
                    ",\"sha256\":" + json::quote(shot.sha256.toStdString()) +
                    ",\"width\":" + json::integer(shot.width) +
                    ",\"height\":" + json::integer(shot.height) +
                    ",\"window_width\":" + json::integer(request.width) +
                    ",\"window_height\":" + json::integer(request.height) +
                    ",\"grab_width\":" + json::integer(shot.grab_width) +
                    ",\"grab_height\":" + json::integer(shot.grab_height) +
                    ",\"normalized\":" + (shot.normalized ? "true" : "false") + "}";
    return out;
}

MainWindow* the_window_of(const InteractionContext& ctx)
{
    const WindowSessionAccess* front = static_cast<const WindowSessionAccess*>(ctx.host);
    return front == nullptr ? nullptr : front->the_window();
}

std::string the_windows_own_refusal(const InteractionContext* ctx, const std::string& name,
                                    const Params& params)
{
    if (ctx == nullptr) return std::string();
    if (the_window_of(*ctx) == nullptr) return missing_context_reason(kNeedsWindow, name);
    if (name == kTheScreenshotOperatorName && param_text(params, "path").empty()) {
        return the_screenshot_needs_a_path(name);
    }
    return {};
}

OperatorResult run_the_windows_own_action(const std::string& name, const Params& params,
                                          InteractionContext& ctx)
{
    OperatorResult out;
    const std::string early = the_windows_own_refusal(&ctx, name, params);
    if (!early.empty()) {
        out.refuse(early);
        return out;
    }
    WindowSessionAccess* front = static_cast<WindowSessionAccess*>(ctx.host);
    MainWindow& window = *front->the_window();
    if (name == kTheWindowReadingOperatorName) {
        out.ok = true;
        out.log.assign(1, log_line(LogLevel::Ok,
                                    "the window in front of this session is real; ask the viewport for"
                                    " its pixels"));
        const MainWindow::ViewportLedger ledger = window.viewport_ledger();
        out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) +
                        ",\"has_window\":true,"
                        "\"width\":" + json::integer(window.width()) +
                        ",\"height\":" + json::integer(window.height()) +
                        ",\"uploads\":" + json::integer(static_cast<long long>(ledger.uploads)) + "}";
        return out;
    }
    window.show_the_session_now();
    QCoreApplication::processEvents(QEventLoop::AllEvents, 50);
    front->the_naming_is_paid();
    return capture_the_window(window, mmdm::param_text(params, "path"), name, ctx.surface);
}

Operator make_the_windows_own_operator(const char* name, const char* summary,
                                       std::vector<OperatorParam> params) {
    Operator op{name, {kWayInvoke, false, true,
                       OperatorVisibility::Visible}};
    op.summary = summary;
    op.params = std::move(params);
    op.context_requirements = kNeedsWindow;
    op.rules_of_the_context = [the_name = std::string(name)](const Params& values,
                                                            const InteractionContext* context) {
        return the_windows_own_refusal(context, the_name, values);
    };
    op.invoke = [the_name = std::string(name)](const Params& values, InteractionContext& context) {
        return run_the_windows_own_action(the_name, values, context);
    };
    return op;
}

}
}

std::vector<Operator> interface_layer_operators() {
    return {
        gui::make_the_windows_own_operator(
            gui::kTheWindowReadingOperatorName,
            "what the window in front of this session shows; refused by name when there is none", {}),
        gui::make_the_windows_own_operator(
            gui::kTheScreenshotOperatorName,
            "write the whole window in front of this session as a PNG: screenshot(path)",
            {OperatorParam{"path", true,
                           "where to write the PNG of the whole window", "", ParamType::Text,
                           kWayInvoke}}),
    };
}

}
