#pragma once

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

// 一条参数声明（名字不带 "--"）。它是**入口自己的事实**：帮助渲染与 argv 解析读的是同一份，
// 两个前端各写一份名单就会立刻漂成两份（"命令面"这一族改造要拆掉的正是这件事）。
struct EntryParam {
    std::string name;
    bool required = false;
    bool takes_value = true;
    std::string help;
    //   可重复：这条参数在一条命令行上可以给多次，按给的顺序一次不落地执行（探针的 op 脚本
    //   就是这种）。它排在 help **之后**，于是已经声明过的那几张表一个字段都不用补（不给 = false），
    //   解析器只在这里问一次「这一条是不是可重复」，不给第二个"哪些名字能重复"的名单。
    bool repeatable = false;
};

// 可见 / 内部：内部入口照样注册、照样可被调用（验收器械要能调它），只是不进 --help 的清单。
enum class EntryVisibility { Visible, Internal };

//   一条**旧拼写**：用户与判据目前还在敲的那几个。它声明在**它所属的那条入口上**，
//   所以解析器里没有一张“别的名字”的名单（那两张表已经整张删掉）。翻译之后与新拼写走同一条路
//   ⇒ 两种拼写是同一份实现，拒绝也出自那一份拒绝。
//   --python 不在这里：脚本入口今天还没有入口的身份，它进了注册表就会自己带上参数表。
struct EntryLegacyFlag {
    std::string flag;        // "--screenshot-size"
    std::string parameter;   // 归到入口的哪一个**已声明**参数（空 = 这个 flag 只把入口选出来）
    std::string short_flag;  // "-v"（可空）
};

struct Entry {
    std::string name;
    EntryVisibility visibility = EntryVisibility::Visible;
    std::string summary;   // 一句人话（英文，接口文本）
    std::vector<EntryParam> params;
    std::vector<EntryLegacyFlag> legacy;
};

// 声明表（唯一的来源）。顺序 = 表里的顺序，帮助按它渲染。
const std::vector<Entry>& entries();

const Entry* find_entry(const std::string& name);

bool is_entry_name(const std::string& name);

// 旧拼写 -> （它所属的入口，那条声明）。给不出就是 nullptr ，于是那个名字照常走“没有这个 flag”那条拒绝，
// 而不是被某一张手拼的名单接下去。
const Entry* find_legacy_flag(const std::string& flag, const EntryLegacyFlag** legacy);

// argv 的这一段 -> 参数。入口没声明的名字一律**点名拒绝**（退出码问那份唯一映射要，
// 于是「拒绝 = 2」在窗口程序这一侧也没有第二个定义）。
struct EntryArgs {
    bool refused = false;
    int exit_code = 0;
    std::string message;
    bool help = false;   // "mmdm_gui <entry> --help"：渲染第二段，什么都不跑
    std::vector<std::pair<std::string, std::string>> params;

    bool has(const std::string& name) const;
    std::string value(const std::string& name) const;
    // 可重复参数的每一次取值，按命令行上给的顺序。别的参数只在这里出现一次（解析器拒绝给两次）。
    std::vector<std::string> values(const std::string& name) const;
};

EntryArgs parse_entry_args(const Entry& entry, const std::vector<std::string>& argv, std::size_t from);

//   拒绝的那一句**全局只有那一个措辞**：参数表收不下的、取值不合法的、两个来源打架的，全走它。
//   于是「解析期拒绝」与「取值期拒绝」说出来是逐字相同的一句话（退出码同样问那份唯一映射要）。
EntryArgs refuse_entry(const Entry& entry, const std::string& detail, const std::string& because);

// 两段式帮助：清单一段、单个入口的参数表一段。渲染读的是上面那份声明，不是第二份手抄的文字。
std::string help_header_text();
std::string entry_list_text();
std::string entry_help_text(const Entry& entry);

}  // namespace gui
}  // namespace mmdm
