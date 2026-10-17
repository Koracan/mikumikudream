#include "session/operator_list.h"

#include <string>
#include <utility>

#include "operators/interaction_context.h"
#include "session/session_decls.h"

namespace mmdm {

Operator make_beat_schedule_operator();
Operator make_gizmo_dump_operator();
Operator make_timeline_dump_operator();
Operator make_viewport_dump_operator();
//   摘要算子要的那三份字节只有会话给得出来（DigestSources 的实现就在这个库里，见 digest_sources.cpp），
//   见 digest_sources.cpp），所以它的声明与那一份作用域表（content_digest.h）跟着会话走。
Operator make_content_digest_operator();

namespace {

//   表里那一列 -> 交互上下文那几位。三个值都带 kNeedsWindow：这几行都是交互入口，"有一个交互上下文"
//   是它们的共同前提。要一个**现成会话**的只有 Session 那几行 —— Window 那两条答的是眼前那个窗口
//   （它是不是**真**窗口是 poll 当场问的那一次动态判定，不进这几位）。
unsigned requirements_of(SessionDeclContext context) {
    switch (context) {
        case SessionDeclContext::Session:
            return kNeedsWindow | kNeedsSession;
        case SessionDeclContext::Window:
        case SessionDeclContext::None:
            break;
    }
    return kNeedsWindow;
}

std::vector<std::pair<std::string, std::string>> named_params(const Params& params) {
    return std::vector<std::pair<std::string, std::string>>(params.begin(), params.end());
}

//   一行会话面的算子入口：把它收到的参数原样交给宿主（它才是那**一份**实现），把答案里的结论放进
//   日志那一格，把**这次运行自己产出的那份文档**放进数据那一格。
//
//   为什么是"这次运行产出的"、不是"宿主现读的那一份"：点名要的那几族读数只在这条命令跑起来的那
//   一次里被算出来（编码产物 / 装配视口 / 摘要各只算一遍，见那一份**唯一**的序列化点），所以那份
//   文档就是这些读数被算出来的那一刻留下的东西 —— 换一条命令去读会话，那些格子**缺席**（不是空串、
//   不是上一次的旧值）。命令那一族与读数那一族走的是同一条路：这里只说"这一行的命令跑一遍，把它
//   交出来的那份文档带上"，别的形状（哪几格在）由那个序列化点说。
OperatorResult invoke_the_session_row(const SessionDecl& row, const Params& params,
                                      InteractionContext& ctx) {
    OperatorResult out;
    if (ctx.session_actions == nullptr) {
        //   这个前端没有能动的会话：同一句具名理由（那三句只有一处实现）。
        out.refuse(missing_context_reason(kNeedsSession, row.name));
        return out;
    }
    const SessionActionAnswer answer =
        ctx.session_actions->run(row.name, row.name, {}, named_params(params));
    //   实现交回来的那一格（refused）**就是**算子答案里那一格：它本来就知道自己一个字节都没动，
    //   所以这一跑是拒绝还是"跑了但判定否"不必由前端从措辞里去猜（拒绝报 2、判定否报 1）。
    if (answer.refused) {
        out.refuse(answer.text);
    } else {
        out.ok = true;
        out.log = {log_line(LogLevel::Ok, answer.text)};
    }
    //   数据那一半：**拒绝的那一次也交**（它说的是"这个会话现在长这样"，一个字节都没动），因为
    //   "声明带数据却交不出"在两个出口那里是一条具名拒绝 —— 拒绝本来就不带答案，没有理由让那条
    //   规矩把一次正常的拒绝报成拼坏的文本。
    out.data_json = answer.state_json;
    return out;
}

//   一行会话面的算子：名字 / 一句人话 / 参数表都读那一行（一个名字一张表），上下文那几位也读那一列
//   —— 这一行的**全部声明**只有这一处。一个名字两条路的那一行在这一处只交**交互那一半**：无头那一
//   半由它自己的模块交（同一个名字），安装期把两半合成一条。
Operator make_the_row_operator(const SessionDecl& row) {
    Operator op;
    op.name = row.name;
    op.summary = row.doc;
    for (const SessionDeclParam& param : row.params) {
        //   这一格照抄声明的 required（只有"两条路都真的需要"的那几个是必填）；参数都要一个值，
        //   闭集那一列也照抄（那是**命令行**那条路那一格；交互那条路自己的闭集见 session_values）。
        //   类型与适用域那一格也是照抄：这一行的参数表报的两格与算子那一张表是同一份位集 ——
        //   翻译就是这一行，没有第二套"哪条路履行它"。
        op.params.push_back(OperatorParam{param.name, param.required, true, param.help, param.values,
                                          param.type, param.ways});
    }
    declare_context(op, requirements_of(row.context));
    const auto needs_the_context = op.poll;   // declare_context 填的那一份（唯一写法）
    const std::string name = op.name;
    op.poll = [needs_the_context, name](const Params& params, const InteractionContext* context) {
        //   一问"这个上下文里能跑吗"（那几位与机读出口报的是同一个值），二问"这一次调用会被拒绝吗"
        //   —— 后者问的是实现里**同一段前置判定**，所以拒绝在算子面上也是"什么都没做"，而不是跑完了
        //   才发现判定否。
        if (const std::string reason =
                needs_the_context ? needs_the_context(params, context) : std::string();
            !reason.empty()) {
            return reason;
        }
        if (context == nullptr) return std::string();   // 上面那一位已经点过名了
        if (context->session_actions == nullptr) return missing_context_reason(kNeedsSession, name);
        return context->session_actions->refusal(name, name, {}, named_params(params));
    };
    //   答案带数据那一半：这一族的每一条答案都要交那份会话状态（见上面那一处）。
    op.answer_carries_data = true;
    //   它**不**声明 writes_edit_data：这条动作改的是会话（会话自己那一份实现里已经记过账 ——
    //   撤销栈、收尾、重算都是它的事），而这一格说的是"算子手里的那份场景可能变"，借出去的可变
    //   引用与端口那条事务都跟着它走；这一族一个字节都不碰那份场景。
    op.invoke = [&row](const Params& params, InteractionContext& ctx) {
        return invoke_the_session_row(row, params, ctx);
    };
    return op;
}

}  // namespace

std::vector<Operator> session_operators() {
    std::vector<Operator> out;
    for (const SessionDecl& row : session_decls()) {
        //   没有算子面的那一行在 face_note 里说了为什么 —— 跳过它是**声明**说的，不是这里猜的。
        if (!row.face_note.empty()) continue;
        out.push_back(make_the_row_operator(row));
    }
    //   会话库自己那四条：纯算式与几条点名读数（它们不需要会话，所以不读上面那张表）。
    out.push_back(make_beat_schedule_operator());
    out.push_back(make_gizmo_dump_operator());
    out.push_back(make_timeline_dump_operator());
    out.push_back(make_viewport_dump_operator());
    //   摘要那一格：它点名要的三份字节不住在 Scene 里，只有会话给得出来（DigestSources）。
    out.push_back(make_content_digest_operator());
    return out;
}

}  // namespace mmdm
