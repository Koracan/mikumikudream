// 样机里的**数据文本**：写进产物字节的名字，以及登记历史违规时用的那句标记。
// MMD 按原名认骨头/材质 —— 名字是数据，不是文案（所以它们不在 i18n 目录里，也不能翻）。
// manifest 逐份记 sha256 ⇒ 一个字变了就是另一份产物；名字的字节形态因此也是判据的一部分。
#pragma once

namespace mmdm {
namespace fixtures {

// 每份样机都带的那个顶点形态的名字：VMD 的形态键按它引用，改它就等于换一份产物。
inline const char* const kFixtureMorphName = "テスト押上";

// 冻结的那几份老样机的登记标记（manifest 的 pollution.note）：只说到「违反了哪条」，不记来历。
inline const char* const kLegacyCameraViolation =
    "a model motion carrying a 3-key camera segment: the bytes are frozen (registered, never regenerated)";

}  // namespace fixtures
}  // namespace mmdm
