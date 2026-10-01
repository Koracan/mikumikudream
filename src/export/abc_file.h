// （Blender 导入端的旋转走 XZY 欧拉重排且忽略 shear，是雷区，见 plan §11）。
//     abc = (x, y, -z)                      <-- 唯一的坐标变换，就在本文件里
// 推导：Blender 的导入端硬编码 copy_zup_from_yup(abc) = (abc.x, -abc.z, abc.y)
//       Blender = (x_mmd, z_mmd, y_mmd)：MMD 里看到的样子在 Blender 前视图里同向、不镜像。
//       反例：照抄 abc = (x, y, z) 时 Blender 得到 (x, -z, y)，模型前后翻转（朝观察者）。
// 写进 ABC 时**原样透传，不反转**：ABC 坐标是内部坐标的 (x, y, -z)，这是一个**镜像**（det = -1）。
// 镜像把「右手定则朝外」翻成「右手定则朝内」，而 Alembic 的 faceIndices 约定正是「从外面看顺时针」
// （= 右手定则朝内）—— 所以同一串索引搬过去就已经满足 ABC 约定；再翻一次就是把实体写成里外颠倒。
// Blender 的 Alembic 导入端自己会把每个 loop 反转一次（实测 polygon.vertices == reverse(faceIndices)），
// 所以 Blender 最终看到的 loop 顺序 = 内部顺序的反向 = 右手定则朝外（视觉正确）。
#pragma once

#include <array>
#include <string>
#include <vector>

namespace mmdm {

struct AbcMeshSample {
    std::vector<std::array<float, 3>> vertices;
};

struct AbcMeshSpec {
    std::string object_name = "mesh";
    int frame_count = 0;
    double fps = 30.0;
    std::vector<int> face_vertex_counts;
    std::vector<int> face_indices;
};

std::vector<int> abc_face_indices_from_internal(const AbcMeshSpec& spec);

// 成功返回 true；失败返回 false 并把**明确原因**写进 error（绝不会静默产出空/半截归档：
bool write_poly_mesh_abc(const std::string& path, const AbcMeshSpec& spec,
                         const std::vector<AbcMeshSample>& samples, std::string& error);

}  // namespace mmdm
