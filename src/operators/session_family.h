//   会话上那一族名字的**唯一**声明表：会驱动 / 会改会话的动作、点名才给的那几条读数、以及那一格
//   计数，全都在这一张表里。三个读者从它长出来，没有第二处：
//
//     * **算子面**：每一行有算子面的都注册一条算子（名字就是这一行的稳定名），而"这条动作需要
//       什么上下文"就是这一列 —— 它同时是算子自己的 poll 与机读出口报的那几位。绝大多数行只有
//       **交互**那一半；表里也装得下"一个名字两条路"（那一行把无头那一半与这一行装成同一条算子，
//       参数表是一张**并集**表：哪条路需要哪个参数由参数的 paths 那一格说）；
//     * **旧面那一族命名空间**与机读出口的 session 块：**渲染自同一张表**（不是第二份声明）；
//     * **执行那一侧**：命令名与它收哪几个参数都读这里，所以"那一族写着收哪几个"与"实现读哪几个"
//       不可能漂成两份。
//
//   为什么住算子层（src/operators）：这一族说的是**会话**上的事，而算子层持有会话与全部实现，
//   四类前端都是它的读者。住前端那一侧等于让一个前端拥有所有人共用的形状（谁都能再抄一份），
//   而"哪些名字要什么上下文"这张清单一旦有第二份，两处迟早会漂。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

//   这一行是哪一类：
//     * Action       —— 会驱动 / 会改会话的那些（人点菜单与脚本说的是同一处实现）；
//     * NamedReading —— 点名才给的那几条读数（状态 / 证据 / 外观 / 摘要）；
//     * Count        —— 那一格计数（会话自己记下了几行）：它没有面向脚本的读者，也不成为一条
//                       点名读数。
enum class SessionRowKind { Action, NamedReading, Count };

//   一个参数**在哪一条路上真的会被履行**（按位或）。两条路合成一个名字的那一行里，这张并集参数表
//   自己说得出来"哪条路需要谁"，而这件事只有一个出处 —— 就是这里。读它的是**这一族的前置判定**
//   （另一条路上给了它 ⇒ 具名拒绝，不许接受并丢掉）与判据；给**读者**的那一句写在每个参数自己的
//   help 里（机读出口与那份文档渲染的都是它）。
enum SessionRowParamPath : unsigned {
    kOnTheSessionPath = 1u << 0,   // 交互那条路（mmdm.session.* / invoke）会履行它
    kOnTheHeadlessPath = 1u << 1,  // 命令行那条路（无头 execute）会履行它
    //   交互那条路上它是一根**钉子**（不是"履行"）：点名了就必须与会话说的一致（对不上具名拒绝），
    //   省略 = 用会话此刻那一份。它也不占位置参数（它不是这一条路收的那样东西）。
    kAsAPinOnTheSessionPath = 1u << 2,
};

//   这一行的算子面由哪一条路（几条路）组成：
//     * Session  —— 只有交互那一半：照表造一条 invoke-only 的算子，命令行那个程序上它是"这个
//                   前端没有这条入口"（rc=3）；
//     * TwoPaths —— 一个名字两条路：无头那一半实现在算子自己那一处（注册那一步把两半装成同一个
//                   名字下的那一条算子，见 session_family.cpp 里装配那一段）。
enum class SessionRowFaceKind { Session, TwoPaths };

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
enum class SessionRowContext { None, Session, Window };

struct SessionRowParam {
    std::string name;     // 参数名（关键字参数也按这个名字匹配）
    std::string help;     // 一句英文说明：这个参数要什么、什么格式、**哪条路需要它**
    std::string values;   // **闭集**的合法取值（逗号分隔，按顺序）；空 = 不是闭集
    //   交互那条路上的闭集：空 = 与上面那一格**同一个**闭集。两条路不同的那一格今天只有 --format
    //   （命令行上 json|csv，交互那条路只写 json 那个形状）：所以那一个参数在两条路上收的东西不同，
    //   而这件事只有这一处说得出来。
    std::string session_values;
    //   两条路都真的需要它（缺 ⇒ 具名拒绝）。只有这一格才配 required：某一条路自己的要求由那一条
    //   路的实现具名拒绝（命令行那条路缺 --model 就是那样），它的说明写在这个参数的 help 里。
    bool required = true;
    //   这一格是上面那个枚举（哪一条路会履行它）。默认：交互那条路 —— 本表里绝大多数行只有这一半。
    unsigned paths = kOnTheSessionPath;
};

struct SessionRowDecl {
    std::string name;                     // 旧面那一侧的名字（Python 属性名）
    std::string command;                  // 稳定名（算子面那个名字就是它）
    std::vector<SessionRowParam> params;  // 这一行收哪几个参数（按顺序）；空 = 不收参数
    std::string doc;                      // 一句英文接口文本（算子面的 summary 就是它）
    SessionRowKind kind = SessionRowKind::Action;
    SessionRowContext context = SessionRowContext::None;
    bool creates_the_session = false;     // 这一行**造**一个会话 ⇒「还没有会话」不是它的拒绝理由
    //   这一行的算子面：空 = 它还没有算子面，为什么没有写在 face_note（非空）。撞名要写在**这里**
    //   （不是等注册的时候才发现注册表留下了先注册者）。
    std::string operator_face;
    std::string face_note;
    //   这一行的面有几条路（见上面那个枚举；默认只有交互那一半）。
    SessionRowFaceKind face_kind = SessionRowFaceKind::Session;
};

//   按声明顺序（= 机读出口那一块与那份文档的顺序，也是名字/参数读回来时的顺序）。
const std::vector<SessionRowDecl>& session_rows();

//   稳定名 -> 那一行；nullptr = 没有这个名字（调用方据此具名拒绝，不许静默当成某一行）。
const SessionRowDecl* find_session_row(const std::string& command);

}  // namespace mmdm
