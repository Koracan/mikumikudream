// 票 01 的判据器械：算子答案里那一格**数据**。
//
// 三个交付点各被**真的**驱动一次 ——
//   1. 注册表上那一份声明（Operator::answer_carries_data）：判据自己拥有三条器械算子，产品的注册表
//      里一条都没有，于是"声明带数据"与"不声明"两类的答案都真的被后端跑过；
//   2. 机器可读的出口：api_json_text() 逐算子那一格（文本原样打出来，判据按它逐名对账）；
//   3. Python 出口：真解释器跑一段脚本，读回来的那份 dict（data 是**解析好的对象**；没声明的算子
//      一格都不多；声明了却交不出"一份 JSON 对象"的那条走同一句具名拒绝）。
//
// 四类前端里**只有控制端口那一格今天驱动不了**：它要一个真窗口，而且那份注册表里得真的有声明者。
// 那一格的反向（产品算子一个都不带它 ⇒ 信封字段一个都不变）由 tests/test_92_control_port.py 的
// 信封字段表钉着，本 exe 不重复一份。
//
// 为什么不把这几个器械算子注册进产品注册表：票 01 是"先扩"——今天没有任何产品算子的答案该带数据，
// 而多注册一条会让四类前端的结论变（--api-json / --help / 包里那两份文档各多一行）。判据自己拥有
// 它们，代价只有这一个 exe（登记在 tests/run_all_graph.py 与 tests/test_85_link_determinism_flag.py）。
//
// 故意不用 assert：Release 构建把它优化掉（与 tests/test_32_invoke_identity.cpp 同一条理由）。
#include "cli/api_json.h"
#include "cli/embedded_python.h"
#include "operators/registry.h"
#include "registration/registration.h"

#include <cstdio>
#include <string>

namespace {

int checks = 0;
int failures = 0;

void check(bool ok, const std::string& what) {
    checks++;
    std::printf("[%s] %s\n", ok ? " ok " : "FAIL", what.c_str());
    if (!ok) failures++;
}

//   data 那一半的原样文本：带嵌套，于是"交出去的是解析好的对象"这件事在下标访问上真的被判到
//   （若交出去的是那段**文本**，脚本里 probe['data']['probe'] 会在那一样上抛 TypeError）。
const char kProbeData[] = "{\"probe\": \"answer_probe\", \"nested\": {\"n\": 7, \"flag\": true}}";

mmdm::Operator make_instrument(const char* name, bool declares, const std::string& data) {
    mmdm::Operator op{name, {mmdm::kWayExecute, /*writes_edit_data=*/false,
                             /*answer_carries_data=*/declares, mmdm::OperatorVisibility::Visible}};
    op.summary = "acceptance instrument (ticket 01): the answer's data half, driven by its own criterion";
    op.execute = [name, data](const mmdm::Params&) -> mmdm::OperatorResult {
        mmdm::OperatorResult result;
        result.log.push_back(mmdm::log_line(mmdm::LogLevel::Ok, std::string(name) + ": ran"));
        result.data_json = data;
        return result;
    };
    return op;
}

//   注册表上每一条的名字与它那一格声明。这是**声明那一侧**（机读出口报的必须是这一份，不是抄的）。
std::string declared_table() {
    std::string out;
    for (const std::string& name : mmdm::Registry::instance().names()) {
        const mmdm::Operator* op = mmdm::Registry::instance().find(name);
        if (op == nullptr) continue;
        if (!out.empty()) out += " ";
        out += name + "=" + (op->declaration.answer_carries_data ? "1" : "0");
    }
    return out;
}

bool has_line(const std::string& text, const std::string& wanted) {
    std::size_t at = 0;
    while (at <= text.size()) {
        std::size_t end = text.find('\n', at);
        if (end == std::string::npos) end = text.size();
        std::string line = text.substr(at, end - at);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line == wanted) return true;
        if (end == text.size()) break;
        at = end + 1;
    }
    return false;
}

//   Python 出口那一段脚本：索引、键集、两条反向（没声明 / 声明了但交不出"一份 JSON 对象"）都在里面。
const char kScript[] =
    "import mmdm\n"
    "probe = mmdm.execute_operator('answer_probe')\n"
    "print('KEYS', sorted(probe))\n"
    "print('DATA_TYPE', type(probe['data']).__name__)\n"
    "print('DATA_PROBE', probe['data']['probe'])\n"
    "print('DATA_N', probe['data']['nested']['n'])\n"
    "print('DATA_FLAG', probe['data']['nested']['flag'])\n"
    "print('PLAIN', sorted(mmdm.execute_operator('version')))\n"
    "print('UNDECLARED', sorted(mmdm.execute_operator('answer_probe_undeclared')))\n"
    "try:\n"
    "    mmdm.execute_operator('answer_probe_bad')\n"
    "    print('BAD', 'no refusal at all')\n"
    "except mmdm.ContextRefusedError as exc:\n"
    "    print('BAD', exc.exit_code)\n"
    "    print('WHY', str(exc))\n";

}  // namespace

