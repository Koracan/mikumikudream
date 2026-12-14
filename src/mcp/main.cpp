#include "core/app_paths.h"
#include "core/json_writer.h"
#include "core/path_text.h"
#include "core/text_builder.h"
#include "io/json_reader.h"
#include "runtime/data_dirs.h"

#include <cerrno>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <string_view>
#include <system_error>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#include <csignal>
#include <netdb.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>
#endif

namespace mmdm {
namespace {

using json::Value;

constexpr int kExitOk = 0;
constexpr int kExitFailed = 1;
constexpr int kExitRefused = 2;

const char kProgram[] = "mmdm-mcp";
const char kPortFileName[] = "control-port.json";
const char kLoopback[] = "127.0.0.1";
const char kDefaultShotPath[] = "mmdm-shot.png";
const char kJsonFlag[] = "--json";
const char kRequestRunScript[] = "run_script";
const char kRequestKill[] = "kill";
const char kStatusOk[] = "ok";
const char kStatusError[] = "error";
const char kRunUsage[] = "run takes one script: a script file, or '-' for the script on stdin"
                         " (mmdm-mcp run <script.py|-> [-- args...])";
constexpr unsigned char kPngSignature[8] = {0x89u, 'P', 'N', 'G', '\r', '\n', 0x1Au, '\n'};

bool g_pipe_broken = false;

bool write_bytes(std::FILE *stream, std::string_view bytes) {
    if (!bytes.empty()) {
        const std::size_t written = std::fwrite(bytes.data(), 1, bytes.size(), stream);
        if (written != bytes.size()) {
            g_pipe_broken = true;
            return false;
        }
    }
    if (std::fflush(stream) != 0) {
        g_pipe_broken = true;
        return false;
    }
    return true;
}

void write_error(const std::string &text) { (void)write_bytes(stderr, text + "\n"); }

std::string join_strings(const std::vector<std::string> &items, std::string_view separator) {
    TextBuilder out;
    for (std::size_t i = 0; i < items.size(); ++i) {
        if (i != 0)
            out.literal(separator);
        out.literal(items[i]);
    }
    return out.take();
}

int refuse(const std::string &problem, const std::vector<std::string> &tried = {},
           const std::vector<std::string> &notes = {}) {
    TextBuilder text;
    text.literal("[FAIL] ").literal(kProgram).literal(": refusing: ").literal(problem);
    if (!tried.empty())
        text.literal(" (tried: ").literal(join_strings(tried, ", ")).literal(")");
    text.literal("; nothing was done");
    write_error(text.take());
    for (const std::string &note : notes)
        write_error("        " + note);
    return kExitRefused;
}

bool ascii_space(unsigned char one) {
    return one == ' ' || one == '\t' || one == '\n' || one == '\r' || one == '\v' || one == '\f';
}

std::string ltrim_ws(std::string_view text) {
    std::size_t at = 0;
    while (at < text.size() && ascii_space(static_cast<unsigned char>(text[at])))
        ++at;
    return std::string(text.substr(at));
}

std::string trim_ws(std::string_view text) {
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && ascii_space(static_cast<unsigned char>(text[begin])))
        ++begin;
    while (end > begin && ascii_space(static_cast<unsigned char>(text[end - 1])))
        --end;
    return std::string(text.substr(begin, end - begin));
}

std::string python_repr_string(const std::string &value) {
    const bool has_single = value.find('\'') != std::string::npos;
    const bool has_double = value.find('"') != std::string::npos;
    const char quote = (has_single && !has_double) ? '"' : '\'';
    TextBuilder out;
    out.push(quote);
    static const char kHex[] = "0123456789abcdef";
    for (const unsigned char one : value) {
        if (one == '\\') {
            out.literal("\\\\");
        } else if (one == static_cast<unsigned char>(quote)) {
            out.push('\\');
            out.push(quote);
        } else if (one == '\n') {
            out.literal("\\n");
        } else if (one == '\r') {
            out.literal("\\r");
        } else if (one == '\t') {
            out.literal("\\t");
        } else if (one < 0x20 || one == 0x7F) {
            out.literal("\\x");
            out.push(kHex[(one >> 4) & 0xF]);
            out.push(kHex[one & 0xF]);
        } else {
            out.push(static_cast<char>(one));
        }
    }
    out.push(quote);
    return out.take();
}

std::string python_repr_value(const Value &value);

std::string python_str_value(const Value &value) {
    if (value.is_string())
        return value.text;
    return python_repr_value(value);
}

std::string python_repr_value(const Value &value) {
    switch (value.kind) {
    case Value::Kind::Null:
        return "None";
    case Value::Kind::Bool:
        return value.boolean ? "True" : "False";
    case Value::Kind::Number:
        return value.integral ? json::integer(value.integer) : json::number(value.number);
    case Value::Kind::String:
        return python_repr_string(value.text);
    case Value::Kind::Array: {
        TextBuilder out;
        out.push('[');
        for (std::size_t i = 0; i < value.array.size(); ++i) {
            if (i != 0)
                out.literal(", ");
            out.literal(python_repr_value(value.array[i]));
        }
        out.push(']');
        return out.take();
    }
    case Value::Kind::Object: {
        TextBuilder out;
        out.push('{');
        for (std::size_t i = 0; i < value.object.size(); ++i) {
            if (i != 0)
                out.literal(", ");
            out.literal(python_repr_string(value.object[i].first));
            out.literal(": ");
            out.literal(python_repr_value(value.object[i].second));
        }
        out.push('}');
        return out.take();
    }
    }
    return std::string();
}

bool truthy_value(const Value &value) {
    switch (value.kind) {
    case Value::Kind::Null:
        return false;
    case Value::Kind::Bool:
        return value.boolean;
    case Value::Kind::Number:
        return value.integral ? value.integer != 0 : value.number != 0.0;
    case Value::Kind::String:
        return !value.text.empty();
    case Value::Kind::Array:
        return !value.array.empty();
    case Value::Kind::Object:
        return !value.object.empty();
    }
    return false;
}

std::string usage_text() {
    return std::string("mmdm-mcp: drive the session that is open right now.\n"
                       "\n"
                       "It is a client of the control port; it is not an MCP client and not an MCP server.\n"
                       "\n"
                       "usage:\n"
                       "  mmdm-mcp run <script.py|-> [-- args...] [--json]\n"
                       "                             run one script on the live session: a file, or '-' for the\n"
                       "                             script on stdin. A script's own arguments go after '--' and\n"
                       "                             arrive as sys.argv. stdout is what the run printed and then its\n"
                       "                             result as one JSON line; stderr is what the run wrote to stderr.\n"
                       "                             A failed run leaves that one message line on stderr and exits 1\n"
                       "  mmdm-mcp shot [path] [--json]\n"
                       "                             write the window into a PNG (default mmdm-shot.png, an older\n"
                       "                             file there is deleted first), check the first bytes of the\n"
                       "                             picture yourself, and print the path the host wrote\n"
                       "  mmdm-mcp kill [--json]     kill the request that is running on the host's thread now and\n"
                       "                             clear the queue behind it; takes no argument\n"
                       "\n"
                       "With --json the whole answer is written to stdout instead (status, result, stdout, stderr,\n"
                       "message), so a caller can read status itself instead of the exit code.\n"
                       "\n"
                       "Nothing has to be configured: this program finds the package it lives in and resolves the\n"
                       "same data root the program beside it uses ($MMDM_DATA_DIR is honoured).\n"
                       "\n"
                       "Exit codes: 0 the answer was ok / 1 the answer was an error, or the shot did not land /\n"
                       "2 this program refused to send anything (no port file, an argument it cannot take, an\n"
                       "answer it cannot read, a verb it does not have).\n"
                       "The verbs are: kill, run, shot.\n");
}

int print_usage() {
    (void)write_bytes(stdout, usage_text());
    return kExitOk;
}

std::string os_error_text(int code, const std::string &path) {
    TextBuilder out;
    out.literal("[Errno ")
        .integer(code)
        .literal("] ")
        .literal(std::strerror(code))
        .literal(": ")
        .literal(python_repr_string(path));
    return out.take();
}

std::string filesystem_error_text(const std::error_code &ec, const std::string &path) {
    TextBuilder out;
    out.literal(ec.message()).literal(": ").literal(python_repr_string(path));
    return out.take();
}

bool file_is_regular(const std::string &path) {
    std::error_code ec;
    return std::filesystem::is_regular_file(from_utf8(path), ec) && !ec;
}

bool read_bytes_from_file(const std::string &path, std::string *out, std::string *error) {
    std::ifstream input(from_utf8(path), std::ios::binary);
    if (!input) {
        *error = os_error_text(errno, path);
        return false;
    }
    out->clear();
    char buffer[65536];
    while (input) {
        input.read(buffer, sizeof buffer);
        const std::streamsize got = input.gcount();
        if (got > 0)
            out->append(buffer, static_cast<std::size_t>(got));
    }
    if (input.bad()) {
        *error = os_error_text(errno, path);
        return false;
    }
    return true;
}

bool read_stdin_bytes(std::string *out, std::string *error) {
    out->clear();
    char buffer[65536];
    for (;;) {
        const std::size_t got = std::fread(buffer, 1, sizeof buffer, stdin);
        if (got > 0)
            out->append(buffer, got);
        if (got < sizeof buffer) {
            if (std::ferror(stdin)) {
                *error = os_error_text(errno, "<stdin>");
                return false;
            }
            break;
        }
    }
    return true;
}

bool read_first_bytes(const std::string &path, std::string *out, std::string *error) {
    std::ifstream input(from_utf8(path), std::ios::binary);
    if (!input) {
        *error = os_error_text(errno, path);
        return false;
    }
    char buffer[16];
    input.read(buffer, sizeof buffer);
    const std::streamsize got = input.gcount();
    if (input.bad()) {
        *error = os_error_text(errno, path);
        return false;
    }
    out->assign(buffer, static_cast<std::size_t>(got));
    return true;
}

std::string parent_directory(const std::string &path) {
    if (path.empty())
        return std::string();
    std::size_t end = path.size();
    while (end > 1 && (path[end - 1] == '/' || path[end - 1] == '\\'))
        --end;
    const std::string trimmed = path.substr(0, end);
    const std::size_t slash = trimmed.find_last_of("/\\");
    if (slash == std::string::npos)
        return std::string();
    if (slash == 0)
        return trimmed.substr(0, 1);
#ifdef _WIN32
    if (slash == 2 && trimmed[1] == ':')
        return trimmed.substr(0, 3);
#endif
    return trimmed.substr(0, slash);
}

std::string package_root() { return parent_directory(executable_dir()); }

std::string join_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    const char last = dir.back();
    if (last == '/' || last == '\\')
        return dir + name;
    return dir + "/" + name;
}

