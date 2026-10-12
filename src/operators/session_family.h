//   会话上那一族名字的**唯一**声明表：会驱动 / 会改会话的动作、点名才给的那几条读数、以及那一格
//   计数，全都在这一张表里。三个读者从它长出来，没有第二处：
//
//     * **算子面**：每一行有算子面的都注册一条算子（名字就是这一行的稳定名），而"这条动作需要
//       什么上下文"就是这一列 —— 它同时是算子自己的 poll 与机读出口报的那几位；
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
    std::string help;     // 一句英文说明：这个参数要什么、什么格式
    std::string values;   // **闭集**的合法取值（逗号分隔，按顺序）；空 = 不是闭集
};

struct SessionRowDecl {
    std::string name;                     // 旧面那一侧的名字（Python 属性名）
    std::string command;                  // 稳定名（算子面那个名字就是它）
    std::vector<SessionRowParam> params;  // 这一行收哪几个参数（按顺序）；空 = 不收参数
    std::string doc;                      // 一句英文接口文本（算子面的 summary 就是它）
    SessionRowKind kind = SessionRowKind::Action;
    SessionRowContext context = SessionRowContext::None;
    bool creates_the_session = false;     // 这一行**造**一个会话 ⇒「还没有会话」不是它的拒绝理由
    //   这一行的算子面：空 = 它还没有算子面，为什么没有写在 face_note（非空）。
    //   撞名要写在**这里**（不是等注册的时候才发现注册表留下了先注册者）。
    std::string operator_face;
    std::string face_note;
};

//   按声明顺序（= 机读出口那一块与那份文档的顺序，也是名字/参数读回来时的顺序）。
const std::vector<SessionRowDecl>& session_rows();

//   稳定名 -> 那一行；nullptr = 没有这个名字（调用方据此具名拒绝，不许静默当成某一行）。
const SessionRowDecl* find_session_row(const std::string& command);

}  // namespace mmdm
