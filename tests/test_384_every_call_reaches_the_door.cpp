// 机读行：每一个测点一行，每行一件事实。判据只读这些行，不读 src/ 下的文本，也不读墙钟。
//
// 这一支器械在口上挂临时监听者（构造里来、析构里走），把一次调用说给它的那几件事与注册表里那一条算子的
// 实现真的跑过几次各报一格：两边对得上，才说明每一次调用都被观察到了。
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <cstdio>
#include <cstdlib>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

//  这一支器械自己那份会话：它只报一个世代号，口要把它原样抄进事件里那两格。
constexpr long long kGeneration = 7;

struct TheProbeSession final : mmdm::Session {
    long long session_generation() const override { return kGeneration; }

    //  口在这条会话上开合过几次撤销手势，以及它有没有在最外层作用域收尾时说过一句。
    long long gestures = 0;
    long long scopes_told = 0;

    void begin_an_edit_gesture(const std::string &) override { gestures++; }
    void end_an_edit_gesture() override {}
    void note_the_scope_closed(const mmdm::OperatorScopeReport &) override { scopes_told++; }
};

TheProbeSession &the_session() {
    static TheProbeSession session;
    return session;
}

//  这一段跑在哪一份绑定上：器械自己那一份，借出来的就是同一张借条。
struct TheProbeAccess final : mmdm::SessionAccess {
    mmdm::InteractionContext &borrow_interaction_context(const std::string &) override {
        static mmdm::InteractionContext ticket(the_session());
        return ticket;
    }
};

TheProbeAccess &the_access() {
    static TheProbeAccess probe;
    return probe;
}

//  注册表里那几条探针算子跑过几次：监听者收到的事件要与这个数对照。
long long g_runs = 0;

//  一个监听者看见的东西：判据要的那几格。
struct Seen {
    long long calls = 0;
    int deepest = 0;
    long long ran = 0;
    long long refused = 0;
    long long unknown = 0;
    long long scope_closed = 0;
    long long scope_calls = 0;
    int scope_deepest = 0;
    bool scope_wrote = false;
    bool scope_one_call = false;
    bool scope_writing_half = false;
    long long gestures = 0;
    long long scopes_told = 0;
    long long generation_before = 0;
    long long generation_after = 0;
    std::string status = "none";
    std::string refusal;
    bool refusal_agrees = false;
    bool first = true;
};

class Counting : public mmdm::OperatorCallListener {
  public:
    explicit Counting(Seen &seen) : seen_(seen) {
        if (!mmdm::OperatorDoor::instance().listen(*this)) {
            std::fprintf(stderr, "[FAIL] the door did not take a listener with no reason to be refused\n");
            std::exit(2);
        }
    }
    ~Counting() override { mmdm::OperatorDoor::instance().stop_listening(*this); }
    Counting(const Counting &) = delete;
    Counting &operator=(const Counting &) = delete;

    void note_the_call(const mmdm::OperatorCallEvent &the_call) override {
        seen_.calls++;
        if (the_call.depth > seen_.deepest)
            seen_.deepest = the_call.depth;
        if (the_call.status == mmdm::CallStatus::Ran)
            seen_.ran++;
        else if (the_call.status == mmdm::CallStatus::UnknownOperator)
            seen_.unknown++;
        else
            seen_.refused++;
        if (seen_.first) {
            seen_.generation_before = the_call.session_generation_before;
            seen_.first = false;
        }
        seen_.generation_after = the_call.session_generation_after;
        seen_.status = mmdm::call_status_name(the_call.status);
        seen_.refusal = the_call.answer.refusal;
    }

    void note_the_scope_closed(const mmdm::OperatorScopeReport &the_scope) override {
        seen_.scope_closed++;
        seen_.scope_calls = the_scope.calls;
        seen_.scope_deepest = the_scope.deepest;
        seen_.scope_wrote = the_scope.session_written;
        seen_.scope_one_call = the_scope.it_was_one_call;
        seen_.scope_writing_half = the_scope.a_writing_half_ran;
    }

