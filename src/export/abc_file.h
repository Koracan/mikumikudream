// ABC（Alembic / Ogawa）逐帧蒙皮顶点写出器（票 07 拥有 src/export/）。
//
// 这一层只做一件事：把「固定拓扑 + 逐帧最终顶点位置」写成一个外部软件（无头 Blender 已实测）
// 能读回来的 .abc。不写相机、不写材质、不写旋转 Xform —— 带旋转的姿势要由调用方烘进顶点
// （Blender 导入端的旋转走 XZY 欧拉重排且忽略 shear，是雷区，见 plan §11）。
//
// ---------------------------------------------------------------------------
// 坐标系（ADR-0008：内部沿用 MMD 左手系，转换只在导出边界做一次）
// ---------------------------------------------------------------------------
// 内部（MMD 左手系 Y-up：+X 右、+Y 上、+Z 朝屏幕里）——> ABC：
//
//     abc = (x, y, -z)                      <-- 唯一的坐标变换，就在本文件里
//
// 推导：Blender 的导入端硬编码 copy_zup_from_yup(abc) = (abc.x, -abc.z, abc.y)
//       （source/blender/io/alembic/intern/abc_axis_conversion.h），代入上面的 abc 得
//       Blender = (x_mmd, z_mmd, y_mmd)：MMD 里看到的样子在 Blender 前视图里同向、不镜像。
//       反例：照抄 abc = (x, y, z) 时 Blender 得到 (x, -z, y)，模型前后翻转（朝观察者）。
//
// ---------------------------------------------------------------------------
// 面绕向（plan §11 遗留风险①，已实测收口）
// ---------------------------------------------------------------------------
// face_vertex_counts / face_indices 按**内部（MMD/PMX）约定**给出：在内部坐标 (x,y,z) 的数值读法下，
// 面的右手定则法线指向实体**内部**（等价说法：从实体外面看，面的顶点顺序是顺时针）。
// 依据：mmd_tools 导入 PMX 时顶点做 Vector(pv.co).xzy、面顺序原样拷贝，模型在 Blender 里法线朝外。
//
// 写进 ABC 时本函数会**把每个面的索引顺序反过来**，因为 Alembic 的 faceIndices 约定是
// 「从外面看顺时针」。实测（tests/blender/abc_check.py，非对称闭合体）：
//   * 不反转 -> Blender 里 outward 0/24、右手定则体积 -7.29（法线朝内）；
//   * 反转（本文件的做法）-> outward 24/24、体积 +7.29（法线朝外）。
// Blender 的 Alembic 导入端自己还会再反转一次每个 loop（实测 polygon.vertices == reverse(faceIndices)），
// 所以 Blender 最终看到的 loop 顺序 = 我们的内部约定。
// 若将来内部改成「ABC 约定」给出面，必须去掉这里的那次反转。
#pragma once

#include <array>
#include <string>
#include <vector>

namespace mmdm {

// 一帧的最终顶点位置（已经过形变/付与/IK/物理蒙皮），**MMD 内部左手系**（+X 右、+Y 上、+Z 朝屏幕里）。
struct AbcMeshSample {
    std::vector<std::array<float, 3>> vertices;
};

// 拓扑 + 时间轴（固定拓扑：逐帧只变顶点位置，面不变）。
struct AbcMeshSpec {
    // ABC 对象名（顶层 OPolyMesh 的名字，Blender 导入后的对象名）。
    std::string object_name = "mesh";
    // 采样数 = 帧数。均匀 TimeSampling：第 i 个采样时间 = i / fps（i = 0 .. frame_count-1）。
    int frame_count = 0;
    // 逐帧采样率（票 07 是 30），必须与 manifest 记录的一致。
    double fps = 30.0;
    // 每个面的顶点数（>= 3；三角形 3 / 四边形 4 / 任意 n 边形都支持）。
    std::vector<int> face_vertex_counts;
    // 展平的顶点索引，长度 = face_vertex_counts 之和；绕向见文件头的「面绕向」一节。
    std::vector<int> face_indices;
};

// 把「内部（MMD/PMX）约定」的 face_indices 换成**写进 ABC 的顺序**（逐面反转，理由见上面的「面绕向」）。
// 写出器内部用它；abc_selftest 也用它把「真正落盘的面顺序」dump 进期望 JSON，
// 这样不需要 Blender 也能在 CLI 缝上断言绕向规则，且两处口径不会漂移。
std::vector<int> abc_face_indices_from_internal(const AbcMeshSpec& spec);

// 写一个固定拓扑的 OPolyMesh（无相机、无 Xform）。
//
// 成功返回 true；失败返回 false 并把**明确原因**写进 error（绝不会静默产出空/半截归档：
// 失败时已经落盘的部分会被删掉）。确定性：同一输入两次写出的字节逐位相同（tests/test_07_abc.py 断言）。
bool write_poly_mesh_abc(const std::string& path, const AbcMeshSpec& spec,
                         const std::vector<AbcMeshSample>& samples, std::string& error);

}  // namespace mmdm
