//   视口那一批字节的**读数**：把这一帧装配出来的视口场景写成一个 JSON 报告，并报出它写出的那份文件的
//   **身份**（路径 / 字节数 / sha256）。
//
//   它从前是窗口程序的一条内部入口（gui/entries.cpp 的 viewport_dump + gui/viewport_cli.cpp 的
//   run_viewport_mode 那一支）。为什么搬到这里：算这条读数的代码早就不在界面层了（装配是
//   session/viewport_scene.cpp 的 build_viewport_scene，渲染是同一份文件里的 viewport_scene_json）——
//   界面层那一支只做了三件事：把参数翻成 ViewportSceneRequest、把报告的字节写进文件、把那句人话印出来。
//   于是任何读它的判据都得为一个像素都不画的读数起一个 Qt 进程。
//
//   为什么工厂住会话这一侧（src/session）而不是 src/eval：src/session/CMakeLists.txt 让 mmdm_session 链
//   mmdm_eval —— 一个去调 session/viewport_scene.h 符号的工厂如果住 src/eval，那条边就回过头来成了库
//   循环（与 src/session/timeline_dump_operator.cpp、src/session/beat_schedule_operator.cpp 同一个理由）。
//
//   为什么是**内部**算子（OperatorVisibility::Internal）：它是自检 / 验收器械（判据按名调它），照样注册、
//   照样可被点名调用，只是不进用户的清单。先例：src/eval/ik_takeover_probe_operator.cpp。
//
//   参数的名字 / 必填 / 收不收值**逐字沿用**入口那一份声明（gui/entries.cpp 的 viewport_dump 那一行 +
//   gui/param_groups.cpp 那三层）：于是把启动器从窗口那个程序换成命令行那个程序，命令行只需要换程序名。
//   类型按取值那一格落（入口那份没有类型这一列）：三格整数 integer、其余 text；取值闭集一个都没立
//   （入口那一侧也没有立）。说明文本是这里重写的（入口那份随入口一起走），帮助句里的默认值仍从
//   ViewportSceneRequest 自己的字段与 kDefaultInstancesSpec 取，不抄第二份字面量。
//
//   出口形状：**整份 dump 走文件**（--output 照旧），不进答案的数据那一半（这一份可能很大）——
//   answer_carries_data 是 false，答案里报出的是那份文件的身份（OperatorResult::outputs）。
//   同一份对象只有**一条被读的渲染路径**：判据读那份文件，不拿答案与文件互相对账。
//
//   参数 -> ViewportSceneRequest 的映射与那几处具名拒绝逐条照 gui/viewport_cli.cpp 的
//   viewport_args_from_entry（第 223 行起）：收下却不用的参数、静默退回缺省的参数，在这里一处都不许有。
//   一律具名拒绝（rc=2，什么都没做）；装配不出来那一档是"跑了但判定否"（rc=1，入口那支也是 1）。
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/screenshot_limits.h"   // kMaxScreenshotSide：--viewport-size 的上界（与截图那条路同一份）
#include "session/timeline_internal.h"   // write_binary_file：这个库把字节放到盘上的**那一条**路
#include "session/viewport_backends.h"   // rhi_names()：--backend 那句帮助与判决读的**同一份**名单
#include "session/viewport_scene.h"

#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace {

using gui::kDefaultInstancesSpec;
using gui::ViewportScene;
using gui::ViewportSceneRequest;

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

std::string value_of(const Params& params, const char* name) {
    const auto it = params.find(name);
    return it == params.end() ? std::string() : it->second;
}

bool names(const Params& params, const char* name) { return params.find(name) != params.end(); }

std::string lower(std::string text) {
    for (char& c : text) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return text;
}

bool backend_accepted(const std::string& name) {
    for (const std::string& accepted : gui::rhi_names()) {
        if (lower(name) == accepted) return true;
    }
    return false;
}

