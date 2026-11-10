// render_frame：会话此刻那一帧、会话的视图相机，盘上一张 PNG 出。
//   这一张永远按导出语义算：世界从起始帧带预滚一帧一帧跑到会话站的那一帧，因此实时预览下它照样是可复现的那一张，
//   代价是它会把世界拉走、实时预览随后从新位置继续（接受的代价，不是缺陷）。它不上传、不改那一批字节的身份，
//   也不收帧号 / 起始帧 / 预览态 / 尺寸。
#include "core/log_line.h"
#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "render/frame_image.h"
#include "render/render_frame_declaration.h"
#include "session/app_session.h"
#include "session/session_state_json.h"

#include <string>

namespace mmdm {
namespace {

//   这一条算子的名字：缺上下文与拒绝那几句都要点名它，而这一层只该写一次。
const char *const kName = "render_frame";

//   拒绝那一次也带着会话状态那一份（它说的是"这个会话现在长这样"，而这一次一个字节都没动）：
//   与 operators/session_rows.cpp 那一条收尾同一个口径。
OperatorResult refuse_with_the_state(const session::AppSession &session, const std::string &surface,
                                     const std::string &why) {
    OperatorResult result;
    result.refuse(one_line(why));
    result.data_json = session::session_state_json(session, surface);
    return result;
}

} // namespace

Operator make_render_frame_session_operator() {
    Operator op{kName, {AnswerShape::Text, OperatorVisibility::Visible, kWritesNothing}};
    op.summary = render::kRenderFrameSummary;
    op.params = render::render_frame_params();
    op.set_the_implementation([](const Params &params, const ReadingContext &ctx) -> OperatorResult {
        const session::AppSession &session = static_cast<const session::AppSession &>(ctx.session);
        const std::string output = param_text(params, "output");
        if (output.empty()) {
            return refuse_with_the_state(session, ctx.surface,
                                         "render_frame needs --output: a frame that is written nowhere is"
                                         " not a frame; nothing was done");
        }
        //   设备：点名了就只对这一跑生效（会话那一格不变），没点名就用会话那一格。
        const std::string named = param_text(params, "device");
        //   这一条读数要世界按哪一套走到这一帧：永远导出那一套（可复现的那张图只由它算）。
        const session::AppViewport &assembly =
            session.assemble_the_view(ctx.viewport, session::WorldStartPoint::StartFrame, session::TheWidgetGetsIt::No);
        if (!assembly.ok) {
            return refuse_with_the_state(session, ctx.surface,
                                         "render_frame: the frame this session stands on cannot be"
                                         " assembled (" +
                                             assembly.problem + "), so no picture was written");
        }
        render::FrameImageRequest request;
        request.scene = &assembly.scene;
        request.width = assembly.width;
        request.height = assembly.height;
        request.device = named.empty() ? session.render_device_cell() : named;
        //   画什么读会话那一格：那三个开关是这一跑的显示事实，这里不另存一份。
        request.display = session.display_options();
        request.path = output;
        const render::FrameImageOutcome outcome = render::render_a_frame(request);
        if (outcome.refused)
            return refuse_with_the_state(session, ctx.surface, outcome.problem);
        if (!outcome.ok) {
            return refuse_with_the_state(session, ctx.surface,
                                         "render_frame: the frame was not written: " + outcome.problem);
        }
        OperatorResult result;
        OperatorOutput product;
        product.role = "png";
        product.path = outcome.path;
        product.bytes = outcome.bytes;
        product.sha256 = outcome.sha256;
        result.outputs.push_back(product);
        //   装配自己那几行读数原样带上（帧号 / 相机来源 / 矩阵摘要）。
        for (const std::string &line : assembly.scene.log)
            result.log.push_back(line);
        //   画这一帧时画不出来的那几张贴图（每材质一行，带材质名、路径与原因）原样进答案。
        for (const std::string &line : outcome.log)
            result.log.push_back(line);
        result.log.push_back(log_line(LogLevel::Ok, render::render_frame_answer_line(outcome)));
        result.data_json = session::session_state_json(session, ctx.surface);
        result.ok = true;
        return result;
    });
    return op;
}

} // namespace mmdm
