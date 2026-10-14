// 样机里的**数据文本**：写进产物字节的名字与说明散文。MMD 按原名认骨头/材质，manifest 逐份记
// 产物的 sha256 ⇒ 一个字变了就是另一份产物、已入库的真值 provenance 要全部重锚。
// CJK 的那几条在 tools/cjk_literal_allowlist.jsonl 里逐条登记（kind = fixture-data-name）。
#pragma once

namespace mmdm {
namespace fixtures {

inline const char* const kFixtureMorphName = "テスト押上";

inline const char* const kMorphNote =
    "票 02c：补了 1 个顶点形态 \"テスト押上\"（顶点 0 沿 +Y 抬 0.05、顶点 5 沿 -Y 压 0.05）"
    "与一个 表情 表示枠（元素数 == 形态数）。原因：真实 MMD 9.32 对「0 形态 + 只有 Root 一个"
    "表示枠」的模型会在模型信息对话框之后挂住几秒然后退出（真实 MMD 实测；mmd_tools 4.5.14 "
    "独立导出的同形状文件一样崩）。这是模型内容完整性问题，不是编码问题。";

inline const char* const kLegacyCameraViolation =
    "模型动作 VMD 里带了 3 键相机段：违反 MMD 的用法约定（相机动作该单独成文件），"
    "且 plan §21.4 实测证据显示：非空相机段会让 MMD 读不到它后面的段。"
    "字节被 manifest 与已入库的真值 provenance 钉着 ⇒ 登记为已知违规、本轮不重造"
    "（清单见 assets/fixtures/README.md）";

}  // namespace fixtures
}  // namespace mmdm
