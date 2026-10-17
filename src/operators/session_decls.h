//   会话上的动作、四条点名读数与那一格计数：**唯一**的声明表。三个读者从它长出来，没有第二处：
//
//     * **算子面**：每一行都注册一条算子（名字就是这一行的 name），而"这条动作需要什么上下文"就是
//       这一列 —— 它同时是算子自己的 poll 与机读出口报的那几位。绝大多数行只有**交互**那一半；
//       表里也装得下"一个名字两条路"（那一行把无头那一半与这一行装成同一条算子，参数表是一张
//       **并集**表：哪条路需要哪个参数由参数的 ways 那一格说）；
//     * **执行那一侧**：命令名与它收哪几个参数都读这里，所以"声明里写着收哪几个"与"实现读哪几个"
//       不可能漂成两份；
//     * 判据与机读出口：这一行有算子面时算子面的名字 / 一句话 / 参数表都出自它。
//
//   为什么住算子层（src/operators）：这一族说的是**会话**上的事，而算子层持有会话与全部实现，
//   四类前端都是它的读者。住前端那一侧等于让一个前端拥有所有人共用的形状（谁都能再抄一份），
//   而"哪些名字要什么上下文"这张清单一旦有第二份，两处迟早会漂。
#pragma once

#include <string>
#include <utility>
#include <vector>

#include "operators/registry.h"   // ParamType：这一张表报的类型与算子那一张是同一份

namespace mmdm {

//   这一行是哪一类：
//     * Action       —— 会驱动 / 会改会话的那些（人点菜单与脚本说的是同一处实现）；
//     * NamedReading —— 点名才给的那几条读数（状态 / 证据 / 外观 / 摘要）；
//     * Count        —— 那一格计数（会话自己记下了几行）：它没有面向脚本的读者，也不成为一条
//                       点名读数。
enum class SessionDeclKind { Action, NamedReading, Count };

//   一个参数**在哪一条路上真的会被履行**（按位或）。两条路合成一个名字的那一行里，这张并集参数表
//   自己说得出来"哪条路需要谁"，而这件事只有一个出处 —— 就是这里。读它的是**这一族的前置判定**
//   （另一条路上给了它 ⇒ 具名拒绝，不许接受并丢掉）与判据；给**读者**的那一句写在每个参数自己的
//   help 里（机读出口与那份文档渲染的都是它）。
enum SessionDeclParamWays : unsigned {
    kOnTheSessionWay = 1u << 0,   // 交互那条路（invoke）会履行它
    kOnTheHeadlessWay = 1u << 1,  // 命令行那条路（无头 execute）会履行它
    //   交互那条路上它是一根**钉子**（不是"履行"）：点名了就必须与会话说的一致（对不上具名拒绝），
    //   省略 = 用会话此刻那一份。它也不占位置参数（它不是这一条路收的那样东西）。
    kAsAPinOnTheSessionWay = 1u << 2,
};

//   这一行的算子面由哪一条路（几条路）组成：
//     * Interactive —— 只有交互那一半：命令行那个程序上它是"这个前端没有这条入口"（rc=3）；
//     * TwoWays     —— 一个名字两条路：无头那一半的实现在它自己那个模块里，那一半由**那边的清单**
//                      交出来；两半在安装期按名字合成同一个名字下的那一条算子（见
//                      src/registration/registration.h 那个安装入口）。
enum class SessionDeclFaceKind { Interactive, TwoWays };

//   「这一行需要什么交互上下文」：
//     * None    —— 不需要**现成**的会话（它自己造一个，或者它答的就是那份文档本身），但要在交互
//                  上下文里；
//     * Session —— 需要一个现成的会话；
//     * Window  —— 需要一个**真**窗口（离屏那个空壳不算）。
//
//   kNeedsWindow 那一位的意思仍然是「有一个交互上下文」（这几行都是交互入口，三条都带它），
//   区别在后两位：Session 那几行还要一个**现成的会话**，Window 那两条不要（它们答的是眼前那个
//   窗口，不是会话里的东西）。而"眼前有没有一个**真**窗口"是个**动态**事实（离屏的空壳与真窗口
//   共用同一个平台标志），它由 poll 当场问一次宿主，不进那几位。
enum class SessionDeclContext { None, Session, Window };

//   「这一行**要什么**」—— 与上面那一列（要什么交互上下文）是**两件事**，所以它是**另一列**：
//     * NeedsTheSession         —— 只碰会话：这一行要的东西会话库自己给得起（装载、擦洗、编辑、
//                                  撤销、导出、那条状态读数…）。两台宿主共用同一份实现。
//     * NeedsHostCapability     —— 要宿主的能力：眼前那个**真**窗口 / 活控件（读眼前那个窗口、
//                                  把它写成 PNG）。这不是会话的概念 —— 会话那一侧拿不到它，界面层
//                                  那一侧才拿得到 —— 所以在没有那种能力的宿主上这一行**具名拒绝**
//                                  （四类前端同码同句），而不是给一个看起来成功的读数。
//
//   为什么它不能从别处推出来：上面那一列说的是"要哪一个交互上下文"，它对这**两**条要真窗口的行
//   与那些不需要会话的行都答 kNeedsWindow，两种行的区别在别处读不到。判据与实现读的都是这一列。
enum class SessionDeclRequirement { NeedsTheSession, NeedsHostCapability };

struct SessionDeclParam {
    //   七个位置都**必须**写：一个参数忘了写它收的是哪一类值，编译就过不去（与算子那一张表的
    //   参数同一个约定 —— 那条约定由构造函数看着，不由人记着）。前四格是名字与三份说明，
    //   后三格是"哪条路需要它"与"它收的是哪一类值"。
    SessionDeclParam(std::string param_name, std::string param_help, std::string param_values,
                     std::string param_session_values, bool param_required, unsigned param_ways,
                     ParamType param_type)
        : name(std::move(param_name)),
          help(std::move(param_help)),
          values(std::move(param_values)),
          session_values(std::move(param_session_values)),
          required(param_required),
          ways(param_ways),
          type(param_type) {}

