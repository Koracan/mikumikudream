#include "core/child_process.h"

#include "core/text_builder.h"

#include <chrono>
#include <cstdio>
#include <thread>

#ifdef _WIN32
#include <cwchar>
#include <windows.h>
#else
#include <cerrno>
#include <fcntl.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

namespace mmdm {
namespace {

#ifdef _WIN32

std::wstring widen(const std::string &text) {
    if (text.empty())
        return std::wstring();
    const int wide_len = MultiByteToWideChar(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()), nullptr, 0);
    if (wide_len <= 0)
        return std::wstring();
    std::wstring wide(static_cast<std::size_t>(wide_len), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()), wide.data(), wide_len);
    return wide;
}

//   一条参数的命令行拼法就是 CRT 自己那一套：带空格、带引号、结尾是反斜杠的参数都必须原样到达子进程。
std::wstring quoted(const std::wstring &token) {
    if (!token.empty() && token.find_first_of(L" \t\"") == std::wstring::npos)
        return token;
    std::wstring out(1, L'"');
    std::size_t at = 0;
    while (at < token.size()) {
        std::size_t backslashes = 0;
        while (at < token.size() && token[at] == L'\\') {
            ++backslashes;
            ++at;
        }
        if (at == token.size()) {
            out.append(backslashes * 2, L'\\');
            break;
        }
        if (token[at] == L'"')
            out.append(backslashes * 2 + 1, L'\\');
        else
            out.append(backslashes, L'\\');
        out.push_back(token[at]);
        ++at;
    }
    out.push_back(L'"');
    return out;
}

std::wstring command_line_of(const std::string &program, const std::vector<std::string> &args) {
    std::wstring line = quoted(widen(program));
    for (const std::string &arg : args) {
        line.push_back(L' ');
        line.append(quoted(widen(arg)));
    }
    return line;
}

//   This process's environment with the handovers written over it: the child is started with this block, so nothing
//   here changes what this process itself holds.
std::vector<wchar_t> environment_block(const std::vector<ChildEnvironment> &handovers) {
    std::vector<std::wstring> entries;
    if (LPWCH block = ::GetEnvironmentStringsW()) {
        for (const wchar_t *at = block; *at != L'\0'; at += std::wcslen(at) + 1)
            entries.emplace_back(at);
        ::FreeEnvironmentStringsW(block);
    }
    for (const ChildEnvironment &handed : handovers) {
        const std::wstring name = widen(handed.name);
        std::wstring entry = name;
        entry.push_back(L'=');
        entry.append(widen(handed.value));
        bool replaced = false;
        for (std::wstring &existing : entries) {
            if (existing.size() > name.size() && existing[name.size()] == L'=' &&
                ::_wcsnicmp(existing.c_str(), name.c_str(), name.size()) == 0) {
                existing = entry;
                replaced = true;
                break;
            }
        }
        if (!replaced)
            entries.push_back(entry);
    }
    std::vector<wchar_t> block;
    for (const std::wstring &entry : entries) {
        block.insert(block.end(), entry.begin(), entry.end());
        block.push_back(L'\0');
    }
    block.push_back(L'\0');
    return block;
}

void take_what_is_there(HANDLE pipe, std::string *out, bool echo) {
    for (;;) {
        DWORD available = 0;
        if (::PeekNamedPipe(pipe, nullptr, 0, nullptr, &available, nullptr) == 0 || available == 0)
            return;
        char buffer[8192];
        DWORD got = 0;
        if (::ReadFile(pipe, buffer, sizeof buffer, &got, nullptr) == 0 || got == 0)
            return;
        out->append(buffer, static_cast<std::size_t>(got));
        if (echo) {
            std::fwrite(buffer, 1, static_cast<std::size_t>(got), stderr);
            std::fflush(stderr);
        }
    }
}

#else
}

#endif

}

