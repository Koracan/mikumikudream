//   会话上那些动作里**只碰会话**的那半：**唯一**一份实现，两台宿主共用它。
//
//   为什么要有这一处（会话的持有者是宿主，不必然是窗口）：会话动作那一族
//   从前只有一份实现，而它住在界面层（那里同时有会话与窗口）—— 于是**没有窗口**的宿主（命令行点明
//   "起会话"起的那一台）够不到它，会话面那几条算子在那台宿主上只能具名拒绝。分家之后：
//
//     * 只碰会话的那些行（装载 / 擦洗 / 编辑 / 撤销 / 导出 / 那几条读数…）住**这里**：会话库里，
//       一个 Qt 头都不带，窗口宿主与没有窗口的宿主读的是同一个 class；
//     * 要宿主能力的那两行（读眼前那个窗口 / 把它写成 PNG）留界面层（gui/session_executor.cpp 的
//       WindowSessionActions）：那一层是**它上面的装饰**，其余全部转交给这里 —— 于是"两处宿主各写
//       一份"这种形状不存在，四条前端（命令行 / 窗口 / 控制端口 / 脚本出口）读到的都是这一份。
//
//   一句话的分界由**声明表**说：每一行的 SessionDeclRequirement（operators/session_decls.h）。
//   这一层要不了宿主能力，所以表里写着 NeedsHostCapability 的那几行在这里**具名拒绝**（同一句仍
//   只有一处实现：operators/registry.h 的 missing_context_reason，缺窗口那一句）。
#pragma once

#include "operators/session_actions.h"   // mmdm::SessionActions：端口与算子面够到这一族的那个借用接口

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

struct SessionDecl;   // 那一份声明表里的一行（operators/session_decls.h）—— 这里只借它的类型

namespace gui {

class AppSession;

//   一条会话动作的**调用方**那两格：它在具名拒绝里怎么称呼自己（就是那条算子的名字），以及那份
//   数据里"这份答案从哪个前端出去"那一格。实现里一个字节都不许自己拼这两样 —— 同一件拒绝要说
//   哪个名字，只有调用方知道。
struct SessionCaller {
    std::string label;
    std::string surface;
};

//   参数按**声明**收的结果：按声明顺序排好的那几个值。名字对不上 / 位置参数多出来 / 必填没给都是
//   **具名拒绝**（problem 非空），调用方一个字节都不许改会话。
struct Collected {
    bool ok = false;
    std::string problem;
    std::vector<std::string> values;
    std::string at(std::size_t index) const {
        return index < values.size() ? values[index] : std::string();
    }
};

//   收参数：命令名与参数名都读算子层那一张声明表（operators/session_decls.h），所以"那一族写着收
//   哪几个"与"这里读哪几个"不可能漂成两份。关键字按名字填，位置参数按声明顺序补齐（只填这一条路
//   真的收的那几个：一个名字两条路的那一行里，位置参数落在这一条路收的第一个参数上）。
Collected collect(const SessionCaller& caller, const std::string& name,
                  const std::vector<std::string>& positional,
                  const std::vector<std::pair<std::string, std::string>>& named);

//   一行的参数**按名字**取：一个名字两条路的那一行里，位置参数落在哪一个参数上由声明表定，调度
//   那一处按名字读，不按序号猜。
std::string value_of(const mmdm::SessionDecl* row, const Collected& args, const std::string& name);

//   一次拒绝的答案（结论那一格，别的格子都空）：**唯一**的写法，柜面与界面层两处读的都是它。
mmdm::SessionActionAnswer refused(const std::string& line);

//   结论折成一行：答案里那一格是人读的一句话（多行会被后面的读法盖住）。
std::string fold_line(const std::string& text);

//   一条会话动作在**碰会话之前**就会给出的那些拒绝（空串 = 会跑）：形状 / 缺什么 / 这一刻做不做得了。
//   一处实现、两个问法 —— 算子自己的 poll 与实现本身都问它，所以"拒绝"也是 rc=2 且真的什么都没做，
//   而不是跑完才发现判定否。session 可以为空（这个前端没有会话对象）。
//
//   the_host_has_the_capability = 问的**这一台宿主**有没有那种能力（要宿主能力的那几行要的是它）：
//   没有界面层的宿主 = false，窗口宿主交它自己那一个事实（"眼前有一个真的、画得出来的窗口"）。
std::string session_action_refusal(const AppSession* session, const SessionCaller& caller,
                                   const std::string& name,
                                   const std::vector<std::string>& positional,
                                   const std::vector<std::pair<std::string, std::string>>& named,
                                   bool the_host_has_the_capability);

//   跑一条**只碰会话**的动作：结论 + 它自己产出的那份文档。要宿主能力的那两行不在这一条路上
//   （它们在界面层那一侧，由那个窗口去做）；真送到这里来时按"缺那种能力"具名拒绝。
mmdm::SessionActionAnswer run_session_action(AppSession& session, const SessionCaller& caller,
                                             const std::string& name,
                                             const std::vector<std::string>& positional,
                                             const std::vector<std::pair<std::string, std::string>>& named,
                                             bool the_host_has_the_capability);

//   会话那一侧的会话动作宿主：算子层的借用接口（mmdm::SessionActions）在**会话这一侧**的那一份实现。
//   窗口宿主里也有一份它（界面层那一半是它上面的装饰，把不属于自己的那几行自己做完、其余转交给它）；
//   没有界面层的宿主直接把这一份摆进上下文。
//
//   surface = 这一台宿主答这一族时自称的名字（"哪条前端在问"那一格；拒绝与那份文档都读它）。
class SessionActionHost : public mmdm::SessionActions {
public:
    SessionActionHost(AppSession* session, std::string surface);

    mmdm::SessionActionAnswer run(const std::string& label, const std::string& action,
                                  const std::vector<std::string>& positional,
                                  const std::vector<std::pair<std::string, std::string>>& named) override;
    std::string refusal(const std::string& label, const std::string& action,
                        const std::vector<std::string>& positional,
                        const std::vector<std::pair<std::string, std::string>>& named) const override;

    bool has_a_session() const;
    AppSession* app_session() const { return session_; }
    const std::string& surface() const { return surface_; }

private:
    AppSession* session_ = nullptr;
    std::string surface_;
};

}  // namespace gui
}  // namespace mmdm
