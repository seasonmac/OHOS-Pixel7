"""Invoke fresh14's own ARM64 Clang and GN-generated flags without rebuilding a system target."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shlex
import subprocess

OUT = Path(__file__).parent
LLVM = Path("../../prebuilts/clang/ohos/linux-x86_64/llvm")
MUSL = Path("obj/third_party/musl/usr/lib/aarch64-linux-ohos")
SA = Path("obj/foundation/systemabilitymgr/safwk/services/safwk/sa_main.ninja")
CODEC = Path("obj/foundation/multimedia/av_codec/services/services/av_codec_service.ninja")
LIBS = [
    "systemabilitymgr/samgr/libsamgr_proxy.z.so",
    "communication/ipc/libipc_single.z.so",
    "commonlibrary/c_utils/libutils.z.so",
    "hiviewdfx/hilog/libhilog.so",
    "security/access_token/libaccesstoken_sdk.z.so",
    "thirdparty/bounds_checking_function/libsec_shared.z.so",
]


def flags(path):
    result = {}
    for line in path.read_text().splitlines():
        key, sep, val = line.strip().partition(" = ")
        if sep and key in {"defines", "include_dirs", "cflags", "cflags_cc", "ldflags", "libs"}:
            result[key] = shlex.split(val)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-o", required=True)
    parser.add_argument("src", nargs="+")
    parser.add_argument("--lib", action="append", default=[])
    parser.add_argument("-I", action="append", default=[])
    parser.add_argument("-D", action="append", default=[])
    opt = parser.parse_args()
    if (Path.cwd() != Path(__file__).resolve().parent.parent or OUT.is_symlink() or
            not re.fullmatch("[A-Za-z0-9_][A-Za-z0-9_.-]*", opt.o)):
        parser.error("run from out/panther, -o must be a basename")
    for src in opt.src:
        if not Path(src).is_file() or not src.endswith((".cc", ".cpp", ".cxx")):
            parser.error(f"expected C++ source: {src}")
    for lib in opt.lib:
        if not Path(lib).is_file() or not lib.endswith((".so", ".a", ".o")):
            parser.error(f"expected library path: {lib}")

    dst = OUT / opt.o
    temp = OUT / (opt.o + ".work")
    if dst.is_symlink() or temp.is_symlink():
        parser.error("output symlink")
    temp.mkdir(exist_ok=True)
    os.environ.update(TMPDIR=str(temp.resolve()), PYTHONDONTWRITEBYTECODE="1")
    log = (temp / "commands.txt").open("w")

    def run(cmd):
        print(shlex.join([str(a) for a in cmd]), file=log, flush=True)
        subprocess.run(cmd, check=True)

    shared = dst.name.endswith(".so")
    sa, codec = flags(SA), flags(CODEC)
    conf = codec if shared else sa
    compiler = LLVM / "bin/clang++"
    includes = list(dict.fromkeys(sa["include_dirs"] + codec["include_dirs"]))
    common = [compiler, *conf["defines"], *["-D" + d for d in opt.D],
              "-I" + str(OUT), *["-I" + d for d in opt.I], *includes,
              *conf["cflags"], *conf["cflags_cc"]]
    objects = []
    for i, src in enumerate(opt.src):
        obj = temp / f"{i}.o"
        print("CXX", src, flush=True)
        run([*common, "-MMD", "-MF", str(obj) + ".d", "-c", src, "-o", obj])
        objects.append(obj)
    ld = [s.replace("=thinlto-cache", "=" + str(temp / "lto")) for s in conf["ldflags"]
          if not s.endswith("/libav_codec_service.versionscript")]
    start, end = [MUSL / "crti.o"], [MUSL / "crtn.o"]
    if shared:
        ld += ["-shared", "-Wl,-soname," + dst.name]
        runtime = Path(next(x for x in conf["libs"] if x.endswith("libclang_rt.builtins.a"))).parent
        start.append(runtime / "clang_rt.crtbegin.o")
        end.append(runtime / "clang_rt.crtend.o")
    else:
        start.insert(0, MUSL / "Scrt1.o")
    raw = temp / "raw"
    print("LINK", dst, flush=True)
    run([compiler, *ld, "-o", raw, *start, "-Wl,--start-group", *objects,
         *opt.lib, *LIBS, *conf["libs"], "-Wl,--end-group", *end])
    run([LLVM / "bin/llvm-strip", "-o", temp / "stripped", raw])
    (temp / "stripped").replace(dst)
    print(hashlib.sha256(dst.read_bytes()).hexdigest(), dst)
    log.close()


if __name__ == "__main__":
    main()
