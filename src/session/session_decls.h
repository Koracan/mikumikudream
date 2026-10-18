//   会话上的动作与四条点名读数：**唯一**的声明表。三个读者从它长出来，没有第二处：
//
//     * **算子面**：每一行都注册一条算子（名字就是这一行的 name），而"这条动作需要什么上下文"就是
//       这一列 —— 它同时是算子自己的上下文规则与机读出口报的那几位。绝大多数行只有**交互**那一半；
//       表里也装得下"一个名字两条路"（那一行把无头那一半与这一行装成同一条算子，参数表是一张
//       **并集**表：哪条路需要哪个参数由参数的 ways 那一格说）；
//     * **这一行自己的实现**：最后那一格指着它的两个实施格（跑什么 / 会不会被拒，见下面那个
//       SessionDeclImpl）—— 于是"有哪几条会话操作"与"它们各做什么"只有这一处，加一行不填实现
//       就是编译错误；
//     * **参数的收与判**：框架照这一列收（名字 / 必填 / 类型 / 路），实现按名字从 Params 取；
//     * 判据与机读出口：这一行有算子面时算子面的名字 / 一句话 / 参数表都出自它。
//
//   这一张表**只收会话上的事**：要窗口的算子（截图与窗口读数）不住这里 —— 它们由界面层自己那份
//   清单声明（operators/interface_layer_operators.h），因为会话库不链 Qt，替一个它看不见的窗口
//   声明名字就只能是错的。
//
//   为什么住会话那一层（src/session）：这一族说的是**会话**上的事，而会话的
//   实现也在这一层，四类前端都是它的读者。住前端那一侧等于让一个前端拥有所有人共用的形状（谁都能
//   再抄一份），而"哪些名字要什么上下文"这张清单一旦有第二份，两处迟早会漂。
#pragma once

#include <string>
#include <utility>
#include <vector>

#include "operators/registry.h"   // ParamType / Ways：这一张表报的两格与算子那一张是同一份

namespace mmdm {

struct SessionMarker;   // 算子层那个**不透明标记**（operators/interaction_context.h）：这一层的实现
                        // 继承它，算子实现静态向下转换拿回来。这里只借它的类型，所以只前向声明。

//   这一行是哪一类：
//     * Action       —— 会驱动 / 会改会话的那些（人点菜单与脚本说的是同一处实现）；
//     * NamedReading —— 点名才给的那几条读数（状态 / 证据 / 外观 / 摘要）；
//     * Count        —— 那一格计数（会话自己记下了几行）：它没有面向脚本的读者，也不成为一条
//                       点名读数。
enum class SessionDeclKind { Action, NamedReading, Count };

//   这一行的算子面由哪一条路（几条路）组成：
//     * Interactive —— 只有交互那一半：命令行那个程序上它是"这个前端没有这条入口"（rc=3）；
//     * TwoWays     —— 一个名字两条路：无头那一半的实现在它自己那个模块里，那一半由**那边的清单**
//                      交出来；两半在安装期按名字合成同一个名字下的那一条算子（见
//                       src/registration/registration.h 那个安装入口）。
enum class SessionDeclFaceKind { Interactive, TwoWays };

//   「这一行需要什么交互上下文」：
//     * None    —— 不需要**现成**的会话（它自己造一个，或者它答的就是那份文档本身），但要在交互
//                  上下文里；
//     * Session —— 需要一个现成的会话。
//
//   两个值都表示"有一个交互上下文"（这几行都是交互入口）。
enum class SessionDeclContext { None, Session };

struct SessionDeclParam {
    //   七个位置都**必须**写：一个参数忘了写它收的是哪一类值，编译就过不去（与算子那一张表的
    //   参数同一个约定 —— 那条约定由构造函数看着，不由人记着）。前四格是名字与三份说明，
    //   后三格是"哪条路需要它"与"它收的是哪一类值"。
    SessionDeclParam(std::string param_name, std::string param_help, std::string param_values,
                     std::string param_session_values, bool param_required, Ways param_ways,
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
    //   这一格是"哪一条路会履行它"那几**位**（Ways，见 operators/registry.h —— 一处事实）。
    //   翻译器把它**原样**搬进算子那一张参数表的同一格（session_operator_list.cpp），所以这一族
    //   没有第二套位：算子面那一条的适用域与这一行说的不可能漂成两份。
    Ways ways;
    //   这个参数收的那一种值（见 operators/registry.h 的 ParamType）：与算子那一张表的参数是
    //   **同一份类型** —— 帮助与机读出口报的是它，四条前端照它收或拒。
    ParamType type;
};

//   一行会话操作的**两个实施格**：跑什么（返算子层那个答案结构，不另立一个）与会不会被拒
//   （空串 = 会跑）。两格必须一起进来 —— 这个结构**没有默认构造**，于是表里哪一行少写一格，
//   编译器当场点名那一行（这就是"加一条会话操作不填实现 = 编译错误"这句话的实现）。
//
//   名字不在签名里：每一行那两条实现自己说得出它叫什么（拒词里点的是**这一条**的名字），而
//   "这一次是谁在问"由调用方经 surface 交进来。参数**只**按名字从 Params 里取（位置参数没有了：
//   那条门删掉之后它就没了来源）。
struct SessionDeclImpl {
    SessionDeclImpl(OperatorResult (*the_run)(SessionMarker&, const Params&, const std::string&),
                    std::string (*the_refusal)(const SessionMarker*, const Params&, const std::string&))
        : run(the_run), refusal(the_refusal) {}