std::string absolute_path(const std::string &path) {
    std::error_code ec;
    std::filesystem::path absolute = std::filesystem::absolute(from_utf8(path), ec);
    if (ec)
        return path;
    absolute = absolute.lexically_normal();
    std::string text = to_utf8(absolute);
    while (text.size() > 1 && (text.back() == '/' || text.back() == '\\')) {
#ifdef _WIN32
        if (text.size() == 3 && text[1] == ':')
            break;
#endif
        text.pop_back();
    }
    return text;
}

int config_dir(const std::string &root, std::string *config) {
    const DataDirs dirs = resolve_data_dirs_beside(root);
    if (!dirs.error.empty()) {
        TextBuilder why;
        why.literal("the data root this package uses cannot be resolved (").literal(dirs.error).literal(")");
        return refuse(why.take(), {root});
    }
    for (const DataSubdir &entry : dirs.subdirs) {
        if (entry.name == "config") {
            *config = entry.path;
            return 0;
        }
    }
    return refuse("this package has no config directory under its data root", {root});
}

bool parse_json_text(const std::string &text, Value *out, std::string *error) {
    if (!json::text_is_utf8(text)) {
        *error = "the bytes are not UTF-8";
        return false;
    }
    return json::parse(text, out, error);
}

int read_port_file(const std::string &path, Value *entry) {
    if (!file_is_regular(path))
        return refuse("no live host is publishing a control port", {path});
    std::string body;
    std::string error;
    if (!read_bytes_from_file(path, &body, &error)) {
        TextBuilder why;
        why.literal("that port file cannot be read as one JSON object (").literal(error).literal(")");
        return refuse(why.take(), {path});
    }
    Value value;
    std::string parse_error;
    if (!parse_json_text(body, &value, &parse_error)) {
        TextBuilder why;
        why.literal("that port file cannot be read as one JSON object (").literal(parse_error).literal(")");
        return refuse(why.take(), {path});
    }
    if (!value.is_object())
        return refuse("that port file is not one JSON object", {path});
    *entry = std::move(value);
    return 0;
}

