//   会话这一族（会驱动会话的那些动作，以及点名才给的那几条读数）只有一份实现：它住在界面层
//   （那里同时有会话与窗口）。算子层够到它的办法是这个借用接口 —— 与 EditJournal / DigestSources
//   同一种形状：接口住算子层，实现住能同时看见会话与窗口的那一层。于是"这条命令真的落到会话上了"
//   不是两处对齐出来的，而是同一次调用：一行命令跑一遍，答案（结论 + 它自己产出的那份文档）就是
//   两个面各自交出去的那一份。
//
//   宿主为空**是一个答复**（这个前端没有能动的会话），不是没填的字段：算子的 poll 据此具名拒绝。
#pragma once

#include <string>
#include <utility>
#include <vector>

namespace mmdm {

//   一条命令的答案：结论（人读的那一句）与**这一次运行产出的那份文档**（旧面拿它当自己的数据，
//   算子面的答案也拿它当数据那一半 —— 两条面交的是同一次运行的那一份）。
struct SessionActionAnswer {
    bool refused = false;      // 拒绝 = 什么都没做
    std::string text;          // 接口文本（英文）：结论；拒绝时**逐字**就是那一句具名拒绝
    //   那份文档：会话状态（**现读**，跑完之后的那一刻），加上这一条请求点名要的那几族读数多出来
    //   的格子（别的族一格都不带）。哪几格什么时候在读数那个**唯一**的序列化点说。
    std::string state_json;
};

class SessionActions {
public:
    virtual ~SessionActions() = default;

    //   跑一条动作。label = **调用方对自己**的叫法：旧面说 session.<命令>，算子面说算子名。
    //   实现里一个字节都不许自己拼它 —— 同一件拒绝要说出哪个名字，由调用方那一处说了算（否则
    //   同一个动作在两个面上有两句名字）。
    virtual SessionActionAnswer run(const std::string& label, const std::string& action,
                                    const std::vector<std::string>& positional,
                                    const std::vector<std::pair<std::string, std::string>>& named) = 0;

    //   「这一次调用会被拒绝吗」（空串 = 会跑）：形状 / 缺什么 / 这一刻做不做得了，都在这里问。
    //   它与 run() 问的是实现里**同一段前置判定**，所以"拒绝"在算子面上也是"什么都没做"，
    //   而不是跑完才发现判定否（后者会说成"跑了但判定否"，而那件事并没有跑）。
    virtual std::string refusal(const std::string& label, const std::string& action,
                                const std::vector<std::string>& positional,
                                const std::vector<std::pair<std::string, std::string>>& named) const = 0;
};

}  // namespace mmdm
