"""Compile/link the renderer's unmodified shaders on Windows ANGLE. Pass its DLL directory."""
import ctypes as C
import json
import os
from pathlib import Path
import re
import sys

I, U, P, S = C.c_int, C.c_uint, C.c_void_p, C.c_char_p
IP = C.POINTER(I)


def bind(lib, name, result, *args):
    func = getattr(lib, name)
    func.restype, func.argtypes = result, args
    return func


def sources():
    root = Path(__file__).resolve().parents[1]
    java = (root/"vav-probe/src/dev/hkgvav/probe/VavGlRenderer.java").read_text(encoding="utf-8")
    field = re.compile(r'private static final String ((?:VS|FS)_\w+)\s*=\s*')
    part = re.compile(r'("(?:\\.|[^"\\])*")\s*(?://[^\n]*\n\s*)*([+;])\s*')
    shaders = {}
    for m in field.finditer(java):
        pos = m.end()
        chunks = []
        while True:
            literal = part.match(java, pos)
            if not literal:
                raise ValueError(f"Unparsed Java expression in {m[1]}")
            chunks.append(json.loads(literal[1]))
            pos = literal.end()
            if literal[2] == ";":
                break
        shaders[m[1]] = "".join(chunks).encode("ascii")
    return shaders


def check(directory):
    egl = C.WinDLL(str(directory/"libEGL.dll"))
    gl = C.WinDLL(str(directory/"libGLESv2.dll"))
    display = bind(egl, "eglGetDisplay", P, P)(None)
    error = bind(egl, "eglGetError", I)

    def require(ok, name):
        if not ok:
            raise RuntimeError(f"{name}: EGL error {error():#x}")

    require(bind(egl, "eglInitialize", U, P, IP, IP)(display, None, None), "initialize")
    config, count = P(), I()
    attrs = (I*5)(0x3033, 1, 0x3040, 4, 0x3038)  # PBUFFER_BIT, OPENGL_ES2_BIT
    require(bind(egl, "eglChooseConfig", U, P, IP, C.POINTER(P), I, IP)(
        display, attrs, C.byref(config), 1, C.byref(count)) and count.value, "config")
    extensions = bind(egl, "eglQueryString", S, P, I)(display, 0x3055).split()
    ctx_attrs = [0x3098, 2]
    if b"EGL_ANGLE_create_context_backwards_compatible" in extensions:
        ctx_attrs += [0x3483, 0]  # Do not silently upgrade the requested context to ES 3.x.
    ctx_attrs += [0x3038]
    context = bind(egl, "eglCreateContext", P, P, P, P, IP)(
        display, config, None, (I*len(ctx_attrs))(*ctx_attrs))
    require(context, "ES2 context")
    surf = bind(egl, "eglCreatePbufferSurface", P, P, P, IP)(
        display, config, (I*5)(0x3057, 1, 0x3056, 1, 0x3038))
    current = bind(egl, "eglMakeCurrent", U, P, P, P, P)
    require(surf and current(display, surf, surf, context), "pbuffer current")
    try:
        string = bind(gl, "glGetString", S, U)
        renderer = string(0x1F01).decode()
        if "ANGLE" not in renderer:
            raise RuntimeError(f"Not an ANGLE context: {renderer}")
        version = string(0x1F02).decode()
        if not version.startswith("OpenGL ES 2.0"):
            raise RuntimeError(f"Expected ES 2.0, got {version}")
        print(renderer, version)
        create = bind(gl, "glCreateShader", U, U)
        source = bind(gl, "glShaderSource", None, U, I, C.POINTER(S), IP)
        compile_shader = bind(gl, "glCompileShader", None, U)
        program = bind(gl, "glCreateProgram", U)
        attach = bind(gl, "glAttachShader", None, U, U)
        link = bind(gl, "glLinkProgram", None, U)

        def verify(kind, obj, key, name):
            status = I()
            bind(gl, "glGet"+kind+"iv", None, U, U, IP)(obj, key, C.byref(status))
            if not status.value:
                log = C.create_string_buffer(8192)
                bind(gl, "glGet"+kind+"InfoLog", None, U, I, IP, P)(obj, len(log), None, log)
                raise RuntimeError(f"{name}: {log.value.decode(errors='replace')}")

        compiled = {}
        for name, text in sources().items():
            shader = create(0x8B31 if name.startswith("VS_") else 0x8B30)
            source(shader, 1, C.byref(S(text)), None)
            compile_shader(shader)
            verify("Shader", shader, 0x8B81, name)
            compiled[name] = shader
        pairs = sorted(name[3:] for name in compiled if name.startswith("VS_"))
        if len(compiled) != 12 or len(pairs) != 6:
            raise ValueError("Expected 12 shaders in six pairs")
        for pair in pairs:
            prog = program()
            for prefix in ("VS_", "FS_"):
                attach(prog, compiled[prefix+pair])
            link(prog)
            verify("Program", prog, 0x8B82, pair)
            if pair == "SPRITE" and bind(gl, "glGetUniformLocation", I, U, S)(prog,b"uAlpha") < 0:
                raise ValueError("SPRITE alpha uniform missing")
            print(pair, "VS/FS linked")
        print("PASS: 12 shaders compiled, 6 programs linked")
    finally:
        current(display, None, None, None)
        bind(egl, "eglDestroySurface", U, P, P)(display, surf)
        bind(egl, "eglDestroyContext", U, P, P)(display, context)
        bind(egl, "eglTerminate", U, P)(display)


if __name__ == "__main__":
    dlls = Path(sys.argv[1]).resolve()
    with os.add_dll_directory(str(dlls)):
        check(dlls)
