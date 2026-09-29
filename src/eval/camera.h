// 相机求值（票 04）：把相机键解成 **MMD 语义参数**，再由语义参数算 **视图/投影矩阵**。
//
// 两个函数是**硬边界**（本票的设计约束）：
//   ① 语义参数（CameraParameters，"VMD 字段"那几项）：MMD 语义与 VMD 的**表达能力一一对应**
//      —— 它同时是导出契约。它只能被"从相机键采样"这条路径写出来。
//   ② camera_view_projection()：把语义参数变成渲染用的视图/投影矩阵，**纯函数**，只读输入。
//      改投影约定（例如把 FOV 从垂直改成水平、把正交高度换个系数）**不许**影响 ① 的逐帧值。
//      所以 ① 里除了 eye 之外没有任何矩阵/约定相关的东西，而 eye 是 MMD 语义的派生量（见下）。
//
// ---- 「眼位置」怎么算：核实过的结论与证据 ----
//
// 结论（MMD 左手系、Y-up、原样，ADR-0008）：
//
//     eye = look_at + R(angle) * (0, 0, distance)          … (E)
//
// 其中 distance 是 VMD 键里的**原值**（真实 MMD 产物里是**负数**），
// R(angle) 与骨骼的欧拉构造**同一套**：R = Rx(x)*Ry(y)*Rz(z)（eval/math.h 的 quat_from_euler_xyz）。
//
// 等价写法（更贴 MMD 的"轨道相机"模型）：相机世界矩阵 W = T(look_at) * R(angle) * T(0,0,distance)，
// 即「先沿相机局部 +Z 平移 distance，再按 angle 旋转，最后平移到 look_at」；eye = W 的平移列，
// view = W 的逆。local +Z 就是视线方向（左手系/D3D 的 LH lookAt 约定：相机看向 +Z）。
//
// 证据链（三条独立来源 + 一条本仓真实数据）：
//   1. saba（本仓语义参考：ADR-0002「absorb saba source」，plan 第 10 节说"语义照 saba、剥掉 InvZ"）
//      src/Saba/Model/MMD/MMDCamera.cpp（saba master）：
//        view = translate(view, vec3(0, 0, abs(cam.m_distance)));
//        rot = rotate(rot, m_rotate.y, (0,1,0)); rot = rotate(rot, m_rotate.z, (0,0,-1));
//        rot = rotate(rot, m_rotate.x, (1,0,0)); view = rot * view;
//        m_eye = vec3(view[3]) + cam.m_interest;
//      结构 = interest + R*(0,0,|distance|)：**eye 是 look_at 绕 R 转出来的偏移**，不是独立的 eye 字段；
//      它取 abs() 正对应下面第 4 条说的"VMD 里 distance 是负数"。saba 内部是右手系（到处 InvZ），
//      所以逐轴符号不能照抄：把 z 取反的镜像 S=diag(1,1,-1) 剥掉（R_mmd = S*R_saba*S，且
//      S*Rx(t)*S=Rx(-t)、S*Ry(t)*S=Ry(-t)、S*Rz(t)*S=Rz(t)），saba 的 Ry(ry)*Rz(-rz)*Rx(rx)
//      映回 MMD 就是 Rx(rx)*Ry(ry)*Rz(rz) —— 与 (E) 一致。
//   2. three.js MMDLoader（社区实现，examples/jsm/loaders/MMDLoader.js 的 buildCameraAnimation，
//      r140 第 1815-1822 行）：
//        position.set(0, 0, -distance); center.set(pos[0],pos[1],pos[2]);
//        euler.set(-rot[0], -rot[1], -rot[2]); quaternion.setFromEuler(euler);
//        position.add(center); position.applyQuaternion(quaternion);
//      在 three.js（右手、+Z 朝向观察者 = MMD 的 z 镜像）里这**恰好**是 (E) 的镜像：
//      S*[T(look_at)*R*T(0,0,d)]*S = T(look_at)*[Rx(-rx)Ry(-ry)Rz(-rz)]*T(0,0,-d) —— 逐项对上。
//   3. nanoem 的 .pmm 相机（third_party/nanoem/vendor/nanoem/ext/document.c）：
//        :768  nanoemDocumentCameraGetDistance = position.values[2] - look_at.values[2];
//        :5539 SetDistance: position.values[2] = look_at.values[2] + value;
//        :554  camera keyframe 的默认距离 = -45（VMD 的默认相机距离就是这个负数）。
//      即「距离」在 MMD 里就是 eye 相对 look_at 的 Z 偏移量。注意 nanoem 这份 document 相机自相矛盾
//      （:691 默认 position.z=+45 与 :554 的 -45 符号相反），所以**只用它钉"距离 = Z 偏移"这个语义**，
//      符号由第 4 条定。
//   4. 本仓真实 MMD 数据定符号：.dsh/ground/oracle/oracle.jsonl（MMD v9.32 + MMDBridge 1.2.4 采的
//      那份第三方模型见证 + 那份第三方动作见证）frame 0：頭 z=-（数字按政策移除）、左目 z=-（数字按政策移除） ⇒ **模型面朝 -Z**；
//      而真实 MMD 相机产物（.dsh/ground/collect2/cam-authored*.vmd）的 distance 全是**负数**
//      （-45 / -51 / -57）。默认相机要看得见脸 ⇒ 眼必须在 -Z 侧 ⇒ 只有 (E)（distance 取原值、负号照传）
//      成立；取反（eye = look_at - R*(0,0,d)）会把默认相机放到模型背后。
//
// **未证到（记账，不许当已验证）**：MMD 自己的相机欧拉**次序**在本仓没有可跑的判据（跑不了 MMD 渲染）。
// saba 的相机代码与 mmd_tools 的 Blender 映射在「rx 与 rz 同时非零」时给出不同的合成次序
// （saba: Ry*Rz(-)*Rx；mmd_tools core/camera.py 走 Blender 的 YXZ 欧拉）。本文件取 (E) 的
// Rx*Ry*Rz —— 与 three.js 的镜像关系逐项吻合，也与本项目骨骼的欧拉构造同源；单轴取值三源一致。
// 视口（票 14）第一次真正出画面时应当用一张真实相机动作复核这一次序。
//
// **与 VMD 的边界**：这里只解算，不改 VMD 的读/写语义。相机键 24 字节插值块的组内字节序
// (x1, x2, y1, y2) 由 src/io/vmd_file.cpp:70 的 put_camera_interpolation 与
// tests/test_24_camera_interp_byte_order.py 钉着；采样器**复用** src/eval/motion_sampler.cpp 的
// vmd_bezier_*（控制点 (x/127, y/127)、y 不反转），不另发明一套读法。
#pragma once

