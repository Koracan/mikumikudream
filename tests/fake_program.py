#!/usr/bin/env python3
"""A program a criterion puts on disk and starts: one behaviour, a real program on both platforms.

write() keeps the behaviour in a .py and puts a one-line launcher beside it -- a .cmd that runs it under
this interpreter on Windows, an sh script with the exec bit elsewhere -- so the same body, the same exit
code and the same stdout/stderr reach whoever starts it. A stand-in is never a text file that merely ends
in .exe: handed to the Windows loader, such a file raises a modal box, and an unattended run stops until
somebody clicks it away (a slow test, or a hang, not a red one).

Where the product fixes the file name itself (build/mmdm.exe), write() cannot help -- a .cmd cannot be
named .exe -- so copy_system_program() puts a genuine image of this machine there instead. not_a_program()
is the deliberate opposite: only for the criterion whose subject is a launcher that has to refuse a file,
and only because that launcher refuses it before the loader ever sees it.
"""
import os
import shutil
import sys

WINDOWS = os.name == "nt"
LAUNCHER_SUFFIX = ".cmd" if WINDOWS else ""
#: The body also gets the command line in this variable: sys.argv has the quoting stripped, which is what a
#: real program sees, and a body that has to echo what the caller handed over -- a fake cmake showing the -D
#: quoting the product chose -- reads this instead. On Windows it is the command line as the caller spelled
#: it; a POSIX shell cannot give that back, so there it is the words joined by one space each.
RAW_ARGV_ENV = "FAKE_PROGRAM_RAW_ARGV"

#: The two things a stand-in has to be able to do on the other side of a launcher.
ANSWERS = "answers"
WAITS = "waits"

SYSTEM_ROOT = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or "C:/Windows"

#: Role -> (a real program of a Windows install, the same role on POSIX). answers: starts, says one line,
#: exits. waits: holds its stdin and stays alive while the caller keeps it open.
SYSTEM_PROGRAMS = {
    ANSWERS: (os.path.join(SYSTEM_ROOT, "System32", "where.exe"), "true"),
    WAITS: (os.path.join(SYSTEM_ROOT, "System32", "cmd.exe"), "sh"),
}

NOT_A_PROGRAM = "not a program; nothing may start this file"


def path(directory, name):
    """Where write() puts the program: the launcher is the only file that carries the platform suffix."""
    return os.path.join(directory, name + LAUNCHER_SUFFIX)


def _text(file_path, text, newline="\n"):
    with open(file_path, "w", encoding="utf-8", newline=newline) as handle:
        handle.write(text if text.endswith("\n") else text + "\n")


def write(directory, name, body):
    """Put the program `name` in `directory`; `body` is the python source that runs when it is started."""
    os.makedirs(directory, exist_ok=True)
    script = os.path.join(directory, name + ".py")
    _text(script, body)
    launcher = path(directory, name)
    if WINDOWS:
        _text(launcher, '@echo off\nset "%s=%%*"\n"%s" "%s" %%*\n'
              % (RAW_ARGV_ENV, sys.executable, script), newline="\r\n")
    else:
        _text(launcher, '#!/bin/sh\n%s="$*"\nexport %s\nexec "%s" "%s" "$@"\n'
              % (RAW_ARGV_ENV, RAW_ARGV_ENV, sys.executable, script))
        os.chmod(launcher, 0o755)
    return launcher


def not_a_program(file_path, note=NOT_A_PROGRAM):
    """A file whose name promises a program and whose bytes are not one: see the module docstring."""
    directory = os.path.dirname(file_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    _text(file_path, note)
    return file_path


FAKE_MSVC_VERSION = "14.99.99999"


def install_toolchain(repo):
    for name in ("clang", "clang++"):
        if WINDOWS:
            not_a_program(os.path.join(repo, "bin", name + ".exe"))
        else:
            write(os.path.join(repo, "bin"), name, "import sys\nsys.exit(0)\n")
    if not WINDOWS:
        return
    msvc = os.path.join(repo, "toolchain", "msvc", "VC", "Tools", "MSVC", FAKE_MSVC_VERSION)
    not_a_program(os.path.join(msvc, "bin", "Hostx64", "x64", "link.exe"))
    sdk = os.path.join(repo, "toolchain", "sdk")
    version = "10.0.99999.0"
    for name in ("rc.exe", "mt.exe"):
        not_a_program(os.path.join(sdk, "bin", version, "x64", name))
    os.makedirs(os.path.join(sdk, "Include", version), exist_ok=True)


def system_program(role=ANSWERS):
    """A genuine program of this machine which plays `role` (ANSWERS or WAITS)."""
    try:
        windows_path, posix_name = SYSTEM_PROGRAMS[role]
    except KeyError:
        raise ValueError("%r is not a stand-in role: %s"
                         % (role, ", ".join(sorted(SYSTEM_PROGRAMS))))
    candidates = (windows_path, posix_name) if WINDOWS else (posix_name,)
    for candidate in candidates:
        resolved = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        if resolved and os.path.isfile(resolved):
            return resolved
    raise RuntimeError("no %r stand-in on this machine (tried: %s); a stand-in that is not a program is not"
                       " an option here" % (role, ", ".join(candidates)))


def copy_system_program(file_path, role=ANSWERS):
    """system_program(), copied to a name the product fixes: a copy of a real image is still a real image."""
    source = system_program(role)
    with open(source, "rb") as handle:
        image = handle.read(2) == b"MZ"
    if WINDOWS and not image:
        raise RuntimeError("%s is not a Windows image; copying it would hand the loader a file that opens a"
                           " modal box" % source)
    directory = os.path.dirname(file_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    shutil.copyfile(source, file_path)
    os.chmod(file_path, 0o755)
    return file_path
