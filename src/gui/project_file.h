// 票 20：**工程文件**（自研 JSON，ADR-0006）的格式层 —— 文档模型 + 确定性读写 + 引用路径。
//
// ★ 这个文件是什么 ★
//
// 工程文件只活在内部（ADR-0010：删掉它，交付的 PMX + VMD 依然完整）。它承载的是**会话里那份
// 编辑数据**，不是"源的路径"：
//   * 模型/动作的**引用** = 相对工程文件的路径（ADR-0006：工程可整体移动、可进版本控制）；
//   * **动作本身**（编辑后的 Motion：骨/形态/IK 轨道 + 场景相机轨，含 file_record / raw_name_field /
//     raw_interpolation 那三份"内部表示装不下"的字节）= 内嵌在文件里。
//     ★ 为什么必须内嵌 ★：GUI **从不写源 VMD**（票 33/36 的口径），只存一个路径的话存盘就丢工作。
//   * 场景级别的状态：实例变换、时间轴起点、场景相机轨、重力、场景对象的索引。
//   * 视口状态（会话相机矩阵用的 aspect + 游标停在哪一帧）与会话选项（profile/substeps/帧缓存）。
//   * ★ 约束图（.ikgraph）★：按 ADR-0011 的补记**进**工程文件，但**当不透明 blob** ——
//     本文件只搬运它的字节，**绝不解析它的内容**（用的时候（会话）才交给唯一解析器；对不上模型就拒绝）。
//     版本号写在 format 里；承载形状（text / hex）也记在 blob 自己的 format 字段里。
//
// ★ 三条硬要求（票 17 转达的）写在类型上 ★
//
//   1. **动作本身**进文件（见上，不是只存 VMD 路径）；
//   2. end_record / end_live **只是装载记录**：末帧是**派生量**（VMD 里没有这个字段），
//      装载之后由会话**从键重算**（timeline.cpp 的 true_max_key_frame）——**不许**用文件里的值
//      覆盖重算出来的活值（票 36 的两值并存口径）；
//   3. raw_name_field / raw_interpolation / file_record 那份字节级信息**装得下**（见下），于是
//      "编辑数据逐位回到过去"跨存盘**成立**；装不下的那部分（例如非有限浮点）**点名拒绝**，
//      绝不静默降级。
//
// ★ 逐字节往返（判据）★
//
//   project_write() 是**确定性**的（同一份 doc -> 同一串字节），project_read(project_write(d))
//   再 project_write() 得到**同一串字节**。为此：
//     * 已知字段按**固定顺序**规范化写出（浮点 %.9g —— float32 逐位往返）；
//     * **未知成员原样保留**：读进来的每一层对象都记下"我不认识的那些成员"的**原样文本**，
//       写出去时按原顺序附在该对象**末尾** —— 于是"我的输出 -> 读 -> 写"是**不动点**，
//       而且换一版程序加字段之后旧程序也不会把新字段悄悄丢掉。
//     * 二进制字节（raw_* / 图 blob 的 hex 承载）一律 hex：JSON 字符串对任意字节**不是**逐字节的
//       （既有的 json::quote 会把非法 UTF-8 换成 U+FFFD —— 那正是"静默降级"）。
//       名字/路径这类**给人看**的字符串：合法 UTF-8 就写文本，否则写 <key>_hex（两条路都逐字节）。
#pragma once

#include "core/scene.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 版本就在 format 里（"<名字>/<版本>"）。比本程序新 => **拒绝**（不许把未来当今天读）。
constexpr const char *kProjectFormatName = "mmdm.project";
constexpr int kProjectFormatVersion = 1;
constexpr const char *kProjectFormat = "mmdm.project/1";

// 图那份 blob 的承载格式标记（诊断用；读侧**不**据此解析内容 —— 内容只有唯一解析器认识）。
constexpr const char *kProjectIkGraphFormat = "mmdm.project.ikgraph/1";

// 一个**原样保留**的未知成员：源文件里 "key": value 那一段的**原文**（不含前导空白）。
// 写出去时按原顺序附在所属对象的末尾 —— 这就是"未知字段原样保留"。
struct ProjectUnknownMember {
    std::string text;
};

// 一个模型实例的工程记录。**没有**模型自己的名字/骨架/顶点：那些是**资产**的属性，
// 只有一处真值（盘上那份 PMX），装载时现读（两份必然漂）。
struct ProjectModel {
    std::string reference;        // 相对工程文件的模型路径（'/' 分隔）
    std::string motion_source;    // 相对工程文件的**源动作**路径（诊断：动作本身在本文件里内嵌）
    InstanceTransform transform;
    Motion motion;                // ★ 编辑后的动作本身 ★（含 file_record / raw_* 那一份字节）
    std::vector<ProjectUnknownMember> unknown;
};

