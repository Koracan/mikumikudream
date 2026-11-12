#pragma once

#include "session/app_state.h"
#include "session/row_model.h"
#include "session_next/session_state.h"

namespace mmdm {
namespace session {

class AppSession;
class TimelineSession;

//  这三份读数从会话的方法搬到了这一处：它们的答案由这一份会话的三份值（编辑数据、视图、编辑史）
//  与宿主那一份派生存储算出，键在 AppStateStamp / RowModelSlot 里各自说全。
//  当前模型：编辑数据说有几份模型，视图说选择站在哪一份上；两个输入之外没有第三个来源。
CurrentModel the_current_model(const TimelineSession &live);
//  行模型：键是编辑数据的身份（它盖住每一份模型的号、身份与编辑版本、模型数）与解析这些资产的这一份会话。
const RowModel &the_row_model(const AppSession &session);
//  状态：一份答案与它是按哪几个号算出来的。不在三份值里的那些会话事实（存盘点、会话代号、渲染设备、
//  工程路径、装载记录的末尾、文档上那枚格式戳、文档给当前模型写下的引用、撤销史游标站着的那一格）由
//  这一份会话回答，戳把它们逐格说出来。
AppStateStamp the_state_stamp(const AppSession &session);
//  状态：同一次查询命中宿主那一份派生存储里记着的那一份；没有命中就按三份值重算一次并记下。
AppState the_state(const AppSession &session);

}
}
