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
    //   repeatable：这条参数入口收多次（脚本 op 那种「按顺序跑一串」的就是它）。不写就是收一次 ——
    //   给了两次按「一个入口一个参数各一次」拒绝，于是重复写错的东西当场看得见。
    bool repeatable = false;
};

// 可见 / 内部：内部入口照样注册、照样可被调用（验收器械要能调它），只是不进 --help 的清单。
enum class EntryVisibility { Visible, Internal };

struct Entry {
    std::string name;
    EntryVisibility visibility = EntryVisibility::Visible;
    std::string summary;   // 一句人话（英文，接口文本）
    std::vector<EntryParam> params;
};

// 声明表（唯一的来源）。顺序 = 表里的顺序，帮助按它渲染。
const std::vector<Entry>& entries();

const Entry* find_entry(const std::string& name);

bool is_entry_name(const std::string& name);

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
    //   repeatable 参数按命令行顺序**全取**（"一串 op"就是它）；非 repeatable 的只有 0 或 1 个。
    std::vector<std::string> values(const std::string& name) const;
    //   这次调用真的收下的参数名（按命令行顺序）—— 解析器给值层面的校验与派发读它。
    std::vector<std::string> parameter_names() const;
};

//   参数组：若干入口共享的一组参数，**一个名字一个含义一个默认值**（"同名不同义"因此在结构上
//   不可能发生 —— 那个名字只在一张组表里写一次，入口只是把几张组按顺序接起来）。
//   会话来源组：模型 / 动作 / profile / 子步 / 起止帧 / 约束图。视口组：装配与拾取用的画面宽高。
const std::vector<EntryParam>& session_source_params();
const std::vector<EntryParam>& viewport_params();

//   入口的 params = 若干参数组按顺序接起来的那一份（帮助渲染与 argv 解析读的还是接起来的那份）。
std::vector<EntryParam> concat_params(const std::vector<std::vector<EntryParam>>& groups);

EntryArgs parse_entry_args(const Entry& entry, const std::vector<std::string>& argv, std::size_t from);

// 两段式帮助：清单一段、单个入口的参数表一段。渲染读的是上面那份声明，不是第二份手抄的文字。
std::string help_header_text();
std::string entry_list_text();
std::string entry_help_text(const Entry& entry);

}  // namespace gui
}  // namespace mmdm