    std::string name;     // 参数名（关键字参数也按这个名字匹配）
    std::string help;     // 一句英文说明：这个参数要什么、什么格式、**哪条路需要它**
    std::string values;   // **闭集**的合法取值（逗号分隔，按顺序）；空 = 不是闭集
    //   交互那条路上的闭集：空 = 与上面那一格**同一个**闭集。两条路不同的那一格今天只有 --format
    //   （命令行上 json|csv，交互那条路只写 json 那个形状）：所以那一个参数在两条路上收的东西不同，
    //   而这件事只有这一处说得出来。
    std::string session_values;
    //   两条路都真的需要它（缺 ⇒ 具名拒绝）。只有这一格才配 required：某一条路自己的要求由那一条
    //   路的实现具名拒绝（命令行那条路缺 --model 就是那样），它的说明写在这个参数的 help 里。
    bool required;
    //   这一格是上面那个枚举（哪一条路会履行它）。
    unsigned ways;
    //   这个参数收的那一种值（见 operators/registry.h 的 ParamType）：与算子那一张表的参数是
    //   **同一份类型** —— 帮助与机读出口报的是它，四条前端照它收或拒。
    ParamType type;
};

struct SessionDecl {
    //   这个东西在会话上叫什么 —— 也就是算子面那一条的名字（注册、poll 里的具名拒绝、机读出口
    //   报的都由它来）。表里没有第二个名字：一个动作只有一个叫法。
    std::string name;
    std::vector<SessionDeclParam> params;  // 这一行收哪几个参数（按顺序）；空 = 不收参数
    std::string doc;                       // 一句英文接口文本（算子面的 summary 就是它）
    SessionDeclKind kind = SessionDeclKind::Action;
    SessionDeclContext context = SessionDeclContext::None;
    //   这一行要的是会话自己那份能力，还是宿主那份能力（见上面那个枚举）。每一行都写出来 ——
    //   默认值只是"这一格没写时的兜底"，而表是按位置读的：少写一格会把后面的格子挤歪。
    SessionDeclRequirement requirement = SessionDeclRequirement::NeedsTheSession;
    bool creates_the_session = false;      // 这一行**造**一个会话 ⇒「还没有会话」不是它的拒绝理由
    //   非空 = 这一行**没有**算子面，为什么写在这里（撞名这类事实也要写在**这里**，不是等注册的
    //   时候才发现注册表留下了先注册者）。空 = 有算子面。
    std::string face_note;
    //   这一行的面有几条路（见上面那个枚举；默认只有交互那一半）。
    SessionDeclFaceKind face_kind = SessionDeclFaceKind::Interactive;
};

//   按声明顺序（= 机读出口那一块与那份文档的顺序，也是名字/参数读回来时的顺序）。
const std::vector<SessionDecl>& session_decls();

//   名字 -> 那一行；nullptr = 没有这个名字（调用方据此具名拒绝，不许静默当成某一行）。
const SessionDecl* find_session_decl(const std::string& name);

//   「这一行要的那件事在**哪一侧**」：读的就是上面那个枚举那一格。分路读它 —— 只碰会话的那半由
//   共享那一半做，要宿主能力的那半由界面层做（没有那种能力的宿主上它具名拒绝）。名字没有那一行时
//   按"不要宿主能力"答：叫不出名字的那一行由调用方自己按名字拒绝。
bool needs_the_host_capability(const SessionDecl* row);

}  // namespace mmdm