int port_number(const Value &entry, const std::string &path, int *port) {
    const Value *number = entry.find("port");
    if (number == nullptr || !number->is_number() || !number->integral || number->integer <= 0 ||
        number->integer > 65535)
        return refuse("that port file does not name a port number", {path});
    *port = static_cast<int>(number->integer);
    return 0;
}

#ifdef _WIN32
using NativeSocket = SOCKET;
constexpr NativeSocket kNoSocket = INVALID_SOCKET;
#else
using NativeSocket = int;
constexpr NativeSocket kNoSocket = -1;
#endif

void close_socket(NativeSocket sock) {
#ifdef _WIN32
    (void)::closesocket(sock);
#else
    (void)::close(sock);
#endif
}

int last_socket_error() {
#ifdef _WIN32
    return ::WSAGetLastError();
#else
    return errno;
#endif
}

std::string socket_error_text(int code) {
#ifdef _WIN32
    TextBuilder out;
    out.literal("WinSock error ").integer(code);
    return out.take();
#else
    TextBuilder out;
    out.literal("[Errno ").integer(code).literal("] ").literal(std::strerror(code));
    return out.take();
#endif
}

bool ensure_socket_library(std::string *error) {
#ifdef _WIN32
    static bool started = false;
    static int startup = 0;
    if (!started) {
        WSADATA data{};
        startup = ::WSAStartup(MAKEWORD(2, 2), &data);
        started = true;
    }
    if (startup != 0) {
        *error = "the socket library did not start (WSAStartup failed)";
        return false;
    }
#else
    (void)error;
#endif
    return true;
}