std::string accepted_backends_text() {
    std::string text;
    for (const std::string& accepted : gui::rhi_names()) {
        if (!text.empty()) text += " / ";
        text += accepted;
    }
    return text;
}

//   帮助句里的默认值**不是**第二份字面量：它从这一族的请求自己的字段取。
std::string start_help() {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "the first frame of the range this run evaluates (default %d)",
                  ViewportSceneRequest().start_frame);
    return std::string(buffer);
}

std::string instances_help() {
    return std::string("where the two instances are placed (default ") + kDefaultInstancesSpec +
           " = instance 1 along x +30); assembly and picking read the same parsing";
}

std::string viewport_size_help() {
    char buffer[220];
    std::snprintf(buffer, sizeof(buffer),
                  "the viewport pixels as WxH, both sides above zero (default %dx%d); assembly and "
                  "picking read this one pair",
                  ViewportSceneRequest().width, ViewportSceneRequest().height);
    return std::string(buffer);
}

std::string backend_help() {
    return std::string("the render backend this reading would ask for; it creates none (this reading only"
                       " assembles bytes), so the name is checked against the ones this build accepts: ") +
           accepted_backends_text() +
           ". $MMDM_RHI_BACKEND asks for one too, and a name this build does not know is refused rather"
           " than turned into the default one";
}

std::string print_vertices_help() {
    char buffer[200];
    std::snprintf(buffer, sizeof(buffer),
                  "how many vertices of each instance the JSON carries (default %d; 0 writes all of them)",
                  ViewportSceneRequest().print_vertices);
    return std::string(buffer);
}

//   --viewport-size 的语法与上界：WxH，两侧都是十进制整数、都大于零、都不超过 kMaxScreenshotSide
//   （一个多写一位的零不是更大的视口，是打错）。上界那一份住 session/screenshot_limits.h，与界面层那条
//   截图路读的是**同一个符号**：这个读数一张图都不分配，可它报的是同一族像素，同一个尺寸在两条路上
//   给同一个结论 —— 删掉旧入口不该顺手改掉产品收不收这个尺寸。其余逐条相同，包括"只认一个小写/大写的 x"。
bool parse_viewport_size(const std::string& text, int& width, int& height) {
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t')) begin++;
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t')) end--;
    const std::string trimmed = text.substr(begin, end - begin);
    std::size_t separator = std::string::npos;
    for (std::size_t i = 0; i < trimmed.size(); i++) {
        if (trimmed[i] != 'x' && trimmed[i] != 'X') continue;
        if (separator != std::string::npos) return false;   // 两个分隔符不是一个尺寸
        separator = i;
    }
    if (separator == std::string::npos || separator == 0 || separator == trimmed.size() - 1) return false;
    long long parsed_width = 0;
    long long parsed_height = 0;
    if (!parse_int(trimmed.substr(0, separator), parsed_width) ||
        !parse_int(trimmed.substr(separator + 1), parsed_height)) {
        return false;
    }
    if (parsed_width <= 0 || parsed_height <= 0) return false;
    if (parsed_width > gui::kMaxScreenshotSide || parsed_height > gui::kMaxScreenshotSide) return false;
    width = static_cast<int>(parsed_width);
    height = static_cast<int>(parsed_height);
    return true;
}