#include "core/scene.h"
#include "eval/math.h"

namespace mmdm {

// MMD 语义的相机参数（导出契约）。字段与 VMD 相机键一一对应（帧号/注视点/欧拉角/距离/视野角/透视开关），
// 只有 eye 是从前三项推出来的**派生量**（VMD 里没有这个字段）。
//
// 为什么把 eye 也放在这里：CONTEXT.md 的用户故事要的是「距离/眼位置/旋转/FOV/透视」这一组；
// 而它是 look_at/angle/distance 的确定函数（见上面 (E)），所以它属于语义层，**不属于**渲染层 ——
// 采样器负责把它算好，矩阵函数只读它（改了矩阵函数不会回头改它）。
struct CameraParameters {
    FrameIndex frame = 0;         // 时间轴帧号（整数帧，CONTEXT.md 的「时间轴」）
    Vec3 look_at;                 // VMD 的注视点（原值，MMD 坐标与单位）
    Vec3 angle;                   // VMD 的欧拉角（弧度，原值）
    float distance = 0.0f;        // VMD 的距离（原值；真实 MMD 文件里是负数）
    float fov_degrees = 30.0f;    // VMD 的视野角（度）—— **垂直** FOV（证据见 camera.cpp 的投影段）
    bool perspective = true;      // VMD 的透视开关（true = パース有り）
    Vec3 eye;                     // 派生：eye = look_at + R(angle)*(0,0,distance)
};

// (E) 的唯一实现处。纯函数，不改任何输入。
Vec3 camera_eye(const Vec3& look_at, const Vec3& angle, float distance);

// 渲染细节（这三个常量只属于矩阵函数，改它们**不影响**语义参数）：
//   * 裁剪面：mmd_tools core/camera.py 的 convertToMMDCamera 把 Blender 相机设成
//     clip_end = 500*scale（scale=0.08 ⇒ 500 MMD 单位）、clip_start 保持 Blender 默认 0.1（= 1.25 MMD 单位）；
//   * 平行投影的垂直视野高度 = (25/45)*|distance|：同一个文件的 addDrivers 用驱动器表达式
//     '25*(-$dis if $dis<0 else $dis)/45' 把 MMD 的距离映射成 Blender 的 ortho_scale，而那个相机
//     设了 sensor_fit='VERTICAL' ⇒ ortho_scale 就是**垂直**视野高度（25/45 是它自己的标定常数）。
constexpr float kCameraNearClip = 1.25f;
constexpr float kCameraFarClip = 500.0f;
constexpr float kCameraOrthoHeightPerDistance = 25.0f / 45.0f;

struct CameraViewProjection {
    Mat4 view;         // 世界 -> 相机（行主序，平移在 3/7/11，MMD 左手系）
    Mat4 projection;   // 相机 -> 裁剪（左手系、z 从 [near,far] 映到 [0,1]，与 D3D/MMD 的 +Z 朝前一致）
};

// ② 语义参数 -> 视图/投影矩阵。**纯函数**：只读 camera，不写回、不读全局。
//   * view = W 的逆，W = T(eye)*R(angle)（R 与语义层的 (E) 同一套欧拉）；
//   * projection：perspective=true 时是**垂直** FOV 的左手透视（aspect = 宽/高，必须 > 0）；
//     false 时是正交，垂直高度 = kCameraOrthoHeightPerDistance*|distance|。
// 非法输入（aspect <= 0、正交时 |distance| = 0、fov 越界）按 camera.cpp 注释里的方式夹住，不产生 nan/inf。
CameraViewProjection camera_view_projection(const CameraParameters& camera, float aspect);

}  // namespace mmdm