std::string address_lookup_error(int code) {
#ifdef _WIN32
    TextBuilder out;
    out.literal("getaddrinfo error ").integer(code);
    return out.take();
#else
    return std::string(::gai_strerror(code));
#endif
}

bool connect_socket(const std::string &address, int port, NativeSocket *out, std::string *error) {
    if (!ensure_socket_library(error))
        return false;
    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_protocol = IPPROTO_TCP;
    TextBuilder service_text;
    service_text.integer(port);
    const std::string service = service_text.take();
    addrinfo *found = nullptr;
    const int looked_up = ::getaddrinfo(address.c_str(), service.c_str(), &hints, &found);
    if (looked_up != 0) {
        TextBuilder why;
        why.literal("cannot resolve ")
            .literal(address)
            .literal(" (")
            .literal(address_lookup_error(looked_up))
            .literal(")");
        *error = why.take();
        return false;
    }
    std::string last_error = "no address to try";
    for (addrinfo *one = found; one != nullptr; one = one->ai_next) {
        const NativeSocket sock = ::socket(one->ai_family, one->ai_socktype, one->ai_protocol);
        if (sock == kNoSocket) {
            last_error = socket_error_text(last_socket_error());
            continue;
        }
#ifdef _WIN32
        const int connected = ::connect(sock, one->ai_addr, static_cast<int>(one->ai_addrlen));
#else
        const int connected = ::connect(sock, one->ai_addr, one->ai_addrlen);
#endif
        if (connected == 0) {
            ::freeaddrinfo(found);
            *out = sock;
            return true;
        }
        last_error = socket_error_text(last_socket_error());
        close_socket(sock);
    }
    ::freeaddrinfo(found);
    *error = last_error;
    return false;
}

bool send_all(NativeSocket sock, const std::string &payload, std::string *error) {
    std::size_t sent = 0;
    while (sent < payload.size()) {
#ifdef _WIN32
        const int wrote = ::send(sock, payload.data() + sent, static_cast<int>(payload.size() - sent), 0);
#else
        const ssize_t wrote = ::send(sock, payload.data() + sent, payload.size() - sent, MSG_NOSIGNAL);
#endif
        if (wrote <= 0) {
            *error = socket_error_text(last_socket_error());
            return false;
        }
        sent += static_cast<std::size_t>(wrote);
    }
    return true;
}

