//   会话上的**动作**只有一份实现：它住在界面层（那里同时有会话与窗口）。算子层够到它的办法是这个
//   借用接口 —— 与 EditJournal / DigestSources 同一种形状：接口住算子层，实现住能同时看见会话与
//   窗口的那一层。于是"这条动作真的落到会话上了"不是两处对齐出来的，而是同一次调用。
//
//   宿主为空**是一个答复**（这个前端没有能动的会话），不是没填的字段：算子的 poll 据此具名拒绝。
#pragma once

#include <string>
#include <utility>
#include <vector>

namespace mmdm {

//   一次动作的答案：结论（人读的那一句）与那份会话状态（旧面拿它当自己的数据）。
struct SessionActionAnswer {
    bool refused = false;      // 拒绝 = 什么都没做
    std::string text;          // 接口文本（英文）：结论；拒绝时**逐字**就是那一句具名拒绝
    std::string state_json;    // 跑完之后**现读**的会话状态（一个 JSON 对象的文本）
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

    //   会话状态那一份现在长什么样（宿主现读、唯一那个序列化点的产物）：算子答案的数据那一半
    //   就是它。为什么要在这里读而不是拿 run() 的答案：答案里的 surface 那一格说的是**哪个前端
    //   的哪条面**（旧面那条面就叫 session），而算子面答的是这个前端此刻的会话。
    virtual std::string state_json() const = 0;
};

}  // namespace mmdm
