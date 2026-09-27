// 把一次端到端运行里的 N 份上游 manifest 合成**一份**（票 08 / t08b 的交付之一）。
//
// 为什么需要它：plan §5 里 bake 与 export_abc 各自在自己的输出目录写一份 manifest.json（那是它们各自
// 的产物目录，谁都不该去写别人的目录）。票 08 要的是「一次端到端运行产出一份覆盖**全部**输入/输出的
// manifest」——所以这一份由 report 算子合成，而不是让 06/07 互相知道对方。
//
// 合成的规则（每一条都对应票面/plan 的一条硬要求）：
//   1. **共享字段必须一致**：tool / bullet / conventions / timeline / physics 是「这次运行」的属性，
//      两份上游 manifest 在这五段上必须逐字段相同；不同就是矛盾的运行描述，直接拒绝（绝不给一个
//      "随便挑一份" 的结果）。
//   2. **条目重新哈希**：每条 input/output 都按它记录的路径找回文件、重新算 sha256 与字节数，并与
//      上游记录的值比对。合成因此也是一个校验器：把两份互相矛盾的 manifest 合起来会当场露馅。
//   3. **路径重定位到新 manifest 自己的目录**（plan §6.1：路径要能以 manifest 为中心解析）。上游写的
//      可能是相对它自己目录的、也可能是相对 cwd 的（bake 的 inputs 就是原样记 argv），合成后一律变成
//      「从新 manifest 所在目录出发的相对路径」——于是 report --verify 在新目录里也能通过。
//   4. **按 (role, 绝对路径) 去重**：model/motion 在 bake 与 export_abc 的 manifest 里都会出现，合成后
//      只留一条（哈希不同就是矛盾，报错）。
//   5. operators 按来源顺序拼接（上游已经各自记了自己的算子与参数），--operators 可追加。
#pragma once

#include "report/manifest.h"

#include <string>
#include <vector>

namespace mmdm {

struct ComposeOptions {
    std::string output_path;                  // 合成结果写到哪（它的目录决定所有相对路径的基准）
    std::vector<std::string> sources;         // 上游 manifest.json（给目录则取目录里的 manifest.json）
    std::vector<ManifestEntry> extra_inputs;  // --inputs role=path（相对 cwd 解析）
    std::vector<ManifestEntry> extra_outputs;
    std::vector<std::string> extra_operators; // --operators 追加的算子名
    bool stamp = false;                       // true 时写 generated_at_utc（人看用；不参与确定性比较）
};

// 合成并**写盘**（stamp=true 时附 generated_at_utc）。失败返回 false 并把原因写进 err；
// 失败时**不写**任何文件。成功时 info 里带上每个来源与合并后的条目数。
bool compose_manifest(const ComposeOptions& options, std::string* err, std::string* info);

}  // namespace mmdm