int exchange(const std::string &address, int port, const std::string &payload, const std::string &path,
             const std::vector<std::string> &notes, std::string *response) {
    NativeSocket sock = kNoSocket;
    std::string error;
    if (!connect_socket(address, port, &sock, &error)) {
        TextBuilder why;
        why.literal("the control port at ")
            .literal(address)
            .push(':')
            .integer(port)
            .literal(" did not take this connection (")
            .literal(error)
            .literal("): either no live host is publishing it (that file may be left over from a host that is "
                     "gone), or the port cannot take this connection right now (its listen queue is full, or it "
                     "refused this connection)");
        return refuse(why.take(), {path}, notes);
    }
    std::string wire = payload;
    wire.push_back('\0');
    if (!send_all(sock, wire, &error)) {
        close_socket(sock);
        TextBuilder why;
        why.literal("the control port at ")
            .literal(address)
            .push(':')
            .integer(port)
            .literal(" stopped answering (")
            .literal(error)
            .literal(")");
        return refuse(why.take(), {path});
    }
    std::string body;
    char buffer[65536];
    for (;;) {
#ifdef _WIN32
        const int got = ::recv(sock, buffer, static_cast<int>(sizeof buffer), 0);
#else
        const ssize_t got = ::recv(sock, buffer, sizeof buffer, 0);
#endif
        if (got == 0)
            break;
        if (got < 0) {
            error = socket_error_text(last_socket_error());
            close_socket(sock);
            TextBuilder why;
            why.literal("the control port at ")
                .literal(address)
                .push(':')
                .integer(port)
                .literal(" stopped answering (")
                .literal(error)
                .literal(")");
            return refuse(why.take(), {path});
        }
        body.append(buffer, static_cast<std::size_t>(got));
    }
    close_socket(sock);
    *response = std::move(body);
    return 0;
}

int read_answer(const std::string &response, Value *document, std::string *body) {
    *body = response;
    if (!body->empty() && body->back() == '\0')
        body->pop_back();
    Value value;
    std::string parse_error;
    if (!parse_json_text(*body, &value, &parse_error)) {
        TextBuilder why;
        why.literal("that answer is not one JSON object this program can read (").literal(parse_error).literal(")");
        return refuse(why.take());
    }
    if (!value.is_object())
        return refuse("that answer is not one JSON object");
    const char *cells[] = {"status", "result", "stdout", "stderr", "message"};
    std::vector<std::string> missing;
    for (const char *name : cells) {
        if (value.find(name) == nullptr)
            missing.push_back(name);
    }
    if (!missing.empty()) {
        TextBuilder why;
        why.literal("that answer carries no ")
            .literal(join_strings(missing, ", "))
            .literal(" (the five cells are status, result, stdout, stderr, message)");
        return refuse(why.take());
    }
    const Value *status = value.find("status");
    if (status == nullptr || !status->is_string() || (status->text != kStatusOk && status->text != kStatusError)) {
        TextBuilder why;
        why.literal("that answer's status is ")
            .literal(status != nullptr ? python_repr_value(*status) : std::string("missing"))
            .literal(", which is neither '")
            .literal(kStatusOk)
            .literal("' nor '")
            .literal(kStatusError)
            .literal("'");
        return refuse(why.take());
    }
    for (const char *name : {"stdout", "stderr", "message"}) {
        const Value *member = value.find(name);
        if (member == nullptr || !member->is_string()) {
            TextBuilder why;
            why.literal("that answer's ").literal(name).literal(" is not a string");
            return refuse(why.take());
        }
    }
    *document = std::move(value);
    return 0;
}

int send_to_port(const std::string &root, const std::string &payload, Value *answer, std::string *body) {
    std::string config;
    if (const int rc = config_dir(root, &config); rc != 0)
        return rc;
    const std::string path = join_path(config, kPortFileName);
    Value entry;
    if (const int rc = read_port_file(path, &entry); rc != 0)
        return rc;
    int port = 0;
    if (const int rc = port_number(entry, path, &port); rc != 0)
        return rc;
    std::vector<std::string> notes;
    if (const Value *pid = entry.find("pid"); pid != nullptr && truthy_value(*pid)) {
        TextBuilder note;
        note.literal("the last host to publish a port file was pid ").literal(python_str_value(*pid));
        notes.push_back(note.take());
    }
    const Value *address_value = entry.find("address");
    const std::string address = address_value != nullptr && address_value->is_string() && !address_value->text.empty()
                                    ? address_value->text
                                    : std::string(kLoopback);
    std::string response;
    if (const int rc = exchange(address, port, payload, path, notes, &response); rc != 0)
        return rc;
    return read_answer(response, answer, body);
}