int main() {
    //   产品的注册表先装好（与两个前端同一处），这个器械自己那三条排在它后面 —— 于是"另加一条会
    //   让谁变成什么样"判的是真的那一份注册表。
    mmdm::install_the_operators_or_stop();
    //   ---- 注册表上那一份声明 ----
    check(mmdm::add_operator(make_instrument("answer_probe", true, kProbeData)) &&
              mmdm::add_operator(make_instrument("answer_probe_bad", true, "not one JSON object at all")) &&
              mmdm::add_operator(make_instrument("answer_probe_undeclared", false, kProbeData)),
          "decl: this criterion's own three entries are in the registry now");
    const mmdm::Operator* declaring = mmdm::Registry::instance().find("answer_probe");
    const mmdm::Operator* plain = mmdm::Registry::instance().find("version");
    const mmdm::Operator* filled_but_silent = mmdm::Registry::instance().find("answer_probe_undeclared");
    check(declaring != nullptr && declaring->declaration.answer_carries_data,
          "decl: the entry whose answer carries data declares it on the operator itself");
    //   四样里这一格是**必填**（OperatorDeclaration 没有默认构造）：于是"填了数据却不声明"与"声明了
    //   不带数据"是两个说法 —— 这一条判的是后者（声明说不带，那一格就一格都不许交出去）。
    check(plain != nullptr && !plain->declaration.answer_carries_data &&
              filled_but_silent != nullptr && !filled_but_silent->declaration.answer_carries_data,
          "decl: an entry that does not declare the data half never hands it out");

    //   整份赋值：跑过一条把那一格填上的算子之后，再跑一条不带它的，那一格必须是**空的**
    //   ——没有"上一次的旧值"这条路（call_operator() 就是 out = op->execute(...)）。
    mmdm::OperatorResult carried;
    mmdm::call_operator("answer_probe", {}, carried);
    const bool had_the_data = carried.data_json == kProbeData;
    mmdm::call_operator("version", {}, carried);
    check(had_the_data && carried.data_json.empty(),
          "decl: a call assigns the whole result (another entry leaves no stale data half behind)");

    //   ---- 机器可读的出口：文本原样打出来（判据按它逐名对账），声明那一侧也打出来 ----
    check(!declared_table().empty(), "decl: every entry's answer carries data, read off the registry (" +
                                         declared_table() + ")");
    std::printf("%s\n", "----- api-json of this process -----");
    std::printf("%s", mmdm::api_json_text().c_str());
    std::printf("%s\n", "----- end of api-json -----");

    //   ---- Python 出口：真解释器，真 dict ----
    mmdm::ScriptInterpreter interpreter;
    const mmdm::ScriptReport report = interpreter.run(kScript);
    check(report.ready && report.ran && report.traceback.empty(),
          "decl: the embedded interpreter ran the probe script cleanly (" +
              (report.problem.empty() ? std::string("no problem") : report.problem) + ") " + report.traceback);
    const std::string& text = report.text;
    check(has_line(text, "KEYS ['data', 'log', 'ok', 'operator']"),
          "decl: the answer that declares the data half carries exactly one more cell than before");
    check(has_line(text, "DATA_TYPE dict") && has_line(text, "DATA_PROBE answer_probe") &&
              has_line(text, "DATA_N 7") && has_line(text, "DATA_FLAG True"),
          "decl: that cell is the parsed object itself (its cells are indexable, not a text to parse again)");
    check(has_line(text, "PLAIN ['log', 'ok', 'operator']"),
          "decl: an entry that declares nothing keeps today's cells exactly (no key, no empty value)");
    check(has_line(text, "UNDECLARED ['log', 'ok', 'operator']"),
          "decl: the declaration decides, not the slot (a filled slot is not handed out without it)");
    //   那一句拒绝住在**算子层那一处**（与缺窗口 / 缺会话那三句同一处），Python 出口只是照它交出去：
    //   所以这里比的是**逐字相等** —— 那句话挪窝不许改措辞，而两个出口里任何一处自己再写一份都要红
    //   （判据拿这一行当针去扫源码：这句话只写了一次）。
    const std::string shared_sentence = mmdm::not_one_json_object_refusal("answer_probe_bad");
    check(has_line(text, "BAD 2") && has_line(text, "WHY " + shared_sentence),
          "decl: a declared answer whose text is not one JSON object is the same named refusal"
          " (ContextRefusedError, exit_code 2), and it is that one sentence word for word");
    std::printf("SENTENCE %s\n", shared_sentence.c_str());

    std::printf("%d/%d 检查通过\n", checks - failures, checks);
    return failures == 0 ? 0 : 1;
}
