#pragma once

#include <string>
#include <vector>

namespace mmdm {

//   会话状态那一份（26 格，外加按请求点名才给的那三族读数）的**有类型的来源**。
//
//   那 26 格里有**一格**是会话自己那本账的行数（account_lines）：账的内容是会话发生过什么
//   （真的动了会话的动作各一行），而这一格里只有那个**数** —— 账那一列没有面向脚本的读者。
//   另一格是**保存点**（dirty）：这份会话的编辑数据比上一次装载 / 上一次存盘时更靠后了没有。
//   它落在**会话**这一侧，因为它是会话自己的事实（装了什么都不影响它）：装载与存盘成功各记一次
//   存盘点，此后每一次真的写到编辑数据的步都会让编辑版本号往前走 —— 两格一比就是这一格。
//
//   为什么住会话那一层（src/session），不住前端那一侧（src/cli 或 src/gui）：
//   这一份说的是**会话**的形状 —— 有没有会话、装载了什么、站在哪一帧、撤销到哪里、物理与预览各是什么
//   —— 而会话实现就在这一层（上一层只许组合、选路与提问，不许自己实现一份业务），四类前端都是它的
//   读者。住 src/gui 会把形状关进一个不链 Qt 就用不了的单元（mmdm.exe 与算子那一侧读不到它，而"这条
//   动作要窗口"那条分层恰好要求反过来：下面的层不依赖上面的层）；住 src/cli 则等于让一个前端拥有
//   所有人共用的形状。算子 API（mmdm_operators）那一层不认识会话，所以它也不可能是这一份的家。
//
//   形状只写在这里：**唯一**的"结构 → 数据文本"是下面那个 session_state_text()。它交哪些格子、
//   按什么顺序、哪几格什么时候缺席，读的都是 session_state_cells() 那一张声明表 —— 前端再拼一遍
//   就是同一个事实的第二处来源（手拼的坏处正在这里：格子数、键序与缺席规则会各写一遍）。

//   每一格**什么时候在**：时机按**族**分，序列化点照它决定交不交那一格。
//
//   为什么按族而不是笼统的"点名才给"：那三族各有各的指针，笼统地判"有人点了名"会让"只点了外观"
//   的那一份去读**没被点名**那一族的值（读到的是一份不存在的证据）。一格一格对着自己那一族的
//   指针，这件事在构造上就不成立。
enum class SessionCellWhen {
    Always,                       // 信封那两格：不管有没有会话都在
    WithTheSession,               // 会话自己那 24 格：**没有会话对象**时整个缺席（不是空串、不是 0）
    WhenEvidenceIsNamed,          // 点名要证据那一条的答案
    WhenAppearanceIsNamed,        // 点名要外观那一条的答案
    WhenDigestIsNamed,            // 点名要摘要那一条的答案
    WhenTheDigestIsAboutAFrame,   // 摘要里那一格"这是哪一帧"：与某一帧无关的那一份缺席（不是 -1）
};

//   「这一格是哪一格」：枚举给出身份，名字是交出去的那个键。
//   这一份说的是**会话**：它里面没有「有没有窗口」这个概念 —— 那一格属于宿主（谁在问），不属于会话，
//   所以它不在这一张表里（从前有一格 has_window：每个宿主把自己那一格交进来，会话自己一无所知）。
enum class SessionCell {
    Surface, HasSession,
    HasModel, HasMotion, ModelPath, MotionPath, ModelName,
    Frame, WorldFrame, StartFrame, EndFrame,
    UndoDepth, UndoCursor, SelectedBone, SelectedBoneName, Bones, AccountLines,
    FromProject, ProjectPath, Profile, Substeps, StepSeconds, Physics, Preview, Dirty, RenderDevice,
    ProductBytes, ProductSha256,
    UploadIdentity, UploadBatchSha256, UploadFrame, UploadVertices, UploadIndices,
    DigestScope, DigestValue, DigestFrame,
};

struct SessionCellDecl {
    SessionCell cell;
    const char* name;
    SessionCellWhen when;
};
const std::vector<SessionCellDecl>& session_state_cells();

//   会话"在看哪一份预览"那一格的**两个取值**（那一格就是 Preview）。它们住这里而不住前端那一侧：
//   这一格是**会话**的一格，而这一层就是会话；反过来的话（这一层去读界面层那一份常量）下面的层
//   就依赖了上面的层。前端那一侧（含不链 Qt 的命令行程序）都是它们的读者，读的是同一份。
//     * 导出预览：世界从起始帧连续跑到你站的那一帧，逐位可复现（交付与判据读的那一份）；
//     * 实时预览：世界带着此刻的状态继续走，不可复现（编辑时看的那一份）。
constexpr const char* kPreviewExport = "export";
constexpr const char* kPreviewRealTime = "real-time";

//   这一台宿主用哪个渲染器那一格的闭集文本；两个名字的拼法住在 cpu_render/renderer.h。
//   这一层只借名字：会话不认识像素，它记的是"这一台宿主选了哪一个"。
std::string render_device_names_text(const std::string& separator);

//   会话自己那 24 格的值（**现读**出来的一份，不是缓存的一份）。
struct SessionStateCells {
    bool has_model = false;
    bool has_motion = false;
    std::string model_path;         // 原样回显（相对路径就是相对路径）
    std::string motion_path;
    std::string model_name;         // PMX 里的模型名
    long long frame = -1;           // 游标停在哪一帧（-1 = 还没求值过 / 没有会话）
    long long world_frame = -1;     // 世界真的停在哪一帧（与游标分开报）
    long long start_frame = 0;
    long long end_frame = 0;        // **活**末帧（编辑之后会变）
    long long undo_depth = 0;
    long long undo_cursor = 0;
    long long selected_bone = -1;
    std::string selected_bone_name;
    long long bones = 0;
    long long account_lines = 0;
    bool from_project = false;
    std::string project_path;
    std::string profile;
    long long substeps = 0;
    double step_seconds = 0.0;
    bool physics = false;
    std::string preview;            // 会话此刻在看哪一份预览
    //   保存点：编辑数据比上一次装载 / 上一次存盘时更靠后了没有（装载之后、存盘成功之后都是 false）。
    bool dirty = false;
    std::string render_device;      // 这一跑用哪个渲染器（闭集见下面那两个名字）
};

//   点名要的那三族读数：它们**不是**那 26 格的一部分（状态每一份都一样，这三族只属于点了名的那条
//   请求）。没点名时对应的那个指针是空的 ⇒ 那几格**缺席**（不是空串、不是上一次装配出来的那几格）。
struct SessionEvidence {
    long long product_bytes = 0;
    std::string product_sha256;
};

struct SessionAppearance {
    std::string identity;
    std::string batch_sha256;
    long long frame = 0;
    long long vertices = 0;
    long long indices = 0;
};

struct SessionDigest {
    std::string scope;
    std::string value;
    long long frame = -1;   // < 0 ⇒ 这一份与"某一帧"无关 ⇒ digest_frame 那一格缺席
};

struct SessionState {
    std::string surface;                 // 这份答案从哪个前端出去（"session" / "console" / …）
    bool has_session = false;
    //   空 = 这个前端**没有会话对象**：这份答案只有信封那两格（今天 WindowSessionAccess 那条
    //   no-session 答案就是它）。它与"会话开着没有"（has_session）是两件事 —— 有会话对象但没
    //   装载过模型时，那一格里别的 24 格照旧都在。
    const SessionStateCells* cells = nullptr;
    const SessionEvidence* evidence = nullptr;
    const SessionAppearance* appearance = nullptr;
    const SessionDigest* digest = nullptr;
};

//   结构 → 数据文本：**唯一**一处。键序 = 声明表的顺序；哪几格什么时候缺席也照那张表。
std::string session_state_text(const SessionState& state);

}  // namespace mmdm