  protected:
    Seen &seen_;
};

//  一个抛异常的监听者：口得把深度与"正在跑那一格"复原，再把异常放出来。
class Throwing final : public Counting {
  public:
    explicit Throwing(Seen &seen) : Counting(seen) {}

    void note_the_call(const mmdm::OperatorCallEvent &the_call) override {
        Counting::note_the_call(the_call);
        throw std::runtime_error("this listener refuses to keep quiet");
    }
};

//  一个在回调里再进口的监听者：那一次调用是被点名的拒绝，被叫的那条实现一次也不许跑。
class Reentering final : public Counting {
  public:
    explicit Reentering(Seen &seen) : Counting(seen) {}

    void note_the_call(const mmdm::OperatorCallEvent &the_call) override {
        Counting::note_the_call(the_call);
        mmdm::OperatorResult inner;
        std::string problem;
        mmdm::InteractionContext context(the_session());
        const mmdm::CallStatus status =
            mmdm::OperatorDoor::instance().call("door_probe_inner", {}, inner, context, &problem);
        refused_ =
            status != mmdm::CallStatus::Ran && inner.refused && !inner.refusal.empty() && problem == inner.refusal;
        refusal_ = inner.refusal;
    }

    bool refused() const { return refused_; }
    const std::string &refusal() const { return refusal_; }

  private:
    bool refused_ = false;
    std::string refusal_;
};

struct Answer {
    mmdm::CallStatus status = mmdm::CallStatus::Ran;
    mmdm::OperatorResult answer;
    std::string problem;
};

Answer call_the_door(const std::string &name, const mmdm::Params &params) {
    Answer out;
    mmdm::InteractionContext context(the_session());
    out.status = mmdm::OperatorDoor::instance().call(name, params, out.answer, context, &out.problem);
    return out;
}

struct Scene {
    std::string name;
    std::vector<Seen> seen;
    long long implementations = 0;
    int depth_after = 0;
    bool recovered = false;
    bool reentry_refused = false;
    long long gestures_before = 0;
    long long scopes_told_before = 0;
};

Scene begin_scene(const std::string &name, std::size_t listeners) {
    Scene scene;
    scene.name = name;
    scene.seen.resize(listeners);
    scene.gestures_before = the_session().gestures;
    scene.scopes_told_before = the_session().scopes_told;
    return scene;
}

void finish(Scene &scene, const Answer &call, long long runs_before) {
    scene.implementations = g_runs - runs_before;
    scene.depth_after = mmdm::OperatorDoor::instance().depth();
    for (Seen &seen : scene.seen) {
        seen.refusal_agrees = seen.refusal == call.answer.refusal;
        seen.gestures = the_session().gestures - scene.gestures_before;
        seen.scopes_told = the_session().scopes_told - scene.scopes_told_before;
    }
}

mmdm::Operator probe_once() {
    mmdm::Operator op{"door_probe_once", {mmdm::AnswerShape::None, mmdm::OperatorVisibility::Visible}};
    op.summary = "acceptance instrument: one implementation, counted";
    op.set_reads([](const mmdm::Params &, mmdm::ReadingContext &) -> mmdm::OperatorResult {
        g_runs++;
        mmdm::OperatorResult result;
        result.log.push_back(mmdm::log_line(mmdm::LogLevel::Ok, "door_probe_once: ran"));
        return result;
    });
    return op;
}

mmdm::Operator probe_inner() {
    mmdm::Operator op{"door_probe_inner", {mmdm::AnswerShape::None, mmdm::OperatorVisibility::Visible}};
    op.summary = "acceptance instrument: the operator an implementation calls through the door";
    op.set_reads([](const mmdm::Params &, mmdm::ReadingContext &) -> mmdm::OperatorResult {
        g_runs++;
        mmdm::OperatorResult result;
        result.log.push_back(mmdm::log_line(mmdm::LogLevel::Ok, "door_probe_inner: ran"));
        return result;
    });
    return op;
}

