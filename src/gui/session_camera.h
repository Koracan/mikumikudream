// 票 34：**会话相机** —— 「此刻该用哪台相机」这件事在本仓的**唯一**实现。
//
// 票面原文（.scratch/gui-motion-editing/issues/34-session-camera.md）：
//   * 会话持有一台当前相机：有相机轨 ⇒ 取该帧；没有 ⇒ 默认相机；
//   * **视口与拾取都用它**（否则「所见即所拾」不成立 —— 票 16 披露第 3 条登记的正是这件事）；
//   * 采样**只许**用既有那唯一一份实现 eval/motion_sampler.h 的 sample_camera()（票 04）；
//   * **不许存两份相机**：会话相机按需算出来（由「场景相机轨 + 当前帧」决定）。
//
// 本文件怎么把这四条落地：
//   ① 采样 = sample_camera()（**一行调用**；这里没有第二份区间定位/插值/外推，也没有第二份欧拉约定）；
//   ② 默认值 = viewport_default_camera()（**只有这一份**默认值；票 16 已经把它提成公开函数，
//      本票只是把它的家从 viewport_scene.{h,cpp} 搬到本文件 —— 名字与数值一个字没变）；
//   ③ 相机来源**是说出来的**（SessionCamera::source）："motion(<路径>)" / "camera(<路径>)" /
//      "vmd-key-defaults"。注意 "vmd-key-defaults" 的意思是「**没读到相机**」，不是「读到了默认相机」
//      （票 14 §13.7 的记账：两者混起来会让「有相机轨却没生效」看起来像绿的）；
//   ④ 返回的是**一份值**、不是引用、更不是会话里的成员 —— 谁都不许把它存成第二份：存一份就会漂，
//      因为对象是「帧号」（票 15 的擦洗/播放每一下都在改它）。
//
// ★ 不缓存 ★：每问一次就按 (相机轨, 帧号) 现算一次（相机轨只有几个键，sample_camera 是一次区间查找）。
//   于是票 15 的「缓存只能是加速器」这条不变量对本文件**在结构上**不可能被破坏 —— 没有缓存可坏。
//   tests/test_34_session_camera.py 有一条用例把这件事钉住：$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one
//   让帧**数据**变成前一帧时（那正是票 15 的反证③），会话相机**仍然**是被请求那一帧的。
// ★★ 票 10（.scratch/gui-wiring）：本文件多了一个函数 —— "谁在赢" ★★
//
// 上面那些说的都是**会话相机**（MMD 语义、导出契约那一头）。票 10 加了**编辑器相机**
// （gui/editor_camera.h："看的方式"：中键轨道 / Shift+中键平移 / 滚轮推拉）。两台相机必须
// 有一个**唯一**的决定处，否则"画出来的"与"点下去的"会漂 —— 那个决定处就是下面的
// view_camera_at()：
//
//   * editor.active == false（没导航过 / 刚"对齐会话相机"）⇒ **会话相机**（就是上面的
//     session_camera_at()，一行都不多）；
//   * editor.active == true ⇒ **编辑器相机**（它自己也产出一台 CameraParameters，同一个类型）。
//
// 两条纪律：
//   ① session_camera_at() **不许**被编辑器相机污染 —— 它永远是"那台会话相机"，导出契约那一头
//      （write_motion_bytes / 场景相机轨）读的就是它。view_camera_at() 是它的**调用方**，不是它的一部分。
//   ② 只有**一处**叫"当前相机 = view_camera_at"：TimelineSession::camera_at()。装配
//      （viewport_scene.cpp）与拾取（gizmo_session.cpp 的 camera_view()）都调那一个 —— 于是
//      "装配用的与拾取用的是同一台"是结构性的（票 10 的头号判据）。
#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "gui/editor_camera.h"   // ★ 票 10：编辑器相机（"看的方式"）—— view_camera_at() 的第二个来源

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// VMD 相机**键**的默认值 —— 一个相机键都没有时用它，并且**必须**在 source / 日志里说出来
//（sample_camera() 的注释明确要求调用方自己处理 has_keys == false，别把它当成默认相机）。
// 数值出处 = nanoem 的相机键初始化（third_party/nanoem/vendor/nanoem/ext/document.c:549-556）：
//   fov = 30, distance = -45, is_perspective_view = true, look_at.values[1] = 10。
// 票 16：拾取的射线与视口用的是**同一个**默认相机 —— 提成公开函数，免得出现第二份默认值
//（两份默认值必然漂，而"拾取看不见的东西"是最难查的一类假绿）。
CameraParameters viewport_default_camera(FrameIndex frame);

// 会话相机的一帧：MMD 语义参数（票 04 的导出契约那一套，含派生的 eye）+ 「它从哪来」。
// 矩阵不在这里，因为矩阵还差一个 aspect（渲染细节）：谁要知道矩阵就调 eval/camera.h 的
// camera_view_projection(camera, aspect)（唯一那份投影约定），或者本文件的指纹函数。
struct SessionCamera {
    CameraParameters camera;    // 语义参数；矩阵 = camera_view_projection(camera, aspect)
    bool from_track = false;    // true = 这一帧来自相机轨；false = 一个相机键都没有 ⇒ 默认相机
    std::string source;         // "motion(<路径>)" / "camera(<路径>)" / "vmd-key-defaults" / "track"
};

// ★ 唯一的会话相机出口 ★
//
//   * keys 非空 ⇒ sample_camera(keys, frame)（票 04 的唯一采样实现），from_track = true，
//     source = source_label（label 为空时退成 "track"：说明「来源没被命名」，不许猜）；
//   * keys 为空 ⇒ viewport_default_camera(frame)，from_track = false，source = "vmd-key-defaults"。
//
// source_label 由装载方给（"motion(<路径>)" / "camera(<路径>)"），因为「轨道从哪读来的」只有装载方知道；
// 本函数**不**推导路径（推导第二份路径就会与装载方漂）。
// **不许**把返回值存起来当第二份相机 —— 它随 frame 变。
SessionCamera session_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label,
                                FrameIndex frame);

// ★★ 票 10：**谁在赢**（唯一一处）★★
//
//   * editor.active == false ⇒ session_camera_at(keys, source_label, frame)（**逐字**就是它）；
//   * editor.active == true  ⇒ 编辑器相机产出的那一台（editor_camera_parameters()），
//     source = "editor-camera"（**说出来的**：这一帧不是会话相机 —— 与 "vmd-key-defaults" 同一条纪律：
//     来源必须说出来，不许让"用错了相机"看起来像绿的）。
//
// 它**不是**第二份相机：两台都是 CameraParameters，返回的是一份**值**（不缓存、不持有）。
SessionCamera view_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label,
                             FrameIndex frame, const EditorCamera &editor);

// 相机**矩阵**的指纹：view 的 16 个 float32 + projection 的 16 个 float32（内存里的字节序）的 sha256。
// 「视口与拾取用的是同一台相机」这句话的字据：两边各自算一次这个指纹，必须逐字相同。
// tests/test_34_session_camera.py 用 Python 从 dump 出来的矩阵**独立**重算这个 sha256（不是自证）。
std::string session_camera_matrix_sha256(const CameraParameters &camera, float aspect);

}  // namespace gui
}  // namespace mmdm
