#pragma once

//   控制端口：GUI 一启动就在**回环地址**上开一个本机监听端口。一条连接发一个 NUL 字节分隔的
//   JSON 请求、收一个同样以 NUL 结尾的 JSON 响应，然后连接关掉。
//
//   四条纪律（这一族与别的前端不同的地方全在这里）：
//     ① 执行器**只有一份**：跑脚本走的是 cli/embedded_python.cpp 的 mmdm::ScriptInterpreter
//        （控制台、命令行脚本入口与端口共用它），端口**不**自己长第二条执行路径。
//     ② 算子**只有一份**：请求里的算子名与参数交给 operators/registry.cpp 的 call_operator()
//        —— 与命令行同一个函数、同一段点名文本、同一份参数表。
//     ③ **线那一侧住在自己的线程上**（监听 / accept / 收 / 请求队列 / 写），**执行与响应组装住在
//        窗口线程上**（每条响应都带活会话与活控件的读数，那些只能在窗口线程上取）。两条线程之间
//        **只传值**：端口线程把请求文本（或者一句线那一层已经判定好的具名拒绝）放进队列，窗口线程
//        把一条完整响应按序号交回去。socket 一律非阻塞，部分发送排队下一次轮询续写（**不许**在
//        非阻塞 socket 上用阻塞式 sendall：那会留下半截响应）。
//     ④ 有一类请求的答案**不依赖窗口线程**（控制类请求，kill 是第一条）：它们由**端口线程直接答**，
//        不排队、也不带任何会话读数 —— 窗口线程被一段不合作的脚本卡住时，它是唯一的出口。
//        这条分界线写成了声明表（control_port_control_requests / _absent_fields / _block_fields），
//        不靠约定：选错边的请求只在窗口卡住时才暴露。
//
//   排队语义（这一份写下来的就是判据要认的）：
//     · **一次一条**：窗口线程一次只从队列里取一条，跑完（含它内部泵起来的嵌套事件循环）才取下一
//       条；正在跑的那条没完时，队列里排着的一条都不动。
//     · **按到达顺序**：队列先进先出，到达顺序 = 端口线程读完那条请求的顺序。
//     · **忙 = 排队**（这是**既有判据的重锚**，不是新语义）：模态对话框挡着的时候，旧的做法是
//       **具名拒绝且不排队**，理由是"堆着的请求会在对话框关掉之后一起跑出来"。那条路子的代价是
//       调用方在对话框期间**完全没有出路**——它连自己在等都不知道；而"忙"本身不是拒绝的理由
//       （什么都没做才是）。现在改成排队：请求照样被接受、被读完、在队伍里看得见，模态关掉之后按
//       到达顺序跑。**新的失败模式**因此是"排队等很久"而不是"当场被拒"——判据看的是端口线程自己的
//       计数（响应里 queue 那一格），不是一句自报的散文；要让一条长活真的停下来，出口是**控制类**
//       请求（kill：它绕过队列，见下面那一节）。
//     · 线那一层自己判定的那几条（连接数超限 / 请求超限 / 客户端没把请求发完）不是"要执行的请求"：
//       它们**什么都不执行**，窗口线程一空下来就先答它们，不让它们排在要执行的请求后面（否则一条
//       长活会把一句早该发出的点名拒绝拖到发送超时之后）。
//
//   重入洞**按构造消失**：窗口线程手里**永远没有**连接对象——它只拿到请求文本、交回响应字节。于是
//   "端口请求触发的导出把事件循环泵起来，端口的定时器再次触发、那一帧里握着的连接已经被 accept /
//   清死连接换掉"这条链断了：嵌套事件循环里最多再进一次取件，它看得见"有一条正在跑"于是什么都不
//   做，而它碰不到 socket，也碰不到连接表。
//
//   端口号在**三处**报出（状态栏那一格、stdout 一行、便携数据目录里的那个文件），三处是**同一个
//   数字**：报出由本文件这一处生成（report_line() / write_port_file()），判据因此可以逐字比对。

#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class MainWindow;