void append_json_value(TextBuilder &out, const Value &value) {
    switch (value.kind) {
    case Value::Kind::Null:
        out.literal("null");
        break;
    case Value::Kind::Bool:
        out.literal(value.boolean ? "true" : "false");
        break;
    case Value::Kind::Number:
        if (value.integral)
            out.integer(value.integer);
        else
            out.number(value.number);
        break;
    case Value::Kind::String:
        out.text(value.text);
        break;
    case Value::Kind::Array:
        out.push('[');
        for (std::size_t i = 0; i < value.array.size(); ++i) {
            if (i != 0)
                out.push(',');
            append_json_value(out, value.array[i]);
        }
        out.push(']');
        break;
    case Value::Kind::Object:
        out.push('{');
        for (std::size_t i = 0; i < value.object.size(); ++i) {
            if (i != 0)
                out.push(',');
            out.text(value.object[i].first);
            out.push(':');
            append_json_value(out, value.object[i].second);
        }
        out.push('}');
        break;
    }
}

std::string result_line(const Value &answer) {
    const Value *result = answer.find("result");
    TextBuilder out;
    if (result != nullptr)
        append_json_value(out, *result);
    else
        out.literal("{}");
    out.push('\n');
    return out.take();
}

void forward_the_streams(const Value &answer) {
    const Value *standard_output = answer.find("stdout");
    if (standard_output != nullptr && !standard_output->text.empty())
        (void)write_bytes(stdout, standard_output->text);
    const Value *standard_error = answer.find("stderr");
    if (standard_error != nullptr && !standard_error->text.empty())
        (void)write_bytes(stderr, standard_error->text);
}

int say_a_run(const Value &answer, const std::string &body, bool whole) {
    const Value *status = answer.find("status");
    const bool ok = status != nullptr && status->is_string() && status->text == kStatusOk;
    if (whole) {
        (void)write_bytes(stdout, body + "\n");
        return ok ? kExitOk : kExitFailed;
    }
    forward_the_streams(answer);
    if (ok) {
        (void)write_bytes(stdout, result_line(answer));
        return kExitOk;
    }
    const Value *message = answer.find("message");
    const std::string trimmed = message != nullptr ? trim_ws(message->text) : std::string();
    write_error(trimmed.empty() ? "the host answered error without a message" : trimmed);
    return kExitFailed;
}

int read_text(const std::string &path, std::string *out) {
    std::string body;
    std::string error;
    if (!read_bytes_from_file(path, &body, &error)) {
        TextBuilder why;
        why.literal("that file cannot be read (").literal(error).literal(")");
        return refuse(why.take(), {path});
    }
    if (!json::text_is_utf8(body))
        return refuse("that file is not UTF-8 text (the bytes are not valid UTF-8)", {path});
    *out = std::move(body);
    return 0;
}

std::vector<std::string> split_lines_keeping_ends(const std::string &code) {
    std::vector<std::string> lines;
    std::size_t start = 0;
    std::size_t at = 0;
    while (at < code.size()) {
        const char one = code[at];
        if (one != '\n' && one != '\r') {
            ++at;
            continue;
        }
        std::size_t end = at + 1;
        if (one == '\r' && end < code.size() && code[end] == '\n')
            ++end;
        lines.push_back(code.substr(start, end - start));
        start = end;
        at = end;
    }
    if (start < code.size())
        lines.push_back(code.substr(start));
    return lines;
}

std::string with_argv(const std::string &code, const std::vector<std::string> &argv) {
    const std::vector<std::string> lines = split_lines_keeping_ends(code);
    std::size_t at = 0;
    while (at < lines.size()) {
        const std::string left = ltrim_ws(lines[at]);
        if (!trim_ws(lines[at]).empty() && left.compare(0, 1, "#") != 0)
            break;
        ++at;
    }
    while (at < lines.size() && ltrim_ws(lines[at]).compare(0, 15, "from __future__") == 0)
        ++at;
    TextBuilder out;
    for (std::size_t i = 0; i < at; ++i)
        out.literal(lines[i]);
    out.literal("import sys; sys.argv = [");
    for (std::size_t i = 0; i < argv.size(); ++i) {
        if (i != 0)
            out.push(',');
        out.text(argv[i]);
    }
    out.literal("]\n");
    for (std::size_t i = at; i < lines.size(); ++i)
        out.literal(lines[i]);
    return out.take();
}

std::string run_request(const std::string &code) {
    TextBuilder out;
    out.literal("{\"type\":").text(kRequestRunScript).literal(",\"code\":").text(code).push('}');
    return out.take();
}

