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
                     std::string param_session_values, bool param_required, Ways param_ways,
                     ParamType param_type)
        : name(std::move(param_name)),
          help(std::move(param_help)),
          values(std::move(param_values)),
          session_values(std::move(param_session_values)),
          required(param_required),
          ways(param_ways),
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
    SessionDeclImpl(OperatorResult (*the_run)(SessionMarker&, const Params&, const std::string&),
                    std::string (*the_refusal)(const SessionMarker*, const Params&, const std::string&))
        : run(the_run), refusal(the_refusal) {}

    OperatorResult (*run)(SessionMarker&, const Params&, const std::string& surface);
    std::string (*refusal)(const SessionMarker*, const Params&, const std::string& surface);
};

struct SessionDecl {
    std::string name;
    std::vector<SessionDeclParam> params;
    std::string doc;
    SessionDeclKind kind = SessionDeclKind::Action;
    SessionDeclContext context = SessionDeclContext::None;
    bool creates_the_session = false;
    std::string face_note;
    SessionDeclFaceKind face_kind = SessionDeclFaceKind::Interactive;
    SessionDeclImpl impl;
};

const std::vector<SessionDecl>& session_decls();

const SessionDecl* find_session_decl(const std::string& name);

}
