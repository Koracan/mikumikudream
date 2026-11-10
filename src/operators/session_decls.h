#pragma once

#include <string>
#include <utility>
#include <variant>
#include <vector>

#include "operators/registry.h"

namespace mmdm {

struct Session;
struct ReadingContext;
struct WritingContext;

namespace session {

class AppSession;

enum class SessionDeclKind { Action, NamedReading, Count };

struct SessionDeclParam {
    SessionDeclParam(std::string param_name, std::string param_help, std::string param_values, bool param_required,
                     ParamType param_type)
        : name(std::move(param_name)), help(std::move(param_help)), values(std::move(param_values)),
          required(param_required), type(param_type) {}

    std::string name;
    std::string help;
    std::string values;
    bool required;
    ParamType type;
};

//  一行的实现收哪一半，由它的类型说：不写输入的那一条收只读的那一半，会写的那一条收会话那一份与只读的那一半。
//  声明表上没有第二个格子解释"这一行到底写不写"。
struct SessionReadingImpl {
    explicit SessionReadingImpl(OperatorResult (*the_run)(const ReadingContext &, const Params &)) : run(the_run) {}

    OperatorResult (*run)(const ReadingContext &, const Params &);
};

//  写的那一行拿到的那一份会话：AppSession 这个具体类型只在声明表这一处与 WritingContext 对上，别处都按名字取不着。
struct SessionWritingImpl {
    explicit SessionWritingImpl(OperatorResult (*the_run)(AppSession &, const ReadingContext &, const Params &))
        : run(the_run) {}

    OperatorResult (*run)(AppSession &, const ReadingContext &, const Params &);
};

struct SessionDeclImpl {
    SessionDeclImpl(OperatorResult (*the_run)(const ReadingContext &, const Params &),
                    std::string (*the_refusal)(const ReadingContext &, const Params &, const std::string &))
        : run(SessionReadingImpl(the_run)), refusal(the_refusal) {}
    SessionDeclImpl(OperatorResult (*the_run)(AppSession &, const ReadingContext &, const Params &),
                    std::string (*the_refusal)(const ReadingContext &, const Params &, const std::string &))
        : run(SessionWritingImpl(the_run)), refusal(the_refusal) {}

    //  这一行的实现收的是借条上那一半（写的那一行还收会话那一份）：这一次调用的现场与它动的那份都在上面。
    std::variant<SessionReadingImpl, SessionWritingImpl> run;
    std::string (*refusal)(const ReadingContext &, const Params &, const std::string &surface);
};

struct SessionDecl {
    std::string name;
    std::vector<SessionDeclParam> params;
    std::string doc;
    SessionDeclKind kind = SessionDeclKind::Action;
    //   这一行在算子声明上那一格：这一次调用可以写哪几份输入（这一行自己说，没有缺省值）。
    Writes writes;
    std::string face_note;
    //   这一行在算子表里露不露面（Visible = 进 --help 清单与随包文档，Internal = 仍可按名调用）。
    //   这是这一格的唯一来源：算子的可见性由 session_operator_list.cpp 读这一格装上，不另列名单。
    OperatorVisibility visibility = OperatorVisibility::Visible;
    SessionDeclImpl impl;
    //   这一行在算子声明上的答案形状：Text 是这一行自己写下的文本，State 是会话状态那一个类型（文本由它序列化）。
    AnswerShape answer_shape = AnswerShape::Text;
};

//  编辑史那三条写者的名字。推检查点没有人按名喊它（喊它的是口在最外层作用域收尾时的那一声），而它压出来的
//  那一格上的标签是写这一份值的算子的名字，所以这两个名字各有自己的来源。
constexpr const char *kPushCheckpointOperatorName = "push_checkpoint";

const std::vector<SessionDecl> &session_decls();

const SessionDecl *find_session_decl(const std::string &name);

} // namespace session
}
