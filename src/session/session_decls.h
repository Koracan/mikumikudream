#pragma once

#include <string>
#include <utility>
#include <vector>

#include "operators/registry.h"

namespace mmdm {

struct Session;
struct ReadingContext;

namespace session {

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

struct SessionDeclImpl {
    SessionDeclImpl(OperatorResult (*the_run)(ReadingContext &, const Params &, const std::string &),
                    std::string (*the_refusal)(const ReadingContext &, const Params &, const std::string &))
        : run(the_run), refusal(the_refusal) {}

    //  这一行收的是借条：这一次调用的现场（画布那一对像素）与它动的那份会话都在上面。
    OperatorResult (*run)(ReadingContext &, const Params &, const std::string &surface);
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
    //   迁移期那一格：这一行的实现今天仍从会话借可写的那一张借条（账本"今天带哪一半"那一列）。
    //   它与 writes 不是一回事：writes 说这一条调用写哪一份输入，这一格说实现还站在旧上下文上。
    //   一组一组搬完之后，这一格与该组的行一起删。
    bool it_still_takes_the_writable_ticket = false;
};

const std::vector<SessionDecl> &session_decls();

const SessionDecl *find_session_decl(const std::string &name);

} // namespace session
}
