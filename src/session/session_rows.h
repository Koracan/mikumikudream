//   会话上那一张声明表（session/session_decls.h）的**实现**：一行一个符号，里面两格（跑什么 /
//   会不会被拒）。
//
//   为什么住在会话库里、按行拆开：会话动作只有一份实现，而"有哪几条"只有那一张表一处说 —— 那两件事
//   要能同时成立，就得让表里每一行自己指着它的实现。名字退回标签身份（拒词里用它），不再被它分派：
//   这里没有一处 if (name == ...)，也没有一处参数收集（参数按声明由框架收好，值按名字从 Params 取，
//   转换只在算子层那一处）。
//
//   要**真窗口**的那两条（窗口读数 / 截图）不在这里：它们不是会话上的事，名字与实现都住界面层
//   （src/gui/interface_layer_operators.cpp），会话库不链 Qt，也就看不见那种窗口。
#pragma once

#include "session/session_decls.h"

namespace mmdm {
namespace gui {

//   表里每一行那两个实施格。加一行不填实现 = 编译错误（SessionDeclImpl 没有默认构造）。
extern const SessionDeclImpl kStateRow;
extern const SessionDeclImpl kLogRow;
extern const SessionDeclImpl kEvidenceRow;
extern const SessionDeclImpl kAppearanceRow;
extern const SessionDeclImpl kDigestRow;
extern const SessionDeclImpl kNewProjectRow;
extern const SessionDeclImpl kOpenModelRow;
extern const SessionDeclImpl kOpenMotionRow;
extern const SessionDeclImpl kOpenProjectRow;
extern const SessionDeclImpl kSaveProjectRow;
extern const SessionDeclImpl kExportBakedVmdRow;
extern const SessionDeclImpl kDumpBonesRow;
extern const SessionDeclImpl kSetFrameRow;
extern const SessionDeclImpl kSelectBoneRow;
extern const SessionDeclImpl kPickRow;
extern const SessionDeclImpl kSelectModelRow;
extern const SessionDeclImpl kEditPoseRow;
extern const SessionDeclImpl kKeyposeRow;
extern const SessionDeclImpl kUndoRow;
extern const SessionDeclImpl kRedoRow;
extern const SessionDeclImpl kSetPreviewRow;
extern const SessionDeclImpl kSetRenderDeviceRow;
extern const SessionDeclImpl kResetPhysicsRow;
extern const SessionDeclImpl kTogglePhysicsRow;
extern const SessionDeclImpl kMoveCameraRow;
extern const SessionDeclImpl kTogglePanelRow;

}  // namespace gui
}  // namespace mmdm
