#pragma once

#include <cstddef>
#include <string>

namespace mmdm {
namespace values {

//   这一拍上传的那几格：新建了几个缓冲、传了多少字节、凭什么跳过。字节按这一批的两半分开：
//   静置网格与索引流是只传一次的那一半，骨矩阵与形态权重是每拍都传的那一半 —— 两者的量级差就是省下的活。
struct UploadFacts {
    std::size_t created_vertex_buffers = 0;
    std::size_t created_skin_attribute_buffers = 0;
    std::size_t created_index_buffers = 0;
    std::size_t created_material_buffers = 0;
    std::size_t created_world_line_buffers = 0;
    //   这一拍新建了几条"每拍那一半"的缓冲（骨矩阵流与形态权重各一条）；复用的那一拍是 0。
    std::size_t created_beat_buffers = 0;
    std::size_t uploaded_vertex_bytes = 0;
    std::size_t uploaded_skin_attribute_bytes = 0;
    std::size_t uploaded_index_bytes = 0;
    //   这一拍的骨矩阵字节：每实例（骨数 + 1）× 64。它取代了原来"整条顶点流每拍重传"那一笔。
    std::size_t uploaded_bone_matrix_bytes = 0;
    //   这一拍传上去的骨矩阵行数（每实例骨数 + 1）：字节那一格因此读得成"行数 × 64"。
    std::size_t uploaded_bone_matrix_rows = 0;
    std::size_t uploaded_morph_weight_bytes = 0;
    std::string skipped;
};

} // namespace values
}