//   参数 -> 这一跑的请求。空 = 收下了；非空 = **点名拒绝**的那一句（什么都没做）。
//   逐条照 gui/viewport_cli.cpp 的 viewport_args_from_entry：顺序也照它（拒绝先说的那一句不同会让同一份
//   坏输入在两个入口上给两句理由）。那里的 refuse_for 把文本包成"[FAIL] entry '<入口>' ...; nothing was
//   done"；这一层给的是同一件事的一句（谁、为什么、什么都没做），措辞是这里写的。
std::string request_from_params(const Params& params, ViewportSceneRequest& request, std::string& backend_note) {
    request.model_path = value_of(params, "model");
    request.motion_path = value_of(params, "motion");
    request.camera_path = value_of(params, "camera");
    request.instances_spec = kDefaultInstancesSpec;
    if (!value_of(params, "instances").empty()) request.instances_spec = value_of(params, "instances");
    //   验收注入（只改这一跑的字节，不改产品）：入口那一支读的就是这一个变量，判据换启动器时期望值
    //   一个字节都不动。
    if (const char* corrupt = std::getenv("MMDM_VIEWPORT_CORRUPT_VERTEX")) {
        request.corrupt_vertex = corrupt;
    }

    //   「这个读数没有模型就装不出场景」是**这条读数自己的事实**：几何是求值器自己蒙皮出来的结果，
    //   没有模型就没有东西可装配。所以它在这里点名拒绝，而不是靠共享参数表里那个所有族共用的 bool
    //   （那句话说的是名字与含义，不是"这个入口能不能没有它"）。
    if (request.model_path.empty()) {
        return "viewport_dump requires --model <file.pmx>: the geometry it reports is the evaluator's own"
               " skinning result, and with no model there is nothing to assemble; nothing was done";
    }

    long long number = 0;
    for (const char* const name : {"start", "frame"}) {
        //   不给（或给了一个空串）= 那一格没有点名 ⇒ 用请求自己的默认值（入口那一侧也是这么读的）。
        if (!names(params, name) || value_of(params, name).empty()) continue;
        const std::string text = value_of(params, name);
        if (!parse_int(text, number)) {
            return "viewport_dump needs a decimal integer after --" + std::string(name) + ", got '" + text +
                   "' (a frame is a whole number); nothing was done";
        }
        if (number < 0) {
            return "viewport_dump does not take a negative --" + std::string(name) + " (the frame to evaluate"
                   " from and the frame to show both start at 0), got '" + text + "'; nothing was done";
        }
        if (number > 2147483647LL) {
            return "viewport_dump cannot take --" + std::string(name) + " " + text +
                   ": it does not fit in a frame number; nothing was done";
        }
        if (std::string(name) == "start") request.start_frame = static_cast<int>(number);
        else request.frame = static_cast<int>(number);
    }
    if (request.frame < request.start_frame) {
        return "viewport_dump cannot show frame " + std::to_string(request.frame) + " which is before --start " +
               std::to_string(request.start_frame) + ": the frame to show has to be evaluated first; nothing"
               " was done";
    }

    if (names(params, "print-vertices") && !value_of(params, "print-vertices").empty()) {
        const std::string text = value_of(params, "print-vertices");
        if (!parse_int(text, number)) {
            return "viewport_dump needs --print-vertices as a decimal integer, got '" + text +
                   "' (how many vertices to write is a whole number); nothing was done";
        }
        if (number < 0) {
            return "viewport_dump does not take a negative --print-vertices (0 already means all of them),"
                   " got '" + text + "'; nothing was done";
        }
        if (number > 2147483647LL) {
            return "viewport_dump cannot take --print-vertices " + text +
                   ": it does not fit in a vertex count; nothing was done";
        }
        request.print_vertices = static_cast<int>(number);
    }

    if (names(params, "viewport-size") && !value_of(params, "viewport-size").empty()) {
        const std::string text = value_of(params, "viewport-size");
        int width = 0;
        int height = 0;
        if (!parse_viewport_size(text, width, height)) {
            return "viewport_dump needs --viewport-size as decimal integers in WxH form, both sides above zero"
                   " and neither side above " + std::to_string(gui::kMaxScreenshotSide) +
                   " (for example 1280x800), got '" + text + "'; nothing was done";
        }
        request.width = width;
        request.height = height;
    }

    //   后端：判别法与入口那一侧逐条相同（gui/viewport_cli.cpp 的 resolve_rhi_request + 那一支的
    //   refuse_for）：环境变量先被读到，命令行那一个其次，两个来源打架时谁都不许靠猜赢。接受集合读的是
    //   **同一份**名单（session/viewport_backends.cpp），所以这一句与窗口那一侧说的是一件事。
    const char* env_backend = std::getenv("MMDM_RHI_BACKEND");
    const std::string env_name = env_backend == nullptr ? std::string() : std::string(env_backend);
    const std::string cli_name = value_of(params, "backend");
    const bool cli_given = names(params, "backend");
    const bool cli_accepted = !cli_given || backend_accepted(cli_name);
    const bool env_accepted = env_backend == nullptr || backend_accepted(env_name);
    //   拒绝先说的那一句也照入口那一支的顺序：命令行那个名字 -> 环境变量那个名字 -> 两个来源打架。
    if (cli_given && !cli_accepted) {
        return "viewport_dump cannot take --backend " + cli_name + ": it accepts " + accepted_backends_text() +
               ", and a misspelled name is never quietly turned into the default one; nothing was done";
    }
    if (!env_accepted) {
        return "viewport_dump cannot read $MMDM_RHI_BACKEND='" + env_name + "': it accepts " +
               accepted_backends_text() +
               ", and a misspelled name is never quietly turned into the default one; nothing was done";
    }
    if (cli_given && env_backend != nullptr && lower(cli_name) != lower(env_name)) {
        return "viewport_dump cannot take --backend " + cli_name + " together with $MMDM_RHI_BACKEND='" +
               env_name + "': neither source is allowed to win by guessing, so give only one of them (" +
               accepted_backends_text() + "); nothing was done";
    }
    if (cli_given) {
        backend_note = "requested_backend=" + lower(cli_name) + " (the --backend parameter)";
    } else if (env_backend != nullptr) {
        backend_note = "requested_backend=" + lower(env_name) + " ($MMDM_RHI_BACKEND)";
    }
    return {};
}