// 视口状态：会话相机**矩阵**用的 aspect + 游标停在哪一帧。
// 尺寸 / RHI / 渲染细节**不进**文件（它们不改变任何编辑数据，也不是会话的可断言状态）。
struct ProjectViewport {
    float camera_aspect = 1.6f;
    int frame = 0;
    std::vector<ProjectUnknownMember> unknown;
};

// 会话选项（重开一个会话要用的那些"装载记录"）。
struct ProjectSessionOptions {
    std::string profile = "stable";
    int substeps = 2;
    bool frame_cache = true;
    std::vector<ProjectUnknownMember> unknown;
};

// 约束图的**不透明** blob（ADR-0011 的补记）。
//   * bytes —— 原始字节（本文件只搬运，绝不解析内容）；
//   * format —— 承载格式标记（诊断；"text" 承载时也照样有）；
//   * source —— 这份图当初是从哪来的（相对路径，诊断）。
struct ProjectIkGraph {
    bool present = false;
    std::string format;
    std::string source;
    std::string bytes;
    std::vector<ProjectUnknownMember> unknown;
};

struct ProjectDocument {
    std::string format = kProjectFormat;
    std::string project_path;      // 工程文件自己的路径（引用相对它解析；写盘时填）
    std::vector<ProjectModel> models;
    std::vector<SceneObject> objects;
    std::vector<CameraKeyframe> scene_camera_keys;   // 场景级相机轨（core/scene.h:585）
    int fps = kTimelineFPS;
    int start_frame = 0;
    // ★ 两值并存（票 36 的口径）★：
    //   end_record = **装载记录**（文件里那一份，只作诊断）；end_live = 写盘那一刻的活值（也是记录）。
    //   装载之后 scene_.timeline.end 由**键**重算 —— 谁都不许拿这两个数覆盖它。
    int end_record = 0;
    int end_live = 0;
    Vec3 gravity{0.0f, -98.0f, 0.0f};
    ProjectViewport viewport;
    ProjectSessionOptions session;
    // transform / timeline 这两层也是**我们自己的对象**（形状固定），未知成员照样原样保留
    //（motion 以下的那些层装不下 —— 见 .cpp 顶上的口径）。
    std::vector<ProjectUnknownMember> transform_unknown;
    std::vector<ProjectUnknownMember> timeline_unknown;
    ProjectIkGraph graph;
    // 未知成员：**每一层各一份**（scene 那一层与顶层各一份 —— 合成一份会让两层互相覆盖）。
    std::vector<ProjectUnknownMember> scene_unknown;
    std::vector<ProjectUnknownMember> unknown;
};

// ---- 读写（两个方向都确定性）----

// 序列化：同一份 doc 两次调用逐字节相同。失败（非有限浮点这类 JSON 装不下的东西）=> false + error。
bool project_write(const ProjectDocument &doc, std::string *out, std::string *error);

// 解析。失败 => false + error（点名：位置 + 原因 / 版本比程序新 / 缺必需字段）。
// ★ 缺必需字段一律**拒绝**：不许静默用默认值（票面 Checklist 的最后一条）。
bool project_read(const std::string &text, ProjectDocument *out, std::string *error);

// ---- 引用路径（唯一实现；'/' 分隔、相对工程文件所在目录）----

// 把 target（绝对或相对当前工作目录的路径）写成**相对 from_file（工程文件）**的 '/
std::string project_relative_reference(const std::string &from_file, const std::string &target);
// 把引用解析成可打开的路径（相对 from_file 的目录；引用本身是绝对路径时原样）。
std::string project_resolve_reference(const std::string &from_file, const std::string &reference);

// 十六进制（判断/编解码只一份；测试与实现共用同一把尺子）。
std::string project_hex_encode(const std::string &bytes);
bool project_hex_decode(const std::string &text, std::string *bytes, std::string *error);

// 那份 blob 的**承载**（写出去时用的那一种）：合法 UTF-8 ⇒ "text"（逐字节文本），否则 "hex"。
// 它只是**诊断**（读侧不据此判断什么；blob 的内容本层从不解析 —— 用的时候才交给唯一解析器）。
const char *project_blob_carrier(const std::string &bytes);

}  // namespace gui
}  // namespace mmdm
