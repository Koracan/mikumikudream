#include "gui/param_groups.h"

#include "gui/screenshot.h"   // 画面宽高的默认值住在那儿：这里不写第二份字面量
#include "session/timeline.h"     // 会话请求自己的默认值住在那儿：起始帧不是这里第二份字面量

#include <cstdio>
#include <cstdlib>
#include <utility>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

// 帮助句里的默认值**不是**第二份字面量：它从会话请求自己的默认字段取，改那边一句，这边跟着走。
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
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer),
                  "the first frame of the range this run evaluates (default %d)",
                  TimelineRequest().start_frame);
    return std::string(buffer);
}

//   --preview：那一列取值与默认值都不是第二份字面量（名字来自 session/preview_modes.h 那两个常量）—— 这里
//   写的只有"这两个名字是同一个参数的两种取值"这一件事。**默认值不印在这里**：它是会话那一格的事
//   （有真窗口且画得出来 ⇒ 实时预览，否则 ⇒ 导出预览），印一个字面量就会变成第二份真相。
std::string preview_help()
{
    return std::string("which preview this session is in: '") + kPreviewExport +
           "' runs the world continuously from the start frame to the frame asked for (bit-for-bit reproducible; "
           "what delivery and criteria read), '" + kPreviewRealTime +
           "' continues from the state it has and no scrub resets it, backwards included (the one you look at). "
           "Not given: a session with a real window that can really draw runs the real-time preview, any other "
           "session runs the export preview. The live cell is session state and set_preview changes it: it is not "
           "the project's.";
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

// 会话来源，第 1 层：**三族都实现**的那三项（几何、动作、起始帧）。
// 顺序 = 表里的顺序（帮助按它渲染，所以顺序本身就是这份声明的一部分）。
//
// 这一层声明的是**名字与含义**，它不声明「这个入口能不能没有它」：视口那两条路没有模型就装不出场景，
// 所以它们在取值期点名拒绝（gui/viewport_cli.cpp）；时间轴 / 手柄 / 脚本那几族照样收下。必填是每个
// 入口自己的事实 —— 把它写成共享声明里那个 bool，「视口必须有模型」就会对所有族都成立，而它对别的族
// 并不成立。
const std::vector<EntryParam>& session_source_params()
{
    static const std::vector<EntryParam> kParams = {
        {"model", false, true,
         "the model (.pmx) the geometry comes from; the evaluator's own skinning produces every vertex, "
         "normal and bone position this run reports"},
        {"motion", false, true,
         "the motion (.vmd) to play; a camera track inside it is the session's camera source too"},
        {"start", false, true, start_help()},
    };
    return kParams;
}

// 会话来源，第 2 层：**时间轴 / 脚本 / 手柄**三族实现（视口只看一帧：既没有末帧，也没有物理）。
// 这一层**没有**被视口那一族接过去：它装场景时根本不读 profile / 子步 / 约束图，接过去等于在帮助里
// 声明三个它不接受的参数 —— 那正是本 epic 要拆掉的「帮助对用户说了谎」。
//
//   --profile 的默认值**不写进这一句**：时间轴那一族的默认是 stable（真的推进物理），手柄那一族的
//   默认是 none（纯 FK）—— 两个默认值真的不同，而把它们统一要改手柄那一族的产物字节，不在
//   「一份声明」这一轮的射程里。于是这一句声明的是含义，默认值是每个入口自己的行为事实，
//   由 tests/test_89 按行为判。
const std::vector<EntryParam>& session_range_params()
{
    static const std::vector<EntryParam> kParams = {
        {"profile", false, true,
         "the physics profile by name or path, or none for pure FK/IK with no stepping at all"},
        {"substeps", false, true,
         "physics substeps per frame; not given means the profile's own default, and a profile of none "
         "steps nothing at all"},
        {"end", false, true, "the last frame of the range (default: the motion's last frame)"},
        {"ik-graph", false, true,
         "the constraint graph (.ikgraph) this session holds; without it there is no IK grab takeover"},
    };
    return kParams;
}

// 会话来源，第 3 层：**只有时间轴 / 脚本**那一族实现的这几项。它不接的两族各有理由：
//   · camera-aspect：手柄那一族的画面宽高比**就是** --viewport-size 那一对像素（装配与拾取读的是同一
//     对数），另立一个 camera-aspect 就是「一个名字两个意思」—— 正是这一组要拆掉的东西；视口那一族
//     同理，它的宽高比也来自那一对像素。
//   · project-load / no-frame-cache / preview：手柄与视口两族**没有实现**（工程装载、帧缓存与世界从
//     哪开始都住在会话装载那条路上），把它们接过去同样等于声明一个入口不接受的参数。
const std::vector<EntryParam>& session_load_params()
{
    static const std::vector<EntryParam> kParams = {
        {"project-load", false, true,
         "open the session from this project file instead; every other session-source parameter is inside that "
         "file, so it is refused together with them"},
        //   世界的起点**不在**工程文件里（它是"看的方式"，不是编辑数据 —— 与编辑器相机同一个形状，
        //   每次会话回默认），所以它与 project-load 并存，不进那条互斥判决。
        {"preview", false, true, preview_help()},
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
//   名字 -> 那份声明。它是一张**索引**（每层一行），不是第二份参数表：名字、必填与那句话都还在
//   各自那一份里，这里只是让 member_param 找得到它们。
const std::vector<std::pair<std::string, const std::vector<EntryParam>*>>& tier_index()
{
    static const std::vector<std::pair<std::string, const std::vector<EntryParam>*>> kIndex = {
        {"session_source_params", &session_source_params()},
        {"session_range_params", &session_range_params()},
        {"session_load_params", &session_load_params()},
        {"viewport_params", &viewport_params()},
    };
    return kIndex;
}

//   某一层里的那一项，原样返回（找不到是写错了声明，不是用户能碰到的路径，所以这里直接停下）。
EntryParam member_param(const std::string& tier, const std::string& member)
{
    for (const auto& row : tier_index()) {
        if (row.first != tier) continue;
        for (const EntryParam& param : *row.second) {
            if (param.name == member) return param;
        }
    }
    std::fprintf(stderr, "[FAIL] parameter group %s has no member %s\n", tier.c_str(),
                 member.c_str());
    std::fflush(stderr);
    std::abort();
}

const std::vector<EntryParam>& viewport_params() {
    //   那一句里的默认值不是第二份字面量：同样从那两个常量取（改那边一句，这边跟着走）。
    static const std::vector<EntryParam> kParams = {
        {"viewport-size", false, true, viewport_size_help()},
    };
    return kParams;
}

}  // namespace gui
}  // namespace mmdm
