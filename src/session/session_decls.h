#pragma once

#include <string>
#include <utility>
#include <vector>

#include "operators/registry.h"

namespace mmdm {

struct SessionMarker;

enum class SessionDeclKind { Action, NamedReading, Count };

enum class SessionDeclFaceKind { Interactive, TwoWays };

enum class SessionDeclContext { None, Session };

struct SessionDeclParam {
    SessionDeclParam(std::string param_name, std::string param_help, std::string param_values,
                     std::string param_session_values, bool param_required, Ways param_ways, ParamType param_type)
        : name(std::move(param_name)), help(std::move(param_help)), values(std::move(param_values)),
          session_values(std::move(param_session_values)), required(param_required), ways(param_ways),
          type(param_type) {}

    std::string name;
    std::string help;
    std::string values;
    std::string session_values;
    bool required;
    Ways ways;
    ParamType type;
};

struct SessionDeclImpl {
    SessionDeclImpl(OperatorResult (*the_run)(SessionMarker &, const Params &, const std::string &),
                    std::string (*the_refusal)(const SessionMarker *, const Params &, const std::string &))
        : run(the_run), refusal(the_refusal) {}

    OperatorResult (*run)(SessionMarker &, const Params &, const std::string &surface);
    std::string (*refusal)(const SessionMarker *, const Params &, const std::string &surface);
};

struct SessionDecl {
    std::string name;
    std::vector<SessionDeclParam> params;
    std::string doc;
    //   这一行在算子声明上那一格：为真就是这一次调用不改会话（这一行自己说，没有缺省值）。
    SessionDeclKind kind = SessionDeclKind::Action;
    bool readonly = false;
    SessionDeclContext context = SessionDeclContext::None;
    bool creates_the_session = false;
    std::string face_note;
    SessionDeclFaceKind face_kind = SessionDeclFaceKind::Interactive;
    //   这一行在算子表里露不露面（Visible = 进 --help 清单与随包文档，Internal = 仍可按名调用）。
    //   这是这一格的唯一来源：算子的可见性由 session_operator_list.cpp 读这一格装上，不另列名单。
    //   同名两半的行（TwoWays）由注册表的合成规则决定整条露不露面（有一半 Internal 整条就 Internal），
    //   所以这一格说的一直是「这一半」。
    OperatorVisibility visibility = OperatorVisibility::Visible;
    SessionDeclImpl impl;
};

const std::vector<SessionDecl> &session_decls();

const SessionDecl *find_session_decl(const std::string &name);

}