    //   跑这一行：碰会话之前那一句就是 refusal 那一格（同一段判定），所以"拒绝 = 什么都没做"
    //   在实现里也成立，而不是跑完才发现判定否。
    OperatorResult (*run)(SessionMarker&, const Params&, const std::string& surface);
    //   「这一次调用会被拒绝吗」（空串 = 会跑）：形状 / 缺什么 / 这一刻做不做得了。算子自己那条
    //   上下文规则问的就是它 —— 一处实现、两个问法。
    std::string (*refusal)(const SessionMarker*, const Params&, const std::string& surface);
};

struct SessionDecl {
    //   这个东西在会话上叫什么 —— 也就是算子面那一条的名字（注册、上下文规则里的具名拒绝、机读出口
    //   报的都由它来）。表里没有第二个名字：一个动作只有一个叫法。
    std::string name;
    std::vector<SessionDeclParam> params;  // 这一行收哪几个参数（按顺序）；空 = 不收参数
    std::string doc;                       // 一句英文接口文本（算子面的 summary 就是它）
    SessionDeclKind kind = SessionDeclKind::Action;
    SessionDeclContext context = SessionDeclContext::None;
    bool creates_the_session = false;      // 这一行**造**一个会话 ⇒「还没有会话」不是它的拒绝理由
    //   非空 = 这一行**没有**算子面，为什么写在这里（撞名这类事实也要写在**这里**，不是等注册的
    //   时候才发现注册表留下了先注册者）。空 = 有算子面。
    std::string face_note;
    //   这一行的面有几条路（见上面那个枚举；默认只有交互那一半）。
    SessionDeclFaceKind face_kind = SessionDeclFaceKind::Interactive;
    //   这一行的实现（上面那个结构）：**没有默认构造**，所以这一格必须写 —— "有哪几条会话操作"
    //   与"它们各做什么"因此只有这一处，加一行不填实现就是编译错误。
    SessionDeclImpl impl;
};

//   按声明顺序（= 机读出口那一块与那份文档的顺序，也是名字/参数读回来时的顺序）。
const std::vector<SessionDecl>& session_decls();

//   名字 -> 那一行；nullptr = 没有这个名字（调用方据此具名拒绝，不许静默当成某一行）。
const SessionDecl* find_session_decl(const std::string& name);

}  // namespace mmdm