//  一条实现里再调算子：这是嵌套那一条路，深度要长一层。
mmdm::Operator probe_outer() {
    mmdm::Operator op{"door_probe_outer", {mmdm::AnswerShape::None, mmdm::OperatorVisibility::Visible}};
    op.summary = "acceptance instrument: an implementation that calls another operator through the door";
    op.set_does([](const mmdm::Params &, mmdm::InteractionContext &context) -> mmdm::OperatorResult {
        g_runs++;
        mmdm::OperatorResult result;
        for (int call = 0; call < 2; call++) {
            mmdm::OperatorResult inner;
            std::string problem;
            mmdm::OperatorDoor::instance().call("door_probe_inner", {}, inner, context, &problem);
            for (const std::string &line : inner.log)
                result.log.push_back(line);
        }
        return result;
    });
    return op;
}

//  一条改会话的算子：作用域收尾那一格要说出这一段里有人写过会话。
mmdm::Operator probe_written() {
    mmdm::Operator op{"door_probe_written", {mmdm::AnswerShape::None, mmdm::OperatorVisibility::Visible}};
    op.summary = "acceptance instrument: an answer that says this call wrote the session";
    op.set_does([](const mmdm::Params &, mmdm::InteractionContext &) -> mmdm::OperatorResult {
        g_runs++;
        mmdm::OperatorResult result;
        result.changed_edit_data = true;
        result.log.push_back(mmdm::log_line(mmdm::LogLevel::Ok, "door_probe_written: ran"));
        return result;
    });
    return op;
}

void install_the_probes() {
    const mmdm::Operator probes[] = {probe_once(), probe_inner(), probe_outer(), probe_written()};
    for (const mmdm::Operator &op : probes) {
        if (!mmdm::add_operator(op)) {
            std::fprintf(stderr, "[FAIL] the registry did not take %s\n", op.name.c_str());
            std::exit(2);
        }
    }
}

Scene plain_scene() {
    Scene scene = begin_scene("plain", 1);
    const long long before = g_runs;
    Counting listener(scene.seen[0]);
    const Answer call = call_the_door("door_probe_once", {});
    finish(scene, call, before);
    return scene;
}

Scene nested_scene() {
    Scene scene = begin_scene("nested", 1);
    const long long before = g_runs;
    Counting listener(scene.seen[0]);
    const Answer call = call_the_door("door_probe_outer", {});
    finish(scene, call, before);
    return scene;
}

Scene rejected_scene() {
    Scene scene = begin_scene("rejected", 1);
    const long long before = g_runs;
    Counting listener(scene.seen[0]);
    mmdm::Params params;
    params["nope"] = "1";
    const Answer call = call_the_door("door_probe_once", params);
    finish(scene, call, before);
    return scene;
}

Scene unknown_scene() {
    Scene scene = begin_scene("unknown", 1);
    const long long before = g_runs;
    Counting listener(scene.seen[0]);
    const Answer call = call_the_door("door_probe_no_such_name", {});
    finish(scene, call, before);
    return scene;
}

Scene two_listeners_scene() {
    Scene scene = begin_scene("two", 2);
    const long long before = g_runs;
    Counting first(scene.seen[0]);
    Counting second(scene.seen[1]);
    const Answer call = call_the_door("door_probe_once", {});
    finish(scene, call, before);
    return scene;
}

//  一段脚本：两条调用开在同一个最外层作用域里，那一段只收尾一次，里面那几条不算新的一段。
Scene script_scene() {
    Scene scene = begin_scene("script", 1);
    const long long before = g_runs;
    Counting listener(scene.seen[0]);
    Answer call;
    {
        const mmdm::OperatorDoor::ScriptScope the_scope(the_session(), the_access());
        call = call_the_door("door_probe_once", {});
        call = call_the_door("door_probe_written", {});
    }
    finish(scene, call, before);
    return scene;
}

Scene written_scene() {
    Scene scene = begin_scene("written", 1);
    const long long before = g_runs;
    Counting listener(scene.seen[0]);
    const Answer call = call_the_door("door_probe_written", {});
    finish(scene, call, before);
    return scene;
}