int cmd_run(const std::string &root, const std::vector<std::string> &rest, bool whole) {
    if (rest.empty())
        return refuse(kRunUsage);
    const std::string &word = rest[0];
    const std::vector<std::string> tail(rest.begin() + 1, rest.end());
    if ((!tail.empty() && tail[0] != "--") || (word != "-" && !file_is_regular(word)))
        return refuse(kRunUsage);
    std::string code;
    if (word == "-") {
        std::string error;
        if (!read_stdin_bytes(&code, &error)) {
            TextBuilder why;
            why.literal("the script on stdin cannot be read (").literal(error).literal(")");
            return refuse(why.take());
        }
        if (!json::text_is_utf8(code))
            return refuse("the script on stdin is not UTF-8 text (the bytes are not valid UTF-8)");
    } else {
        if (const int rc = read_text(word, &code); rc != 0)
            return rc;
    }
    if (!tail.empty()) {
        std::vector<std::string> script_argv;
        script_argv.push_back(word);
        for (std::size_t i = 1; i < tail.size(); ++i)
            script_argv.push_back(tail[i]);
        code = with_argv(code, script_argv);
    }
    Value answer;
    std::string body;
    if (const int rc = send_to_port(root, run_request(code), &answer, &body); rc != 0)
        return rc;
    return say_a_run(answer, body, whole);
}

std::string shot_code(const std::string &path) {
    const std::string literal = json::quote(path);
    TextBuilder out;
    out.literal("import mmdm\n"
                "from mmdm import window\n"
                "from PySide6.QtGui import QGuiApplication\n"
                "mmdm.ops.beat(width=window.viewport_canvas()[0], height=window.viewport_canvas()[1])\n"
                "window.refresh_widgets()\n"
                "scenes = [w for w in QGuiApplication.topLevelWindows() if w.isVisible()]\n"
                "if not scenes:\n"
                "    raise RuntimeError('this run has no window on a display; nothing was written')\n"
                "pixels = scenes[0].grabWindow()\n"
                "if pixels.isNull() or not pixels.save(");
    out.literal(literal);
    out.literal(", 'PNG'):\n"
                "    raise RuntimeError('the picture cannot be written as a PNG; nothing was written')\n"
                "result = {'path': ");
    out.literal(literal);
    out.literal(", 'width': pixels.width(), 'height': pixels.height()}\n");
    return out.take();
}

int clear_the_older_file(const std::string &path) {
    std::error_code ec;
    const std::filesystem::file_status status = std::filesystem::symlink_status(from_utf8(path), ec);
    if (ec || status.type() == std::filesystem::file_type::not_found)
        return 0;
    if (status.type() == std::filesystem::file_type::directory)
        return refuse("that path cannot be cleared before the shot (the path is a directory)", {path});
    std::error_code removed;
    std::filesystem::remove(from_utf8(path), removed);
    if (removed) {
        TextBuilder why;
        why.literal("that path cannot be cleared before the shot (")
            .literal(filesystem_error_text(removed, path))
            .literal(")");
        return refuse(why.take(), {path});
    }
    return 0;
}

std::string png_problem(const std::string &path) {
    std::string head;
    std::string error;
    if (!read_first_bytes(path, &head, &error))
        return "it cannot be read (" + error + ")";
    if (head.size() < 16) {
        TextBuilder why;
        why.literal("it is only ")
            .integer(static_cast<long long>(head.size()))
            .literal(" byte(s) long, so it has no PNG header");
        return why.take();
    }
    if (std::memcmp(head.data(), kPngSignature, sizeof kPngSignature) != 0)
        return "its first 8 bytes are not the PNG signature";
    if (std::memcmp(head.data() + 12, "IHDR", 4) != 0)
        return "its first chunk is not IHDR";
    return std::string();
}

int the_picture_the_host_named(const Value &answer, const std::string &asked, std::string *reported,
                               std::string *problem) {
    const Value *result = answer.find("result");
    const Value *path = result != nullptr && result->is_object() ? result->find("path") : nullptr;
    if (path == nullptr || !path->is_string() || path->text.empty()) {
        TextBuilder why;
        why.literal("the host answered ok but its result names no image path, so the picture this program asked for (")
            .literal(asked)
            .literal(") cannot be checked");
        *problem = why.take();
        return kExitFailed;
    }
    const std::string bad = png_problem(path->text);
    if (!bad.empty()) {
        TextBuilder why;
        why.literal("the host answered ok but ")
            .literal(path->text)
            .literal(" is not a PNG this program can read: ")
            .literal(bad);
        *problem = why.take();
        return kExitFailed;
    }
    *reported = path->text;
    return 0;
}

