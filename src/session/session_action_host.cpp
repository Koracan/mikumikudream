#include "session/session_action_host.h"

#include "io/json_writer.h"
#include "operators/registry.h"          // missing_context_reason：缺什么那三句的唯一实现
#include "operators/session_decls.h"     // 名字 / 参数 / 要求那一列的唯一声明表（名字与参数都读它）
#include "session/app_session.h"
#include "session/session_state_json.h"  // 那份文档唯一的渲染（这一族每条答案都交它）

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

// 「没有会话」「没有那种能力」两句具名拒绝：它们问的是注册表那**唯一**的一份实现（算子自己的 poll
// 也问它），所以同一件拒绝在命令行、在窗口、在控制端口与脚本出口上逐字相同。**叫谁的名字由调用方
// 给**（就是那条算子的名字）—— 这一层只借那一句，不在这里另写一份措辞。
std::string refuse_missing_session(const SessionCaller& caller)
{
    return mmdm::missing_context_reason(kNeedsSession, caller.label);
}

std::string refuse_missing_window(const SessionCaller& caller)
{
    return mmdm::missing_context_reason(kNeedsWindow, caller.label);
}

//   「这一行要不要一份**现成**的会话」：这两样都由声明回答，这里只是把那两列读成一句话。
//     * 那一列写着 Session 的（改会话的那些动作与三条贵读数）：要；
//     * 自己**造**会话的那四条：不要 —— 新建工程之后当然还没有会话（那是静默拒绝）；
//     * 读状态那一条：不要 —— 它答的就是那份状态文档本身，而"还没有会话"正是它里面的一格
//       （has_session），要一份现成的会话才肯答就成了"问它有没有会话得先有会话"；
//     * 答眼前那个窗口的两条：不要（它们读的是窗口，不是会话里头的什么东西）。
//   表里没有这一行时按最严的那一档：按名字拒的那一句由下面那一段自己说（这里不替它猜）。
bool needs_an_existing_session(const mmdm::SessionDecl* row)
{
    if (row == nullptr) return true;
    if (row->creates_the_session) return false;
    return row->context == mmdm::SessionDeclContext::Session;
}

bool parse_int(const std::string& text, int* out)
{
    if (text.empty()) return false;
    char* end = nullptr;
    const long value = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    *out = static_cast<int>(value);
    return true;
}

bool parse_double(const std::string& text, double* out)
{
    if (text.empty()) return false;
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

//   一个参数在哪条路真的会被履行、哪条路上它是一根钉子：读声明表那一行那一格（唯一一处）。
bool this_path_takes(const mmdm::SessionDeclParam& param)
{
    return (param.paths & mmdm::kOnTheSessionPath) != 0;
}

bool this_path_pins_it(const mmdm::SessionDeclParam& param)
{
    return (param.paths & mmdm::kAsAPinOnTheSessionPath) != 0;
}

bool in_csv_list(const std::string& list, const std::string& value)
{
    std::size_t start = 0;
    while (start <= list.size()) {
        const std::size_t comma = list.find(',', start);
        const std::string item =
            list.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        if (item == value) return true;
        if (comma == std::string::npos) return false;
        start = comma + 1;
    }
    return false;
}

}  // namespace