Scene throwing_scene() {
    Scene scene = begin_scene("throwing", 2);
    const long long before = g_runs;
    {
        Throwing throwing(scene.seen[0]);
        bool threw = false;
        try {
            call_the_door("door_probe_once", {});
        } catch (const std::runtime_error &) {
            threw = true;
        }
        //  异常一路到了这里，口里那一格必须已经是干净的：深度回到 0，下一个调用照常进行。
        scene.recovered = threw && mmdm::OperatorDoor::instance().depth() == 0;
    }
    {
        Counting listener(scene.seen[1]);
        const Answer call = call_the_door("door_probe_once", {});
        finish(scene, call, before);
        scene.recovered = scene.recovered && scene.seen[1].calls == 1 && scene.seen[1].deepest == 1;
    }
    scene.implementations = g_runs - before;
    scene.depth_after = mmdm::OperatorDoor::instance().depth();
    return scene;
}

Scene reentering_scene() {
    Scene scene = begin_scene("reentering", 1);
    const long long before = g_runs;
    Reentering listener(scene.seen[0]);
    const Answer call = call_the_door("door_probe_once", {});
    finish(scene, call, before);
    scene.reentry_refused = listener.refused() && listener.refusal().find("door_probe_inner") != std::string::npos;
    return scene;
}

void say(std::vector<std::string> &lines, const Scene &scene, int listener, const Seen &seen) {
    char buffer[1024];
    std::snprintf(buffer, sizeof(buffer),
                  "DOOR scene=%s listener=%d calls=%lld deepest=%d ran=%lld refused=%lld unknown=%lld"
                  " scope_closed=%lld scope_calls=%lld scope_wrote=%d scope_one_call=%d scope_writing_half=%d"
                  " implementations=%lld status=%s refusal_agrees=%d depth_after=%d recovered=%d reentry_refused=%d"
                  " generation_before=%lld generation_after=%lld gestures=%lld scopes_told=%lld cells=22",
                  scene.name.c_str(), listener, seen.calls, seen.deepest, seen.ran, seen.refused, seen.unknown,
                  seen.scope_closed, seen.scope_calls, seen.scope_wrote ? 1 : 0, seen.scope_one_call ? 1 : 0,
                  seen.scope_writing_half ? 1 : 0, scene.implementations, seen.status.c_str(),
                  seen.refusal_agrees ? 1 : 0, scene.depth_after, scene.recovered ? 1 : 0, scene.reentry_refused ? 1 : 0,
                  seen.generation_before, seen.generation_after, seen.gestures, seen.scopes_told);
    lines.push_back(buffer);
}

}

int main() {
    install_the_probes();
    std::vector<std::string> lines;
    const Scene plain = plain_scene();
    const Scene nested = nested_scene();
    const Scene rejected = rejected_scene();
    const Scene unknown = unknown_scene();
    const Scene two = two_listeners_scene();
    const Scene written = written_scene();
    const Scene script = script_scene();
    const Scene throwing = throwing_scene();
    const Scene reentering = reentering_scene();
    say(lines, plain, 1, plain.seen[0]);
    say(lines, nested, 1, nested.seen[0]);
    say(lines, rejected, 1, rejected.seen[0]);
    say(lines, unknown, 1, unknown.seen[0]);
    for (std::size_t listener = 0; listener < two.seen.size(); listener++)
        say(lines, two, static_cast<int>(listener) + 1, two.seen[listener]);
    say(lines, written, 1, written.seen[0]);
    say(lines, script, 1, script.seen[0]);
    for (std::size_t listener = 0; listener < throwing.seen.size(); listener++)
        say(lines, throwing, static_cast<int>(listener) + 1, throwing.seen[listener]);
    say(lines, reentering, 1, reentering.seen[0]);
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", lines.size());
    for (const std::string &line : lines)
        std::printf("%s\n", line.c_str());
    return 0;
}