int cmd_shot(const std::string &root, const std::vector<std::string> &rest, bool whole) {
    if (rest.size() > 1) {
        TextBuilder why;
        why.literal("shot takes at most one path (default ")
            .literal(kDefaultShotPath)
            .literal("); got ")
            .integer(static_cast<long long>(rest.size()))
            .literal(" arguments");
        return refuse(why.take());
    }
    const std::string path = absolute_path(rest.empty() ? std::string(kDefaultShotPath) : rest[0]);
    if (const int rc = clear_the_older_file(path); rc != 0)
        return rc;
    TextBuilder request;
    request.literal("{\"type\":").text(kRequestRunScript).literal(",\"code\":").text(shot_code(path)).push('}');
    Value answer;
    std::string body;
    if (const int rc = send_to_port(root, request.take(), &answer, &body); rc != 0)
        return rc;
    const Value *status = answer.find("status");
    const bool ok = status != nullptr && status->is_string() && status->text == kStatusOk;
    if (whole) {
        (void)write_bytes(stdout, body + "\n");
        return ok ? kExitOk : kExitFailed;
    }
    forward_the_streams(answer);
    if (!ok) {
        const Value *message = answer.find("message");
        const std::string trimmed = message != nullptr ? trim_ws(message->text) : std::string();
        write_error(trimmed.empty() ? "the host answered error without a message" : trimmed);
        return kExitFailed;
    }
    std::string reported;
    std::string problem;
    if (the_picture_the_host_named(answer, path, &reported, &problem) != 0) {
        write_error(std::string("[FAIL] ") + kProgram + ": " + problem);
        return kExitFailed;
    }
    (void)write_bytes(stdout, reported + "\n");
    return kExitOk;
}

int cmd_kill(const std::string &root, const std::vector<std::string> &rest, bool whole) {
    if (!rest.empty()) {
        std::vector<std::string> quoted;
        for (const std::string &item : rest)
            quoted.push_back(python_repr_string(item));
        TextBuilder why;
        why.literal("kill takes no argument (got ")
            .literal(join_strings(quoted, ", "))
            .literal("): it is one command that kills whatever request is running now");
        return refuse(why.take());
    }
    TextBuilder request;
    request.literal("{\"type\":").text(kRequestKill).push('}');
    Value answer;
    std::string body;
    if (const int rc = send_to_port(root, request.take(), &answer, &body); rc != 0)
        return rc;
    return say_a_run(answer, body, whole);
}

}

int run_mcp_command_line(const std::vector<std::string> &arguments) {
#ifdef _WIN32
    (void)_setmode(_fileno(stdin), _O_BINARY);
    (void)_setmode(_fileno(stdout), _O_BINARY);
    (void)_setmode(_fileno(stderr), _O_BINARY);
#else
    (void)::signal(SIGPIPE, SIG_IGN);
#endif
    bool whole = false;
    std::vector<std::string> words;
    for (const std::string &item : arguments) {
        if (item == kJsonFlag)
            whole = true;
        else
            words.push_back(item);
    }
    if (words.empty())
        return print_usage();
    const std::string verb = words[0];
    const std::vector<std::string> rest(words.begin() + 1, words.end());
    if (verb == "--help" || verb == "-h")
        return print_usage();
    if (verb != "run" && verb != "shot" && verb != "kill") {
        TextBuilder why;
        why.literal("there is no verb named ")
            .literal(python_repr_string(verb))
            .literal(" (this program has: kill, run, shot)");
        return refuse(why.take());
    }
    const std::string root = package_root();
    int code = kExitRefused;
    if (verb == "run")
        code = cmd_run(root, rest, whole);
    else if (verb == "shot")
        code = cmd_shot(root, rest, whole);
    else
        code = cmd_kill(root, rest, whole);
    if (g_pipe_broken)
        return kExitRefused;
    return code;
}

}

int main(int argc, char **argv) {
    std::vector<std::string> arguments;
    arguments.reserve(argc > 1 ? static_cast<std::size_t>(argc - 1) : 0);
    for (int i = 1; i < argc; ++i)
        arguments.emplace_back(argv[i]);
    return mmdm::run_mcp_command_line(arguments);
}