Collected collect(const SessionCaller& caller, const std::string& name,
                  const std::vector<std::string>& positional,
                  const std::vector<std::pair<std::string, std::string>>& named)
{
    Collected out;
    const mmdm::SessionDecl* row = mmdm::find_session_decl(name);
    if (row == nullptr) {
        out.problem = caller.label + ": no action of this session has that name; nothing was done";
        return out;
    }
    //   参数名从声明表的参数逐格取：关键字参数匹配的就是这里这些名字。
    std::vector<std::string> names;
    names.reserve(row->params.size());
    for (const mmdm::SessionDeclParam& param : row->params) names.push_back(param.name);
    out.values.assign(names.size(), std::string());
    std::vector<bool> filled(names.size(), false);
    for (const auto& pair : named) {
        bool matched = false;
        for (std::size_t k = 0; k < names.size(); ++k) {
            if (names[k] != pair.first) continue;
            out.values[k] = pair.second;
            filled[k] = true;
            matched = true;
            break;
        }
        if (!matched) {
            std::string declared;
            for (std::size_t k = 0; k < names.size(); ++k) {
                if (k != 0) declared += ", ";
                declared += names[k];
            }
            out.problem = caller.label + " takes no parameter named " + pair.first +
                          (declared.empty() ? " (it declares no parameters)"
                                            : " (it declares: " + declared + ")") +
                          "; nothing was done";
            return out;
        }
    }
    //   位置参数按**声明顺序**填，但只填这一条路真的收的那几个（声明表那一行说谁收它）：一个名字
    //   两条路的那一行里，位置参数因此落在这一条路收的第一个参数上，命令行那条路的开关不会被一个
    //   位置值悄悄填上 —— 填上了就会绕过"这条路上它会被具名拒绝"那一条。
    std::size_t next = 0;
    for (const std::string& value : positional) {
        while (next < names.size() &&
               (filled[next] || (row->params[next].paths & mmdm::kOnTheSessionPath) == 0)) {
            ++next;
        }
        if (next >= names.size()) {
            out.problem = caller.label + " got " + std::to_string(positional.size()) +
                          " positional values but declares fewer parameters; nothing was done";
            return out;
        }
        out.values[next] = value;
        filled[next] = true;
    }
    //   必填那一格读声明（只有"两条路都真的需要"的那几个）：某一条路自己的要求由那一条路的实现
    //   具名拒绝（命令行那条路缺 --model 就是那样），不在这里替它把关。
    for (std::size_t k = 0; k < names.size(); ++k) {
        if (filled[k] || !row->params[k].required) continue;
        out.problem = caller.label + " needs " + names[k] + "; nothing was done";
        return out;
    }
    out.ok = true;
    return out;
}

std::string value_of(const mmdm::SessionDecl* row, const Collected& args, const std::string& name)
{
    if (row == nullptr) return {};
    for (std::size_t k = 0; k < row->params.size() && k < args.values.size(); ++k) {
        if (row->params[k].name == name) return args.values[k];
    }
    return {};
}

mmdm::SessionActionAnswer refused(const std::string& line)
{
    mmdm::SessionActionAnswer result;
    result.refused = true;
    result.text = line;
    return result;
}

std::string fold_line(const std::string& text)
{
    std::string out = text;
    for (char& c : out) {
        if (c == '\n' || c == '\r') c = ' ';
    }
    return out;
}

