#include "gui/param_groups.h"

#include "gui/screenshot.h"   // 画面宽高的默认值住在那儿：这里不写第二份字面量
#include "gui/timeline.h"     // 会话请求自己的默认值住在那儿：profile 与画面宽高比不是这里第二份字面量

#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

// 帮助句里的默认值**不是**第二份字面量：它从会话请求自己的默认字段取，改那边一句，这边跟着走。
std::string profile_help()
{
    char buffer[320];
    std::snprintf(buffer, sizeof(buffer),
                  "the physics profile by name or path, or none for pure FK/IK (default %s, which really "
                  "advances physics)",
                  TimelineRequest().profile.c_str());
    return std::string(buffer);
}

std::string aspect_help()
{
    char buffer[200];
    std::snprintf(buffer, sizeof(buffer),
                  "the picture aspect the session camera matrix uses (default %g = 1280/800)",
                  static_cast<double>(TimelineRequest().camera_aspect));
    return std::string(buffer);
}

std::string start_help()
{
    char buffer[240];
    std::snprintf(buffer, sizeof(buffer),
                  "the first frame of the range (default %d; the first frame advances its substeps like "
                  "every other frame)",
                  TimelineRequest().start_frame);
    return std::string(buffer);
}

//   --viewport-size：它在视口与手柄两族里是**同一个意思**（视口自己的像素，只喂相机矩阵的
//   aspect），默认值也不是第二份字面量。
std::string viewport_size_help()
{
    char buffer[220];
    std::snprintf(buffer, sizeof(buffer),
                  "the viewport pixels as WxH, both sides above zero (default %dx%d); assembly and "
                  "picking read this one pair",
                  kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    return std::string(buffer);
}

}  // namespace

// 会话来源组：模型、动作、工程装载、profile、子步、起止帧、约束图、帧缓存、画面宽高比。
// 顺序 = 表里的顺序（帮助按它渲染，所以顺序本身就是这份声明的一部分）。
const std::vector<EntryParam>& session_source_params()
{
    static const std::vector<EntryParam> kParams = {
        {"model", false, true,
         "the model (.pmx) to load; bone, vertex and normal fingerprints come from the evaluator's own skinning"},
        {"motion", false, true,
         "the motion (.vmd) to play; its last frame is the end of the range unless --end says otherwise"},
        {"project-load", false, true,
         "open the session from this project file instead; every other session-source parameter is inside that "
         "file, so it is refused together with them"},
        {"profile", false, true, profile_help()},
        {"substeps", false, true,
         "physics substeps per frame; the value has to be one this profile accepts, and with --profile none "
         "there is no stepper, so it is refused"},
        {"start", false, true, start_help()},
        {"end", false, true, "the last frame of the range (default: the motion's last frame)"},
        {"ik-graph", false, true,
         "the constraint graph (.ikgraph) this session holds; without it there is no IK grab takeover"},
        {"no-frame-cache", false, false,
         "turn the frame cache off; it is only an accelerator and every byte of the result stays the same"},
        {"camera-aspect", false, true, aspect_help()},
    };
    return kParams;
}

const std::vector<EntryParam>& scrub_params()
{
    static const std::vector<EntryParam> kParams = {
        {"scrub", false, true,
         "frames to scrub to, in the order given, comma separated (for example 0,1,2,30)"},
    };
    return kParams;
}

const std::vector<EntryParam>& play_params()
{
    static const std::vector<EntryParam> kParams = {
        {"play", false, true,
         "first-last frames to play through, one frame at a time (for example 0-40)"},
    };
    return kParams;
}

const std::vector<EntryParam>& output_params()
{
    static const std::vector<EntryParam> kParams = {
        {"project-save", false, true,
         "after the run, write the session's current state to this project file (saving is not undoable)"},
        {"project-write-motion", false, true,
         "write the session's motion as VMD bytes to this path"},
        {"project-write-graph", false, true,
         "write the session's constraint graph to this path (refused by name when the session holds no graph)"},
    };
    return kParams;
}

// 视口组：装配与拾取用的那一对画面宽高。它**不是**会话来源的一部分（那里管的是会话从哪儿来），
// 但它同样是"一个名字在两族里是同一个意思"的那一类，所以它也住在这份声明里。
// 默认值不是第二份字面量：同样从那两个常量取。
const std::vector<EntryParam>& viewport_params() {
    //   那一句里的默认值不是第二份字面量：同样从那两个常量取（改那边一句，这边跟着走）。
    static const std::vector<EntryParam> kParams = {
        {"viewport-size", false, true, viewport_size_help()},
    };
    return kParams;
}

std::string session_source_flag_lines(const std::vector<std::string> &still_plain_flags) {
    //   这一段是**过渡段**：还没迁成入口的那几族仍然按 flag 收会话来源那几个名字。名字与含义从
    //   上面那一份声明取（不重抄一遍），而 still_plain_flags 只是「还有哪个族按 flag 收它」这
    //   一个事实 —— 它随着那几个族各自迁走而变短，最后整段空掉、整段消失。
    const std::size_t column = 24;
    const std::size_t width = 96;
    std::string out;
    for (const EntryParam &param : session_source_params()) {
        bool still_a_flag = false;
        for (const std::string &name : still_plain_flags) {
            if (name == param.name) still_a_flag = true;
        }
        if (!still_a_flag) continue;
        std::string head = std::string("  --") + param.name;
        if (param.takes_value) head += " <value>";
        const std::string indent = std::string(column, ' ');
        if (head.size() < column) {
            head += std::string(column - head.size(), ' ');
        } else {
            out += head + "\n";
            head = indent;
        }
        const std::string &body = param.help;
        std::size_t at = 0;
        bool first = true;
        while (at < body.size()) {
            const std::size_t room = first ? column : width;
            std::string piece;
            while (at < body.size() && (piece.empty() || piece.size() + 1 < room)) {
                const std::size_t space = body.find(' ', at);
                const std::size_t end = space == std::string::npos ? body.size() : space;
                piece += body.substr(at, end - at);
                piece += ' ';
                at = end + 1;
            }
            if (!piece.empty()) piece.pop_back();
            out += (first ? head : indent) + piece + "\n";
            first = false;
        }
    }
    return out;
}

const std::vector<std::string>& session_source_names()
{
    static const std::vector<std::string> kNames = [] {
        std::vector<std::string> names;
        for (const EntryParam& param : session_source_params()) names.push_back(param.name);
        return names;
    }();
    return kNames;
}

}  // namespace gui
}  // namespace mmdm
