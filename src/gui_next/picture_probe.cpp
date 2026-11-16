#include "gui_next/picture_probe.h"

#include "gui_next/platform.h"
#include "gui_next/viewport.h"
#include "gui_next/window.h"

#include "cpu_render/png_writer.h"
#include "gpu_render/gpu_frame.h"
#include "gpu_render/offscreen_frame.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "report/digest.h"
#include "report/manifest.h"

#include <QtGui/QGuiApplication>

#include <cstdio>
#include <filesystem>
#include <string>
#include <system_error>

namespace mmdm {
namespace gui {
namespace {

std::string a_quoted(const std::string &text) { return "\"" + text + "\""; }

int say_the_picture_cannot_be_written(const std::string &why) {
    std::fprintf(stderr, "[FAIL] gui picture: %s\n", why.c_str());
    std::fflush(stderr);
    return operators::kRefused;
}

}

int the_picture_written(int argc, char **argv, const std::string &path, const QSize &canvas,
                        const std::vector<std::vector<std::string>> &calls) {
    start_on_the_offscreen_platform_unless_one_was_named();
    if (const std::string refusal = the_platform_refusal(); !refusal.empty())
        return say_the_picture_cannot_be_written(refusal);
    QGuiApplication app(argc, argv);
    MainWindow window;
    for (int turn = 0; turn < 5; turn++)
        app.processEvents();
    //   The canvas a file is written at is the caller's number: this run declares the one it wants before the beat
    //   that lays the batch out for it, so the projection in the file and the file's own pair are one pair.
    Viewport *viewport = window.viewport();
    if (viewport == nullptr)
        return say_the_picture_cannot_be_written("this window has no viewport item, so there is no batch to draw");
    if (!canvas.isEmpty())
        viewport->set_the_picture_canvas(canvas);

    //   Every call this run was given goes through the same door the window uses, in the order it was given: a
    //   picture of a scene is asked for by loading that scene, not by a second way of building one.
    for (const std::vector<std::string> &one : calls) {
        if (one.empty())
            continue;
        operators::Params params;
        for (std::size_t at = 1; at < one.size(); at++) {
            const std::size_t equals = one[at].find('=');
            if (equals == std::string::npos)
                return say_the_picture_cannot_be_written("'" + one[at] + "' is not name=value (the call '" + one[0] +
                                                         "' was not run); nothing was drawn");
            params[one[at].substr(0, equals)] = one[at].substr(equals + 1);
        }
        operators::OperatorResult answer;
        const operators::CallStatus status = window.call(one[0], params, answer);
        if (status == operators::CallStatus::Ran && answer.ok)
            continue;
        std::printf("[FAIL] %s status=%s ok=%s\n", one[0].c_str(),
                    operators::call_status_text(status, answer.ok).c_str(), answer.ok ? "yes" : "no");
        if (!answer.refusal.empty())
            std::printf("  refusal: %s\n", answer.refusal.c_str());
        std::fflush(stdout);
        return operators::kJudgedNo;
    }

    window.beat_once();
    for (int turn = 0; turn < 5; turn++)
        app.processEvents();

    const session::ViewportScene &batch = viewport->scene();
    if (!batch.ok)
        return say_the_picture_cannot_be_written(
            "this beat's batch was not assembled: " +
            (batch.error.empty() ? std::string("no batch was handed over") : batch.error));
    OffscreenFrame *offscreen = the_offscreen_frame_in_hand();
    if (offscreen == nullptr)
        return say_the_picture_cannot_be_written(
            "this run holds no offscreen device, so the batch has nowhere to be drawn into a file");
    const cpu_render::RenderImage picture = offscreen->draw_the_batch(viewport->the_frame_of_the_picture());
    if (!picture.ok) {
        std::printf("[FAIL] gui picture: this batch was not drawn: %s\n",
                    (picture.problem.empty() ? std::string("the renderer drew nothing") : picture.problem).c_str());
        std::fflush(stdout);
        return operators::kJudgedNo;
    }

    std::string problem;
    if (!cpu_render::write_png_rgb8(path, picture.width, picture.height, picture.rgba8, &problem))
        return say_the_picture_cannot_be_written("the picture was drawn and not written:" + problem);
    std::error_code error;
    const std::uintmax_t bytes = std::filesystem::file_size(std::filesystem::u8path(path), error);
    const std::string sha256 = sha256_file(path, &problem);
    if (error || sha256.empty())
        return say_the_picture_cannot_be_written("the picture on disk cannot be read back (" + path + ": " +
                                                 (error ? error.message() : problem) + ")");

    const cpu_render::RenderFacts &facts = picture.facts;
    std::printf("[OK] gui picture: path=%s bytes=%llu sha256=%s width=%d height=%d frame=%d instances=%d draws=%lld"
                " backend=%s adapter=%s devices=%zu targets=%zu pipelines=%zu static_geometry_uploads=%zu\n",
                a_quoted(path).c_str(), static_cast<unsigned long long>(bytes), sha256.c_str(), picture.width,
                picture.height, viewport->last_frame(), viewport->last_instances(),
                static_cast<long long>(viewport->report().frames), picture.backend.c_str(),
                a_quoted(picture.adapter).c_str(), facts.devices, facts.targets, facts.pipelines,
                facts.static_geometry_uploads);
    std::fflush(stdout);
    return operators::kJudgedYes;
}

}
}