// ---- 声明表（唯一的一份）：帮助渲染、协议拒绝与判据读的都是它 ----
//
//   请求里出现**不在这张表里**的字段一律**点名拒绝**（本仓既有不变量：拼错的名字不许被静默忽略）。
//   表与帮助里的那一段是同一份渲染，所以「帮助写了什么」与「协议收什么」不可能漂成两份。

struct ControlPortField {
    const char* name;
    bool required;    // 这一族请求里必填的那几格
    const char* meaning;
};

const std::vector<ControlPortField>& control_port_request_fields();
const std::vector<ControlPortField>& control_port_response_fields();
//   那条**按需**的只读 op（op=widgets）多出来的那一块：活控件读数（视口自己那份场景、
//   时间轴面板自己那一份，以及"那一处收尾被跑过几次"）。只有问它的那条请求的答案里有它 ——
//   别的答案里一格都不带（见 control_port_widget_fields()）。
const std::vector<ControlPortField>& control_port_widget_fields();

//   状态位：为将来的「延迟完成」留位。每个答案都在它那条请求跑完之后才组装，所以恒为 finished。
const std::vector<ControlPortField>& control_port_status_fields();
//   三条限额（请求大小上限 / 客户端超时 / 发送超时）：报出来就是为了**可判**。
const std::vector<ControlPortField>& control_port_limit_fields();

// ---- 控制类请求：答案**不依赖窗口线程**的那一类 ----
//
//   分界线只有一条：这一类的答案**不读会话、不读活控件**，所以它可以在**端口线程上直接答** ——
//   窗口线程被一条不合作的脚本卡住时，它是唯一还答得出来的东西。kill 是这一类里的第一条。
//   它们的响应只含 ok / exit_code / refusal / text / control 这类**自证**的东西，
//   会话读数（state / window / log / outputs / traceback）**一格都不带**：那几格在这条路上是
//   "没有"，而不是"上一次的旧值"—— 见下面 control_port_control_absent_fields()。
//
//   为什么要把这条分界线写成表、而不是靠约定：留给人直觉的话，下一条请求就会凭感觉选边，
//   而选错的那一边只在窗口卡住时才暴露。
struct ControlPortControlRequest {
    const char* op;        // 这一类里的一条请求（现在只有 kill）
    const char* takes;     // 它收哪几个请求字段（逗号分隔；空 = 一个都不收）
    const char* summary;   // 一句英文接口文本
    const char* why;       // 为什么它必须由端口线程直接答（为什么不能在窗口线程上排队）
};
const std::vector<ControlPortControlRequest>& control_port_control_requests();

//   控制类回答**不带**的那几格（会话读数，以及"窗口线程真的跑过东西"才有的那几格）。
//   判据按这张表比对响应里真的少了哪几格 ⇒「没有」是**声明出来的**，不是碰巧缺席。
const std::vector<ControlPortField>& control_port_control_absent_fields();

//   控制类回答**多出来**的那一块（control）：端口自己做了什么 —— 杀掉了哪一条、谁的、跑了
//   多久，以及清掉了几条排队的。它是自证的字据（端口自己的账），不是会话读数。
const std::vector<ControlPortField>& control_port_control_block_fields();

//   端口那三条事实的 id（无鉴权 / 只绑回环 / 不是安全边界）：这是端口**自己**的声明。
//   它们不再由 --help 渲染（控制端口不是 .exe 的调用面）：读那三句话的人看的是包里那份 README，
//   而那几句（两种语言各一句）住在 i18n/catalog.tsv 的 readme.control_port.note.<id> 里，
//   判据比的是**集合**（哪几个 id 在不在），不是措辞（tests/test_82 / test_93）。
struct ControlPortNotice {
    const char* id;
    const char* text;
};
const std::vector<ControlPortNotice>& control_port_notices();

const char* control_port_protocol();
const char* control_port_preference_file_name();   // 相对便携数据根（偏好开关那份）
const char* control_port_published_file_name();    // 相对便携数据根（报出端口号那份）
const char* control_port_loopback_address();

std::size_t control_port_max_request_bytes();
int control_port_client_timeout_ms();
int control_port_send_timeout_ms();
int control_port_poll_interval_ms();