//   写文件那一步（照入口今天那一支）：同一份 JSON 字节，交给这个库把字节放到盘上的**那一条**路；
//   写完自己核一遍盘上那份的字节数 —— 否则答案里那一格就成了第二份"我以为写成了"的声明。
bool write_report(const std::string& path, const std::string& text, std::string* problem) {
    std::string error;
    if (!gui::timeline_detail::write_binary_file(path, text.data(), text.size(), &error)) {
        *problem = "viewport_dump: " + error;
        return false;
    }
    std::error_code fs_error;
    const auto on_disk = std::filesystem::file_size(std::filesystem::u8path(path), fs_error);
    if (fs_error || on_disk != text.size()) {
        *problem = "viewport_dump wrote '" + path + "' but the product on disk is " +
                   (fs_error ? std::string("unreadable (" + fs_error.message() + ")")
                             : std::to_string(on_disk) + " bytes") +
                   " while the report it wrote is " + std::to_string(text.size()) + " bytes";
        return false;
    }
    return true;
}

std::string scene_summary(const ViewportScene& scene) {
    std::size_t vertices = 0;
    std::size_t triangles = 0;
    for (const gui::ViewportInstanceData& data : scene.instances) {
        vertices += data.vertex_count;
        triangles += data.triangle_count;
    }
    return "frame=" + std::to_string(scene.frame) + " camera_source=" + scene.camera_source +
           " instances=" + std::to_string(scene.instances.size()) +
           " vertices=" + std::to_string(vertices) + " triangles=" + std::to_string(triangles) +
           " identity=" + scene.identity;
}

}  // namespace