ChildRun run_child(const std::string &program, const std::vector<std::string> &args,
                   const std::vector<ChildEnvironment> &handovers, bool echo) {
    ChildRun run;
    if (program.empty()) {
        run.problem = "no program was named";
        return run;
    }
#ifdef _WIN32
    SECURITY_ATTRIBUTES inheritable{};
    inheritable.nLength = sizeof(inheritable);
    inheritable.bInheritHandle = TRUE;
    HANDLE read_end = nullptr;
    HANDLE write_end = nullptr;
    if (::CreatePipe(&read_end, &write_end, &inheritable, 0) == 0) {
        run.problem = TextBuilder()
                          .literal("the pipe the child's output comes back on could not be created (Win32 error ")
                          .integer(static_cast<long long>(::GetLastError()))
                          .literal(")")
                          .take();
        return run;
    }
    ::SetHandleInformation(read_end, HANDLE_FLAG_INHERIT, 0);
    HANDLE nothing = ::CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                   &inheritable, OPEN_EXISTING, 0, nullptr);
    if (nothing == INVALID_HANDLE_VALUE) {
        const DWORD why = ::GetLastError();
        ::CloseHandle(read_end);
        ::CloseHandle(write_end);
        run.problem = TextBuilder()
                          .literal("the null device could not be opened for the child's own streams (Win32 error ")
                          .integer(static_cast<long long>(why))
                          .literal(")")
                          .take();
        return run;
    }
    //   The child inherits exactly two handles: the one its two output streams share and the one its input reads.
    HANDLE inherited[2] = {write_end, nothing};
    SIZE_T attribute_size = 0;
    ::InitializeProcThreadAttributeList(nullptr, 1, 0, &attribute_size);
    std::vector<char> attribute_buffer(attribute_size);
    STARTUPINFOEXW startup{};
    startup.StartupInfo.cb = sizeof(startup);
    startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    startup.StartupInfo.hStdInput = nothing;
    startup.StartupInfo.hStdOutput = write_end;
    startup.StartupInfo.hStdError = write_end;
    startup.lpAttributeList = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(attribute_buffer.data());
    const BOOL list_ready = ::InitializeProcThreadAttributeList(startup.lpAttributeList, 1, 0, &attribute_size) &&
                            ::UpdateProcThreadAttribute(startup.lpAttributeList, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                                        inherited, sizeof(inherited), nullptr, nullptr);
    //   No lpApplicationName: the name is searched for on PATH exactly as a shell would, and the quoting above is
    //   what keeps a path with a space in it one token.
    std::wstring line = command_line_of(program, args);
    std::vector<wchar_t> environment = environment_block(handovers);
    PROCESS_INFORMATION child{};
    const BOOL started = list_ready && ::CreateProcessW(nullptr, line.data(), nullptr, nullptr, TRUE,
                                                        EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT,
                                                        environment.data(), nullptr, &startup.StartupInfo, &child);
    const DWORD why = ::GetLastError();
    if (list_ready)
        ::DeleteProcThreadAttributeList(startup.lpAttributeList);
    ::CloseHandle(write_end);
    ::CloseHandle(nothing);
    if (!started) {
        ::CloseHandle(read_end);
        run.problem = TextBuilder()
                          .literal("the child process could not be started (Win32 error ")
                          .integer(static_cast<long long>(why))
                          .literal(")")
                          .take();
        return run;
    }
    ::CloseHandle(child.hThread);
    for (;;) {
        take_what_is_there(read_end, &run.output, echo);
        if (::WaitForSingleObject(child.hProcess, 0) == WAIT_OBJECT_0) {
            take_what_is_there(read_end, &run.output, echo);
            break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    DWORD code = 1;
    ::GetExitCodeProcess(child.hProcess, &code);
    ::CloseHandle(child.hProcess);
    ::CloseHandle(read_end);
    run.started = true;
    run.exit_code = static_cast<int>(code);
#else
    int pipe_ends[2] = {-1, -1};
    if (::pipe(pipe_ends) != 0) {
        const int why = errno;
        run.problem = TextBuilder()
                          .literal("the pipe the child's output comes back on could not be created (errno ")
                          .integer(why)
                          .literal(")")
                          .take();
        return run;
    }
    std::vector<char *> words;
    words.push_back(const_cast<char *>(program.c_str()));
    for (const std::string &arg : args)
        words.push_back(const_cast<char *>(arg.c_str()));
    words.push_back(nullptr);
    std::fflush(nullptr);
    const pid_t child = ::fork();
    if (child == 0) {
        ::dup2(pipe_ends[1], STDOUT_FILENO);
        ::dup2(pipe_ends[1], STDERR_FILENO);
        const int nothing = ::open("/dev/null", O_RDONLY);
        if (nothing >= 0) {
            ::dup2(nothing, STDIN_FILENO);
            ::close(nothing);
        }
        ::close(pipe_ends[0]);
        if (pipe_ends[1] > STDERR_FILENO)
            ::close(pipe_ends[1]);
        for (const ChildEnvironment &handed : handovers)
            ::setenv(handed.name.c_str(), handed.value.c_str(), 1);
        ::execvp(program.c_str(), words.data());
        ::_exit(127);
    }
    if (child < 0) {
        const int why = errno;
        ::close(pipe_ends[0]);
        ::close(pipe_ends[1]);
        run.problem =
            TextBuilder().literal("the child process could not be started (errno ").integer(why).literal(")").take();
        return run;
    }
    ::close(pipe_ends[1]);
    for (;;) {
        char buffer[8192];
        const ssize_t got = ::read(pipe_ends[0], buffer, sizeof buffer);
        if (got < 0 && errno == EINTR)
            continue;
        if (got <= 0)
            break;
        run.output.append(buffer, static_cast<std::size_t>(got));
        if (echo) {
            std::fwrite(buffer, 1, static_cast<std::size_t>(got), stderr);
            std::fflush(stderr);
        }
    }
    ::close(pipe_ends[0]);
    int status = 0;
    pid_t reaped = 0;
    do {
        reaped = ::waitpid(child, &status, 0);
    } while (reaped < 0 && errno == EINTR);
    run.started = true;
    run.exit_code = reaped == child && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
#endif
    return run;
}

}