std::string session_action_refusal(const AppSession* session, const SessionCaller& caller,
                                   const std::string& name,
                                   const std::vector<std::string>& positional,
                                   const std::vector<std::pair<std::string, std::string>>& named,
                                   bool the_host_has_the_capability)
{
    //   顺序就是"碰会话之前"的顺序：先看有没有会话对象、再收参数、再看有没有现成的会话、
    //   再看形状、最后看那几条要宿主能力的。**这里一个字节都不许改会话** —— 算子面的 poll 问的
    //   就是它，答否就是"什么都没做"。
    if (session == nullptr) return refuse_missing_session(caller);
    const Collected args = collect(caller, name, positional, named);
    if (!args.ok) return args.problem;
    const mmdm::SessionDecl* row = mmdm::find_session_decl(name);
    //   一个名字两条路的那一行：这张参数表是**并集**，所以"这一条路不履行的那些"要给出来 ——
    //   收下不动是禁止的（给开关的人会以为那件事做了）。哪条路收哪个参数只有一个出处：表里
    //   那一格（paths），这一处只是把那一格读成一句话。它排在"碰会话之前"，所以拒绝 = 什么都没做。
    if (row != nullptr) {
        for (std::size_t k = 0; k < row->params.size() && k < args.values.size(); ++k) {
            if (args.values[k].empty()) continue;
            const mmdm::SessionDeclParam& param = row->params[k];
            if (this_path_takes(param) || this_path_pins_it(param)) continue;
            return caller.label + ": refusing: --" + param.name + " is a parameter of the headless entry (the"
                                  " one that walks a model file through a motion); this entry writes the frame"
                                  " this session stands on, with the physics this session has, so it refuses --" +
                                  param.name + " instead of ignoring it - not one byte was written";
        }
    }
    //   两条路的闭集**不同**的那一格（今天只有 dump_bones 的 --format）：这一条路只收它自己那几个
    //   取值。闭集相同的那几格不在这里判 —— 那是实现自己的话（它本来就在拒绝值不合法的那些）。
    if (row != nullptr) {
        for (std::size_t k = 0; k < row->params.size() && k < args.values.size(); ++k) {
            if (args.values[k].empty()) continue;
            const mmdm::SessionDeclParam& param = row->params[k];
            if (param.session_values.empty() || param.session_values == param.values) continue;
            if (in_csv_list(param.session_values, args.values[k])) continue;
            return caller.label + ": refusing: --" + param.name + " '" + args.values[k] + "' is not one this"
                                  " entry writes (it writes " + param.session_values + "); '" + args.values[k] +
                                  "' is the headless entry's other shape, and this entry writes the shape json"
                                  " writes - not one byte was written";
        }
    }
    //   「这个前端还没有会话」不是**不要现成会话**那几行的拒绝理由：那一问只有一处实现
    //   （needs_an_existing_session，读的就是声明里那两列）。
    if (needs_an_existing_session(row) && !session->has_session()) {
        return refuse_missing_session(caller);
    }
    //   形状判定：取值不合法就是**拒绝**（什么都没做），不进会话。
    int frame = 0;
    int index = 0;
    double value = 0.0;
    if (name == "set_frame" && !parse_int(args.at(0), &frame)) {
        return caller.label + " needs frame as a decimal integer, got '" + args.at(0) +
               "'; nothing was done";
    }
    if (name == "select_bone" && (!parse_int(args.at(0), &index) || index < 0)) {
        return caller.label + " needs index as a non-negative decimal integer, got '" + args.at(0) +
               "'; nothing was done";
    }
    if (name == "edit_pose" && !parse_double(args.at(1), &value)) {
        return caller.label + " needs value as a decimal number, got '" + args.at(1) +
               "'; nothing was done";
    }
    if (name == "keypose" && !parse_int(args.at(1), &frame)) {
        return caller.label + " needs frame as a decimal integer, got '" + args.at(1) +
               "'; nothing was done";
    }
    //   要**宿主能力**的那几行（读眼前那个窗口 / 把它写成 PNG）：这一台有没有那种能力是一个**事实**
    //   （不是一个参数）—— 没有就是具名拒绝（那一句仍只有一处实现），而不是给一个看起来成功的读数。
    //   哪几行要它读的是声明表那一列（唯一一处）；抓窗口那条先看窗口再看路径 —— 与它自己的实现
    //   同一个顺序。
    if (mmdm::needs_the_host_capability(row) && !the_host_has_the_capability) {
        return refuse_missing_window(caller);
    }
    if (name == "screenshot" && args.at(0).empty()) {
        return caller.label + " needs path: a .png file to write the window into "
                              "(an empty path writes nothing); nothing was done";
    }
    return {};
}