Operator make_viewport_dump_operator() {
    Operator op;
    op.name = "viewport_dump";
    op.visibility = OperatorVisibility::Internal;   // 验收器械：注册、可点名调用，不进帮助与搜索
    op.summary =
        "assemble the viewport's scene headlessly and write it as one JSON report: the camera parameters and"
        " its matrices, each instance's transform and matrix, its vertex and triangle counts, the vertex"
        " values, and the sha256 of the bytes that get uploaded; the answer names the file it wrote (path,"
        " bytes, sha256) instead of carrying the report";
    //   顺序 = 入口那一行（gui/entries.cpp 的 viewport_dump：自己那几项在前，会话来源第 1 层与视口那一组
    //   在后）。帮助按它渲染，所以顺序本身就是这份声明的一部分。
    op.params = {
        {"output", true, true, "where that JSON is written", "", ParamType::Text},
        {"camera", false, true,
         "a camera VMD, optional; it wins over the camera track inside motion", "", ParamType::Text},
        {"frame", false, true, "the frame to show (default 0)", "", ParamType::Integer},
        {"instances", false, true, instances_help(), "", ParamType::Text},
        {"print-vertices", false, true, print_vertices_help(), "", ParamType::Integer},
        {"backend", false, true, backend_help(), "", ParamType::Text},
        {"model", false, true,
         "the model (.pmx) the geometry comes from; the evaluator's own skinning produces every vertex,"
         " normal and bone position this run reports. This reading needs it: with no model there is"
         " nothing to assemble", "", ParamType::Text},
        {"motion", false, true,
         "the motion (.vmd) to play; a camera track inside it is the camera source too", "", ParamType::Text},
        {"start", false, true, start_help(), "", ParamType::Integer},
        {"viewport-size", false, true, viewport_size_help(), "", ParamType::Text},
    };
    op.answer_carries_data = false;
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto output = params.find("output");
        if (output == params.end() || output->second.empty()) {
            result.refuse("viewport_dump requires --output <file>");
            return result;
        }
        ViewportSceneRequest request;
        std::string backend_note;
        if (const std::string problem = request_from_params(params, request, backend_note); !problem.empty()) {
            result.refuse(problem);
            return result;
        }
        if (!backend_note.empty()) {
            result.log.push_back(log_line(LogLevel::Info, "viewport_dump: " + backend_note +
                                                              " (this reading creates no render backend, so the"
                                                              " name decides nothing but whether it is one of the"
                                                              " accepted ones)"));
        }

        const ViewportScene scene = gui::build_viewport_scene(request);
        //   这一跑自己的日志（装配层那几行 [INFO]/[WARN]：注入、实例摆放、相机来源、身份）。逐实例那一段
        //   渲染留在**文件**里：同一份对象只有一条被读的渲染路径。
        for (const std::string& line : scene.log) result.log.push_back(line);
        if (!scene.ok) {
            //   装配不出来 = **跑了但判定否**（rc=1，不是拒绝：这一跑真的动过求值器）。入口那一支先印
            //   那句点名理由、再印一句"数据路径建不出来"，一个产物都不留 —— 照它，且文件一个字节都不写。
            if (!scene.error.empty()) result.log.push_back(log_line(LogLevel::Fail, scene.error));
            result.log.push_back(log_line(LogLevel::Fail,
                                          "viewport_dump: the data path cannot be built (the reason is named"
                                          " above)"));
            result.ok = false;
            return result;
        }

        const std::string json = gui::viewport_scene_json(scene, request);
        std::string write_problem;
        if (!write_report(output->second, json, &write_problem)) {
            result.log.push_back(log_line(LogLevel::Fail, write_problem));
            result.ok = false;
            return result;
        }
        const long long bytes = static_cast<long long>(json.size());
        const std::string digest = sha256_of_text(json);
        OperatorOutput product;
        product.role = "viewport_dump";
        product.path = output->second;
        product.bytes = bytes;
        product.sha256 = digest;
        result.outputs.push_back(product);

        char summary[1024];
        std::snprintf(summary, sizeof(summary), "viewport dump: wrote '%s' (%lld bytes, sha256 %s) | %s",
                      output->second.c_str(), bytes, digest.c_str(), scene_summary(scene).c_str());
        result.log.push_back(log_line(LogLevel::Ok, summary));
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_viewport_dump_registered = mmdm::add_operator(mmdm::make_viewport_dump_operator());
}  // namespace
