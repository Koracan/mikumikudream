#include <windows.h>

#include <cstring>
#include <cwchar>
#include <string>

namespace {

const wchar_t *const kProduct = L"MikuMikuDream";
constexpr int kRefused = 2;

//   The window program is a console-subsystem image: started without this flag the system gives it a console of its
//   own, and a double-click then shows that window for as long as the program runs.
constexpr DWORD kChildFlags = CREATE_NO_WINDOW;

//   The name is the mmdm_gui target's own file name, handed down by the build: spelling a target name here again would be
//   a second source of one fact. Those bytes are ASCII, so widening them one by one is exact.
std::wstring window_program_name() {
    const char *name = MMDM_WINDOW_PROGRAM;
    return std::wstring(name, name + std::strlen(name));
}

std::wstring beside_this_program(const std::wstring &name) {
    std::wstring path(MAX_PATH, L'\0');
    for (;;) {
        const DWORD written = GetModuleFileNameW(nullptr, path.data(), static_cast<DWORD>(path.size()));
        if (written == 0)
            return {};
        if (written < path.size()) {
            path.resize(written);
            break;
        }
        path.resize(path.size() * 2);
    }
    const std::wstring::size_type slash = path.find_last_of(L"\\/");
    if (slash == std::wstring::npos)
        return {};
    path.resize(slash + 1);
    path.append(name);
    return path;
}

int refuse(const wchar_t *what, const std::wstring &where, DWORD error) {
    wchar_t message[1024];
    if (error != 0)
        std::swprintf(message, 1024, L"%s\n\n%s\n%s\n\nerror %lu", kProduct, what, where.c_str(), error);
    else
        std::swprintf(message, 1024, L"%s\n\n%s\n%s", kProduct, what, where.c_str());
    MessageBoxW(nullptr, message, kProduct, MB_ICONERROR | MB_OK);
    return kRefused;
}

}

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR words, int) {
    const std::wstring name = window_program_name();
    const std::wstring program = beside_this_program(name);
    if (program.empty())
        return refuse(L"the window program cannot be found next to this one", name, 0);

    std::wstring command(L"\"");
    command.append(program).append(L"\"");
    if (*words != L'\0')
        command.append(L" ").append(words);

    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION child{};
    if (!CreateProcessW(program.c_str(), command.data(), nullptr, nullptr, FALSE, kChildFlags, nullptr, nullptr,
                        &startup, &child))
        return refuse(L"the window program did not start", program, GetLastError());
    CloseHandle(child.hThread);
    CloseHandle(child.hProcess);
    return 0;
}