mmdm::SessionActionAnswer run_session_action(AppSession& session, const SessionCaller& caller,
                                             const std::string& name,
                                             const std::vector<std::string>& positional,
                                             const std::vector<std::pair<std::string, std::string>>& named,
                                             bool the_host_has_the_capability)
{
    const std::string early =
        session_action_refusal(&session, caller, name, positional, named, the_host_has_the_capability);
    if (!early.empty()) return refused(early);
    const Collected args = collect(caller, name, positional, named);
    //   这一行的声明（命令名与它收哪几个参数都读它）：调度那一处要按**名字**取参数值（一个名字
    //   两条路的那一行里，位置参数落在哪一个参数上由表序 + paths 那一格定）。
    const mmdm::SessionDecl* row = mmdm::find_session_decl(name);

    //   要宿主能力的那两行**不住在这一层**（它只碰会话）：它们由界面层那一半自己那个窗口去做。
    //   真送到这里来时按"缺那种能力"具名拒绝 —— 那一句仍来自那唯一一处，不在这里另写一句。
    if (mmdm::needs_the_host_capability(row)) return refused(refuse_missing_window(caller));

    //   形状判定在上面的前置判定里已经过了，这里再解析一次同样的那几格（上面的判定是**拒绝**，
    //   这里是给下面那几条路用的值）。
    int frame = 0;
    int index = 0;
    double value = 0.0;
    if (name == "set_frame") (void)parse_int(args.at(0), &frame);
    if (name == "select_bone") (void)parse_int(args.at(0), &index);
    if (name == "edit_pose") (void)parse_double(args.at(1), &value);
    if (name == "keypose") (void)parse_int(args.at(1), &frame);

    AppOutcome outcome;
    AppEvidence evidence;
    AppAppearance appearance;
    AppDigest digest;
    // 点名要的那三份读数是**现算**的（证据 = 摘要 + 产物；外观 = 那一批要上传的字节；摘要 =
    // 摘要算子按作用域交回来的那 64 位），而且各只有那一条命令带出门：走别的命令时下面那几格不传，
    // 答案里就没有它们。
    const bool named_the_evidence = (name == "evidence");
    const bool named_the_appearance = (name == "appearance");
    const bool named_the_digest = (name == "digest");
    //   读状态那一条：它答的就是那份会话状态文档**本身**（下面收尾那一处交的就是它），所以这一条
    //   命令没有第二件要算的事。它也因此与别人有两处不同：读一次不碰会话、也不在会话那本账上留
    //   一行（读状态那条动作走的就是这条路：直接把这份文档交出去，它不是一条会改会话的动作）。
    //   结论那一句**读声明表里那一句人话**（算子面的 summary 与它是同一份），不在这里写第二遍。
    if (name == "state") {
        outcome.ok = true;
        outcome.status = "ok";
        //   到不了 row == nullptr（上面那一段前置判定已经按表问过一次）；真到了也只是那一句人话
        //   是空的，而这份文档照旧交出去。
        outcome.message = caller.label + ": " + (row != nullptr ? row->doc : std::string());
    }
    else if (named_the_evidence) outcome = session.evidence_command(&evidence);
    else if (named_the_appearance) outcome = session.appearance_command(&appearance);
    //   摘要那条命令：四格按**声明**取（作用域 + 三个上下文钉子），原样交给摘要算子 ——
    //   这条命令自己不算摘要，也不做任何形状判定（那都是算子声明里的事实）。
    else if (name == "digest") {
        outcome = session.digest_command(args.at(0), args.at(1), args.at(2), args.at(3), &digest);
    }
    else if (name == "new_project") outcome = session.new_project();
    else if (name == "open_model") outcome = session.open_model(args.at(0));
    else if (name == "open_motion") outcome = session.open_motion(args.at(0));
    else if (name == "open_project") outcome = session.open_project(args.at(0));
    else if (name == "save_project") outcome = session.save_project(args.at(0));
    else if (name == "export_baked_vmd") outcome = session.export_baked_vmd(args.at(0));
    else if (name == "dump_bones") {
        //   两条路合一个名字那一行：位置参数落在 output 上（表里它是这一条路收的第一个参数），
        //   而 --model 在这一条路上是一根**钉子**（省略 = 用会话此刻那个模型）：点名了就必须是
        //   这个会话此刻那个模型，对不上具名拒绝、一个字节都不写。那一格由实现自己判 —— 只有宿主
        //   看得见"这个会话此刻那个模型"（算子层看不见会话），与摘要那条命令那几根钉子是同一个
        //   位置、同一个理由。
        outcome = session.dump_bones(value_of(row, args, "output"), std::string(),
                                     value_of(row, args, "model"));
    }
    else if (name == "select_model") outcome = session.select_model();
    else if (name == "undo") outcome = session.undo();
    else if (name == "redo") outcome = session.redo();
    else if (name == "set_frame") outcome = session.set_frame(frame);
    else if (name == "select_bone") outcome = session.select_bone(index);
    else if (name == "edit_pose") outcome = session.edit_pose(args.at(0), value);
    //   "None" / "" = 用会话当前选中那根骨（与菜单那条路同一个约定）。
    else if (name == "keypose") {
        outcome = session.keypose(args.at(0) == "None" ? std::string() : args.at(0), frame);
    } else if (name == "set_preview") {
        //   与菜单同一个命令名、同一处实现：AppSession::set_preview（值不合法 ⇒ 具名拒绝，什么都不做）。
        outcome = session.set_preview(args.at(0));
    } else if (name == "reset_physics") {
        //   与菜单同一个命令名、同一处实现：AppSession::reset_physics（只在实时预览下做事，别处具名拒绝）。
        outcome = session.reset_physics();
    } else if (name == "toggle_physics") {
        //   与菜单同一个命令名、同一处实现：AppSession::toggle_physics（切的是会话的 profile，
        //   切一次 = 用新 profile 重建会话；没有会话时具名拒绝）。
        outcome = session.toggle_physics();
    } else {
        return refused(caller.label + ": no action of this session has that name; nothing was done");
    }

    //   结论按那唯一一份状态到退出码的映射分档：动作点名拒绝了 = 什么都没做 = 2。
    mmdm::SessionActionAnswer result;
    if (!outcome.ok) {
        result.refused = true;
        result.text = fold_line(outcome.message.empty()
                                    ? (caller.label + ": the action on this session refused it (status " +
                                       outcome.status + "); nothing was done")
                                    : outcome.message);
    } else {
        result.text = fold_line(outcome.message);
    }
    // 被拒的那条（什么都没做）也不带读数：那几格跟着"这次请求真的答出来了"一起给。
    result.state_json = session_state_json(session, caller.surface,
                                           (named_the_evidence && outcome.ok) ? &evidence : nullptr,
                                           (named_the_appearance && outcome.ok) ? &appearance : nullptr,
                                           (named_the_digest && outcome.ok) ? &digest : nullptr);
    return result;
}

SessionActionHost::SessionActionHost(AppSession* session, std::string surface)
    : session_(session), surface_(std::move(surface))
{
}

bool SessionActionHost::has_a_session() const { return session_ != nullptr; }

std::string SessionActionHost::refusal(
    const std::string& label, const std::string& action, const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named) const
{
    //   算子面问的那一问：这一段判定就是跑起来之后**头一件事**，所以答否 = 什么都没做。
    //   数据里那一格（surface）在这一问里用不上 —— 拒绝不带数据。这一层没有宿主那种能力（它只碰
    //   会话），所以那一格是 false：要宿主能力的那几行在这一层上具名拒绝。
    const SessionCaller caller{label, surface_};
    return session_action_refusal(session_, caller, action, positional, named, false);
}

mmdm::SessionActionAnswer SessionActionHost::run(
    const std::string& label, const std::string& action, const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named)
{
    const SessionCaller caller{label, surface_};
    //   这一台没有会话对象时**是一个答复**（不是没填的字段）：与算子面那一问同一句话，一个字节都
    //   不做。
    if (session_ == nullptr) return refused(refuse_missing_session(caller));
    return run_session_action(*session_, caller, action, positional, named, false);
}

}  // namespace gui
}  // namespace mmdm