std::string control_port_limits_json();   // 那三条，JSON 形态（端口文件与 status 响应都写它）
std::string control_port_limits_text();   // 那三条，key=value 形态（stdout 那一行）

// ---- 命令行上的那一个偏好开关（全局 flag，不是入口参数） ----
//
//   --port <n>   这一跑要监听哪个端口（0 = 让系统挑一个空闲的）；--no-port 这一跑不开端口。
//   两者都是**全局 flag**：只有「不带参数 = 开窗口」那条路收它们（入口的参数表里没有它们 ⇒
//   别的入口给了它们就是一条点名拒绝）。

struct ControlPortRequest {
    bool no_port = false;
    bool port_given = false;
    int port = 0;            // 0..65535
};

struct ControlPortRequestParse {
    ControlPortRequest request;
    bool refused = false;
    int exit_code = 0;
    std::string message;     // 拒绝那一句（逐字；进 stderr）
};

ControlPortRequestParse parse_control_port_request(const std::vector<std::string>& args);

// ---- 起停 ----

// ---- 开不开、开在几号：这是一个**先于窗口**的决定 ----
//
//   偏好开关 = <便携数据根>/<preference file> 里一行 on / off。文件不在 = 默认开（新装默认开）；
//   认不出的取值 = 具名拒绝（**不**静默按默认判）⇒ 什么都不做：不开窗口、不开端口、不写文件
//   （与 $MMDM_DATA_MODE 认不出时同一条纪律）。

struct ControlPortPlan {
    bool enabled = true;
    int port = 0;             // 0 = 让系统挑一个空闲的
    std::string source;       // "command-line" / "preference" / "default"
    std::string reason;       // 为什么是这个 source（人话，进 stdout 那一行）
    bool refused = false;
    int exit_code = 0;
    std::string message;
};
ControlPortPlan plan_control_port(const ControlPortRequest& request);

struct ControlPortStart {
    bool listening = false;
    //   refused = 这个端口**开不起来**（那个端口号被占了 / socket 拒绝监听）⇒ 具名拒绝：
    //   窗口不跑、端口文件不写，进程按 rc=2 退出。
    bool refused = false;
    int exit_code = 0;
    std::string message;
    std::string address;
    int port = 0;
    std::string file;        // 端口文件落在哪（空 = 没写）
    std::string source;       // "command-line" / "preference" / "default"
    std::string reason;       // 为什么是这个 source（人话，进 stdout 那一行）
    std::string report_line;  // stdout 那一行（三处报出之一）
};

//   偏好开关读了什么（plan_control_port 问它）：<便携数据根>/<preference file> 里一行 on / off。
struct ControlPortPreference {
    bool enabled = true;
    bool refused = false;
    std::string message;
    std::string source;       // "default" / "preference"
    std::string reason;
};
ControlPortPreference read_control_port_preference();

class ControlPort {
public:
    ControlPort();
    ~ControlPort();
    ControlPort(const ControlPort&) = delete;
    ControlPort& operator=(const ControlPort&) = delete;

    ControlPortStart start(MainWindow& window, const ControlPortPlan& plan);
    void stop();

    bool listening() const;
    int port() const;
    std::string address() const;
    std::string file() const;
    std::string source() const;
    //   窗口线程取件流水的次数：闲时它必须**继续走**（窗口的事件循环没有被端口吃掉）。
    long long polls() const;
    long long served() const;     // 窗口线程组装过答案的请求数
    long long dropped() const;    // 因为超限 / 超时 / 连接已经不在而**没有执行**（或写不出去）的连接数
    //   此刻有没有模态对话框挡着：窗口线程每轮从**活控件树**上重算一次写进这个原子标志，
    //   端口线程读它（"这一条到的时候模态挡着吗"）—— 于是没有任何线程跨线程读控件。
    bool modal_up() const;
    //   端口线程自己的 tick 计数（响应里 queue 那一格报的那个）：它只属于线那一侧，所以
    //   "窗口线程被一条长活占住时端口还在不在动"这件事看它，不看窗口线程那个计数。
    long long wire_polls() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace gui
}  // namespace mmdm
