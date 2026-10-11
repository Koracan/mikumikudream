#include "gui/session_executor.h"

#include "gui/screenshot.h"
#include "gui/shell.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QWidget>

#include <cstdlib>
#include <string>
#include <vector>

#include "io/json_writer.h"
#include "operators/registry.h"

namespace mmdm {
namespace gui {
namespace {

// 「没有会话」的具名拒绝：它问的是注册表那**唯一**的一份实现（算子的 poll 也问它），
// 所以同一件拒绝在命令行、在控制台、在端口上是逐字相同的那一句。
std::string refuse_missing_session(const std::string& command)
{
    return mmdm::no_session_refusal("session." + command);
}

std::string refuse_missing_window(const std::string& command)
{
    return mmdm::no_window_refusal("session." + command);
}

//   这些命令**造**一个会话，所以「还没有会话」不是它们的拒绝理由（那是静默拒绝：新建工程
//   之后当然没有会话）。其余每一条都要现成的会话，缺了就具名拒绝。
bool makes_the_session(const std::string& command)
{
    return command == "new_project" || command == "open_model" || command == "open_motion" ||
           command == "open_project";
}

const mmdm::SessionCommandDecl* find_command(const std::string& command)
{
    for (const mmdm::SessionCommandDecl& decl : mmdm::session_command_decls()) {
        if (command == decl.command) return &decl;
    }
    return nullptr;
}

//   参数按**声明**取：命令名与参数名都读 session_command_decls() 那一份，所以「模块上写着
//   收哪几个」与「这里读哪几个」不可能漂成两份。关键字按名字填，位置参数按声明顺序补齐。
struct Collected {
    bool ok = false;
    std::string problem;
    std::vector<std::string> values;
    std::string at(std::size_t index) const { return index < values.size() ? values[index] : std::string(); }
};

Collected collect(const std::string& command, const std::vector<std::string>& positional,
                  const std::vector<std::pair<std::string, std::string>>& named)
{
    Collected out;
    const mmdm::SessionCommandDecl* decl = find_command(command);
    if (decl == nullptr) {
        out.problem = "session." + command + ": no session command has that name; nothing was done";
        return out;
    }
    //   参数名从声明表里那几格**逐个**取（每格一个参数：名字 / 说明 / 闭集取值）：关键字参数
    //   匹配的就是这里这些名字，所以「模块上写着收哪几个」与「这里读哪几个」是同一份。
    std::vector<std::string> names;
    names.reserve(decl->params.size());
    for (const mmdm::SessionParamDecl& param : decl->params) names.push_back(param.name);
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
            out.problem = "session." + command + " takes no parameter named " + pair.first +
                          (declared.empty() ? " (it declares no parameters)"
                                            : " (it declares: " + declared + ")") +
                          "; nothing was done";
            return out;
        }
    }
    std::size_t next = 0;
    for (const std::string& value : positional) {
        while (next < names.size() && filled[next]) ++next;
        if (next >= names.size()) {
            out.problem = "session." + command + " got " + std::to_string(positional.size()) +
                          " positional values but declares fewer parameters; nothing was done";
            return out;
        }
        out.values[next] = value;
        filled[next] = true;
    }
    for (std::size_t k = 0; k < names.size(); ++k) {
        if (filled[k]) continue;
        out.problem = "session." + command + " needs " + names[k] + "; nothing was done";
        return out;
    }
    out.ok = true;
    return out;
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

mmdm::SessionCommandResult refused(const std::string& line)
{
    mmdm::SessionCommandResult result;
    result.refused = true;
    result.exit_code = mmdm::exit_code_refused();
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

//   「把眼前这个窗口写成 PNG」那条会话命令。抓取只有一份实现（gui/screenshot.cpp 的
//   capture_screenshot）；这里只把请求拼出来，再把那几个读数变成响应的字段 —— 与 window 那条
//   一样，逐次读数搭在返回的 JSON 上（脚本与端口读的就是这一个）。
mmdm::SessionCommandResult capture_the_window(QWidget& window, const std::string& path,
                                              const std::string& surface)
{
    if (path.empty()) {
        return refused("session.screenshot needs path: a .png file to write the window into "
                       "(an empty path writes nothing); nothing was done");
    }
    mmdm::gui::ScreenshotRequest request;
    request.path = QString::fromStdString(path);
    request.label = QString::fromUtf8("session.screenshot");
    //   整个窗口、它自己那一对几何：这条命令没有尺寸参数 ⇒ 不缩放、也不封顶。
    request.width = window.width();
    request.height = window.height();
    const mmdm::gui::ScreenshotOutcome shot = mmdm::gui::capture_screenshot(window, request);
    if (!shot.ok) {
        //   capture_screenshot 那一行**已经是**一份点名（哪一处 / 哪条路径 / 什么原因）：会话命令
        //   读的是同一份诊断，只是不带入口那个 [FAIL] 标记，并接上"什么都没做"（半成品已丢掉）。
        std::string why = shot.failure.toStdString();
        const std::string marker = "[FAIL] ";
        if (why.compare(0, marker.size(), marker) == 0) why.erase(0, marker.size());
        return refused(why + "; nothing was done");
    }
    const long long bytes = static_cast<long long>(shot.bytes);
    const std::string size = std::to_string(shot.width) + "x" + std::to_string(shot.height);
    const std::string grab = std::to_string(shot.grab_width) + "x" + std::to_string(shot.grab_height);
    mmdm::SessionCommandResult result;
    result.exit_code = mmdm::exit_code_judged(true);
    //   path **原样**回显（相对路径就是相对路径）—— 与这一族里另外几条写文件的命令同一种形状。
    //   屏幕的像素比（缩放的显示）上 grab() 交出来的比窗口自己的那一对大，这里**说出来**：
    //   不然调用方分不清"这就是窗口自己那么大"与"抓到的像素被缩到了这么大"。
    result.text = "session.screenshot: the whole window in front of this session is written to " + path +
                  " (" + std::to_string(bytes) + " bytes, sha256 " + shot.sha256.toStdString() + ", " + size +
                  (shot.normalized
                       ? "; the pixels grab() handed over are " + grab +
                             " and were resampled to this window's own size (normalized=true)"
                       : "; the pixels grab() handed over are already this window's own size"
                         " (normalized=false)") +
                  ")";
    result.state_json = std::string("{\"surface\":") + json::quote(surface) +
                        ",\"has_window\":true,\"path\":" + json::quote(path) +
                        ",\"bytes\":" + json::integer(bytes) +
                        ",\"sha256\":" + json::quote(shot.sha256.toStdString()) +
                        // 产品（PNG）自己的那一对 = 这一次抓取请求的那一对。
                        ",\"width\":" + json::integer(shot.width) +
                        ",\"height\":" + json::integer(shot.height) +
                        // 取图那一刻窗口的几何（= 请求的那一对）。
                        ",\"window_width\":" + json::integer(request.width) +
                        ",\"window_height\":" + json::integer(request.height) +
                        // grab() 交出来的**原生**像素，与"它有没有被归一化"这一格。
                        ",\"grab_width\":" + json::integer(shot.grab_width) +
                        ",\"grab_height\":" + json::integer(shot.grab_height) +
                        ",\"normalized\":" + (shot.normalized ? "true" : "false") + "}";
    return result;
}

}  // namespace

bool has_a_real_window()
{
    //   offscreen 是一个**空壳**：它把控件排好版，但一个像素也没画出来，也没有 RHI。
    //   「眼前有没有一个窗口」这件事必须说真话，否则「缺窗口」那条拒绝在无头下会被绕过。
    return QGuiApplication::platformName() != QString::fromUtf8("offscreen");
}

//   哪几条会话命令点名要了外观：它们答的东西就是要上传的那一批字节（装配与它的指纹），所以
//   它们要的是那一处收尾。别的命令答的是会话状态 / 姿态 / 证据，与"窗口里画的那一份"无关。
//   抓窗口那条命令也在这一组里（它要的就是那一批字节），但它**自己**手里就是那个窗口：它那一次
//   交给窗口的时机与别处不同（见 .cpp 里那条命令自己的分支），所以它不走端口那条收尾。
bool names_the_appearance(const std::string& command)
{
    return command == "appearance" || command == "window" || command == "screenshot";
}

std::string session_state_json(const AppSession& session, bool has_window, const std::string& surface,
                               const AppEvidence* evidence, const AppAppearance* appearance,
                               const AppDigest* digest)
{
    //   现读（AppSession::state() 每一次都重新读一遍），不是缓存的一份：脚本、探针与判据
    //   读的是这一个函数，所以三个地方看到的逐字相同。
    const AppState state = session.state();
    std::string out = "{";
    const auto field = [&out](const char* name, const std::string& value, bool last = false) {
        if (!out.empty() && out[out.size() - 1] != '{') out += ",";
        out += json::quote(name);
        out += ":";
        out += json::quote(value);
        (void)last;
    };
    const auto flag = [&out](const char* name, bool value) {
        if (out[out.size() - 1] != '{') out += ",";
        out += json::quote(name);
        out += ":";
        out += value ? "true" : "false";
    };
    const auto num = [&out](const char* name, long long value) {
        if (out[out.size() - 1] != '{') out += ",";
        out += json::quote(name);
        out += ":";
        out += json::integer(value);
    };
    const auto real = [&out](const char* name, double value) {
        if (out[out.size() - 1] != '{') out += ",";
        out += json::quote(name);
        out += ":";
        out += json::number(value);
    };
    field("surface", surface);
    flag("has_window", has_window);
    flag("has_session", state.has_session);
    flag("has_model", state.has_model);
    flag("has_motion", state.has_motion);
    field("model_path", state.model_path);
    field("motion_path", state.motion_path);
    field("model_name", state.model_name);
    num("frame", state.frame);
    num("world_frame", state.world_frame);
    num("start_frame", state.start_frame);
    num("end_frame", state.end_frame);
    num("undo_depth", static_cast<long long>(state.undo_depth));
    num("undo_cursor", static_cast<long long>(state.undo_cursor));
    num("selected_bone", state.selected_bone);
    field("selected_bone_name", state.selected_bone_name);
    num("bones", static_cast<long long>(state.bones));
    num("commands", static_cast<long long>(state.commands));
    flag("from_project", state.from_project);
    field("project_path", state.project_path);
    field("profile", state.profile);
    num("substeps", state.substeps);
    real("step_seconds", state.step_seconds);
    flag("physics", state.physics);
    //   预览模式那一格：端口读到的与脚本、状态栏读到的**是同一格**（AppSession::state() 里的那一格）。
    field("preview", state.preview);
    // 点名要证据的那条答案多出来的两格（这份动作此刻的产物）。它们**不是**状态的一部分（状态每一份
    // 都一样），所以它们只能由"这次请求点了名"这件事带进来：没点名时这几格是**缺席**，不是空串、
    // 也不是上一次的旧值。编辑数据那 64 位不在这里 —— 它是摘要那条请求的事。
    if (evidence != nullptr) {
        num("product_bytes", static_cast<long long>(evidence->product_bytes));
        field("product_sha256", evidence->product_sha256);
    }
    // 点名要外观的那条答案多出来的五格：**身份**（那四格）与**内容摘要**（upload_batch_sha256）。
    // 别的答案里它们**缺席**，不是空串，也不是上一次装配出来的那几格。
    if (appearance != nullptr) {
        field("upload_fingerprint", appearance->fingerprint);
        field("upload_batch_sha256", appearance->batch_sha256);
        num("upload_frame", appearance->frame);
        num("upload_vertices", static_cast<long long>(appearance->vertices));
        num("upload_indices", static_cast<long long>(appearance->indices));
    }
    // 点名要摘要的那条答案多出来的两/三格：算出来的是哪个作用域的那 64 位，以及（这个作用域与
    // "某一帧"有关时）它是哪一帧的。编辑数据那一份与帧无关 ⇒ 那一格**缺席**，不是 -1。
    if (digest != nullptr) {
        field("digest_scope", digest->scope);
        field("digest_value", digest->value);
        if (digest->frame >= 0) num("digest_frame", digest->frame);
    }
    out += "}";
    return out;
}

mmdm::SessionCommandResult run_session_command(
    AppSession& session, const std::string& command, const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named, bool has_window)
{
    const Collected args = collect(command, positional, named);
    if (!args.ok) return refused(args.problem);
    if (!session.has_session() && !makes_the_session(command)) {
        return refused(refuse_missing_session(command));
    }


    //   形状判定：取值不合法就是**拒绝**（什么都没做），不进会话。
    int frame = 0;
    int index = 0;
    double value = 0.0;
    if (command == "set_frame" && !parse_int(args.at(0), &frame)) {
        return refused("session." + command + " needs frame as a decimal integer, got '" + args.at(0) +
                       "'; nothing was done");
    }
    if (command == "select_bone" && (!parse_int(args.at(0), &index) || index < 0)) {
        return refused("session." + command +
                       " needs index as a non-negative decimal integer, got '" + args.at(0) +
                       "'; nothing was done");
    }
    if (command == "edit_pose" && !parse_double(args.at(1), &value)) {
        return refused("session." + command + " needs value as a decimal number, got '" + args.at(1) +
                       "'; nothing was done");
    }
    if (command == "keypose" && !parse_int(args.at(1), &frame)) {
        return refused("session." + command + " needs frame as a decimal integer, got '" + args.at(1) +
                       "'; nothing was done");
    }

    AppOutcome outcome;
    AppEvidence evidence;
    AppAppearance appearance;
    AppDigest digest;
    // 点名要的那三份读数是**现算**的（证据 = 摘要 + 产物；外观 = 那一批要上传的字节；摘要 =
    // 摘要算子按作用域交回来的那 64 位），而且各只有那一条命令带出门：走别的命令时下面那几格不传，
    // 答案里就没有它们。
    const bool named_the_evidence = (command == "evidence");
    const bool named_the_appearance = (command == "appearance");
    const bool named_the_digest = (command == "digest");
    if (named_the_evidence) outcome = session.evidence_command(&evidence);
    else if (named_the_appearance) outcome = session.appearance_command(&appearance);
    //   摘要那条命令：四格按**声明**取（作用域 + 三个上下文钉子），原样交给摘要算子 ——
    //   这条命令自己不算摘要，也不做任何形状判定（那都是算子声明里的事实）。
    else if (command == "digest") {
        outcome = session.digest_command(args.at(0), args.at(1), args.at(2), args.at(3), &digest);
    }
    else if (command == "new_project") outcome = session.new_project();
    else if (command == "open_model") outcome = session.open_model(args.at(0));
    else if (command == "open_motion") outcome = session.open_motion(args.at(0));
    else if (command == "open_project") outcome = session.open_project(args.at(0));
    else if (command == "save_project") outcome = session.save_project(args.at(0));
    else if (command == "export_baked_vmd") outcome = session.export_baked_vmd(args.at(0));
    else if (command == "dump_bones") outcome = session.dump_bones(args.at(0));
    else if (command == "select_model") outcome = session.select_model();
    else if (command == "undo") outcome = session.undo();
    else if (command == "redo") outcome = session.redo();
    else if (command == "set_frame") outcome = session.set_frame(frame);
    else if (command == "select_bone") outcome = session.select_bone(index);
    else if (command == "edit_pose") outcome = session.edit_pose(args.at(0), value);
    //   "None" / "" = 用会话当前选中那根骨（与菜单那条路同一个约定）。
    else if (command == "keypose") {
        outcome = session.keypose(args.at(0) == "None" ? std::string() : args.at(0), frame);
    } else if (command == "set_preview") {
        //   与菜单同一个命令名、同一处实现：AppSession::set_preview（值不合法 ⇒ 具名拒绝，什么都不做）。
        outcome = session.set_preview(args.at(0));
    } else if (command == "reset_physics") {
        //   与菜单同一个命令名、同一处实现：AppSession::reset_physics（只在实时预览下做事，别处具名拒绝）。
        outcome = session.reset_physics();
    } else {
        return refused("session." + command + ": no session command has that name; nothing was done");
    }

    //   结论按那唯一一份状态到退出码的映射分档：命令点名拒绝了 = 什么都没做 = 2。
    mmdm::SessionCommandResult result;
    if (!outcome.ok) {
        result.refused = true;
        result.exit_code = mmdm::exit_code_refused();
        result.text = fold_line(outcome.message.empty()
                                      ? ("session." + command + ": the session command refused it (status " +
                                         outcome.status + "); nothing was done")
                                      : outcome.message);
    } else {
        result.exit_code = mmdm::exit_code_judged(true);
        result.text = fold_line(outcome.message);
    }
    // 被拒的那条（什么都没做）也不带读数：那几格跟着"这次请求真的答出来了"一起给。
    result.state_json = session_state_json(session, has_window, "session",
                                           (named_the_evidence && outcome.ok) ? &evidence : nullptr,
                                           (named_the_appearance && outcome.ok) ? &appearance : nullptr,
                                           (named_the_digest && outcome.ok) ? &digest : nullptr);
    return result;
}

WindowSessionBinding::WindowSessionBinding(AppSession* session, MainWindow* window, bool real_window,
                                           std::string surface)
    : session_(session), window_(window), real_window_(real_window), surface_(std::move(surface))
{
}

bool WindowSessionBinding::has_session() const
{
    return session_ != nullptr;
}

bool WindowSessionBinding::has_window() const { return window_ != nullptr && real_window_; }

std::string WindowSessionBinding::surface() const { return surface_; }

std::string WindowSessionBinding::state_json() const
{
    if (session_ == nullptr) {
        return "{\"surface\":\"" + json::quote(surface_) + "\",\"has_window\":" +
               (has_window() ? "true" : "false") + ",\"has_session\":false}";
    }
    return session_state_json(*session_, has_window(), surface_, nullptr, nullptr, nullptr);
}

std::vector<std::string> WindowSessionBinding::command_log() const
{
    if (session_ == nullptr) return std::vector<std::string>();
    return session_->command_log();
}

bool WindowSessionBinding::take_the_naming()
{
    const bool named = named_the_appearance_;
    named_the_appearance_ = false;
    return named;
}

mmdm::SessionCommandResult WindowSessionBinding::run(
    const std::string& command, const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named)
{
    //   这一次执行点了名没有：**只置位、不读走**（读走的是端口那一条收尾），所以一段脚本里
    //   任何一条命令点了名，这一次执行都算点了名。
    if (names_the_appearance(command)) {
        named_the_appearance_ = true;
        //   它要的那批字节的相机矩阵是按窗口自己的像素算的，所以先让窗口把宽高交给会话 —— 不然
        //   第一份装配会用会话手上那份还没交过的宽高，画出来的那一份与点下去的那条射线就不是
        //   同一台相机。
        if (window_ != nullptr) window_->sync_viewport_size();
    }
    if (session_ == nullptr) return refused(refuse_missing_session(command));
    if (command == "window") {
        //   「眼前有没有一个窗口」是一个事实，不是一个参数：没有就是**具名拒绝**（说清缺什么），
        //   而不是给一个看起来成功的读数。拒绝 = 什么都没做。
        if (!has_window()) return refused(refuse_missing_window(command));
        mmdm::SessionCommandResult result;
        result.exit_code = mmdm::exit_code_judged(true);
        result.text = "the window in front of this session is real; ask the viewport for its pixels";
        const MainWindow::ViewportLedger ledger = window_->viewport_ledger();
        result.state_json = std::string("{\"surface\":") + json::quote(surface_) + ",\"has_window\":true,"
                           + "\"width\":" + json::integer(window_->width()) +
                           ",\"height\":" + json::integer(window_->height()) +
                           ",\"uploads\":" + json::integer(static_cast<long long>(ledger.uploads)) + "}";
        return result;
    }
    if (command == "screenshot") {
        //   参数形状与其余会话命令在**同一处**校验（声明表）；「眼前有没有一个真窗口」是一个
        //   事实：没有就是具名拒绝（什么都没做、盘上不留半个文件），而不是一张空壳的照片。
        const Collected args = collect(command, positional, named);
        if (!args.ok) return refused(args.problem);
        if (!has_window()) return refused(refuse_missing_window(command));
        //   为什么**先推后抓**：照片是证据，它照的必须是会话此刻的样子。抓取拿的是窗口此刻真的
        //   画着的那一份，而「这一次点名要了外观」那条收尾住在端口那一侧、跑在整条请求**之后**
        //   —— 顺序反过来的话，第一张照片照的会是一棵**还没被交过**会话的窗口树（第二张才稳定）。
        //   所以这里在抓之前就把会话交给窗口：这是这一条命令手里那个窗口，交给它的那一次点名
        //   就在这里付掉了，端口那条收尾不必再交一遍（不然同一批字节会被交两次，"交了几次"
        //   那条读数也跟着多一格）。
        window_->show_the_session_now();
        //   为什么还要抽一遍事件：交给窗口的那一份字节要**真的**落到像素上才算交过 —— 上传与面板
        //   重排都排在事件队列里，抓之前不抽一遍事件，抓到的会是上一批像素。
        QCoreApplication::processEvents(QEventLoop::AllEvents, 50);
        named_the_appearance_ = false;
        const mmdm::SessionCommandResult shot = capture_the_window(*window_, args.at(0), surface_);
        window_->sync_resident_beat();
        return shot;
    }
    const mmdm::SessionCommandResult result =
        run_session_command(*session_, command, positional, named, has_window());
    //   一条会话命令就能把"这一拍该不该有常驻那一半"的答案改掉（set_preview / set_frame / open_model /
    //   open_motion / undo…）：窗口在这里重新问一次。控制台与控制端口**共用这一条绑定**，所以两条路
    //   都问到了 —— 而这一条路不经过窗口的命令收尾（apply_outcome），少这一下就会"命令改了答案但
    //   节拍器还停在旧答案上"。
    window_->sync_resident_beat();
    return result;
}

AppOutcome WindowSessionBinding::note(const std::string& code, const mmdm::ScriptReport& report)
{
    if (session_ == nullptr) return AppOutcome{};
    //   这一行**不是**会话命令（会话命令是脚本自己在会话上跑的那些），但每一次执行都要在
    //   命令日志里留下**恰好一行** —— 否则「每条 op 恰好一行」那条契约有洞。
    //   三格各管各的（执行器那一侧是一条规则）：拒绝句在 refusal、印出来的东西在 text、崩掉的
    //   那一次自己的 traceback 在 traceback。这一行是**一句话**的结论，所以这里挑那一段：拒绝
    //   就报拒绝句；没拒绝就报印出来的那些；印了东西又崩了的，traceback 追在那一串后面（它才是
    //   那一段代码的结论）；什么都没有（没印、没崩、没拒绝）才是 (no output)。
    std::string verdict;
    if (report.refused) {
        verdict = report.refusal;
    } else {
        verdict = report.text;
        if (!report.traceback.empty()) {
            if (!verdict.empty() && verdict[verdict.size() - 1] != '\n') verdict += "\n";
            verdict += report.traceback;
        }
    }
    if (verdict.empty()) verdict = "(no output)";
    //   「判过吗」按那唯一一份状态到退出码的映射：跑完了且退出码是 0 才算判过。脚本自己崩了（rc=1）
    //   也是「跑了」，但**判定否** ⇒ 那一行是 [FAIL]；拒绝（rc=2）同样是 [FAIL]。
    const bool judged_yes = report.ran && report.exit_code == mmdm::exit_code_judged(true);
    return session_->note_console(fold_line(code), fold_line(verdict), judged_yes);
}

}  // namespace gui
}  // namespace mmdm
