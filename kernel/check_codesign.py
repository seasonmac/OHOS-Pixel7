"""Compile-only OHOS code_sign compatibility check on a disposable panther GKI."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def replace(path, old, new):
    data = path.read_text()
    if data.count(old) != 1:
        raise ValueError(f"expected one {old!r} in {path}")
    path.write_text(data.replace(old, new))


def abi_checks(kernel):
    name = "struct cert_chain_info" if kernel else "CertPathInfo"
    fields = ["signing_length", "issuer_length", "signing_ptr", "issuer_ptr",
              "path_len", "cert_type", "__reserved"] if kernel else [
                  "signing_length", "issuer_length", "signing", "issuer",
                  "path_len", "path_type", "app_id", "app_id_length", "__reserved"]
    offsets = [0, 4, 8, 16, 24, 28, 32] + ([] if kernel else [40, 44])
    commands = ("ADD_CERT_CHAIN", "REMOVE_CERT_CHAIN") if kernel else (
        "ADD_CERT_PATH_CMD", "REMOVE_CERT_PATH_CMD")
    checks = [f"sizeof({name}) == 64"]
    checks.extend(f"offsetof({name}, {field}) == {offset}"
                  for field, offset in zip(fields, offsets))
    checks.extend(f"{cmd} == 0x40406b0{i}" for i, cmd in enumerate(commands, 1))
    return "".join(f'static_assert({expr}, "cert path ABI");\n' for expr in checks)


def prepare(src, linux):
    driver = src / "fs/code_sign"
    shutil.copytree(linux / "common_modules/code_sign", driver)
    # ELF needs the OHOS-specific fsverity_enable_with_descriptor API.
    # Scope this check to the certificate path, not ELF loading.
    replace(driver / "Makefile", "\tcode_sign_elf.o " + chr(92) + "\n", "")
    ioctl = driver / "code_sign_ioctl.c"
    replace(ioctl, "NULL, AVC_STRICT);", "NULL);")
    replace(ioctl, "copy_from_user(&info, args,", "copy_from_user(&info, (void __user *)args,")
    replace(driver / "verify_cert_chain.c", "sinfo->index, cert->id, sinfo->sig->auth_ids[0]);",
            "sinfo->index);")
    replace(driver / "code_sign_ext.c", "full_name_hash(cs_salt,",
            "full_name_hash((const void *)(unsigned long)cs_salt,")
    old = linux / "linux-5.10"
    new = linux / "linux-6.6"
    inc = src / "include/linux"
    shutil.copyfile(old / "include/linux/xpm_types.h", inc / "xpm_types.h")
    header = inc / "code_sign.h"
    shutil.copyfile(new / "include/linux/code_sign.h", header)
    replace(header, "#include <linux/hck/lite_hck_code_sign.h>",
            '#include <linux/fs.h>\n#include "../../fs/code_sign/code_sign_ext.h"')
    for hook in ("check_descriptor", "before_measurement", "after_measurement"):
        replace(header, f"CALL_HCK_LITE_HOOK(code_sign_{hook}_lhck, ",
                f"code_sign_{hook}(")
    misc = driver / "code_sign_misc.c"
    data = misc.read_text()
    registration = data[data.index("static void code_sign_register_hck_hooks"):
                        data.index("static int __init code_sign_init")]
    if registration.count("REGISTER_HCK_LITE_HOOK(") != 4:
        raise ValueError("unexpected code_sign hooks")
    replace(misc, registration, "")
    replace(misc, "\tcode_sign_register_hck_hooks();\n", "")
    replace(misc, "#include <linux/hck/lite_hck_code_sign.h>", "")
    with (driver / "code_sign_ioctl.c").open("a") as out:
        out.write("\n" + abi_checks(True))
    classmap = Path("security/selinux/include/classmap.h")
    data = (new / classmap).read_text()
    start = data.index('\t{ "code_sign",')
    entry = data[start:data.index("} },", start) + 4]
    replace(src / classmap, "\t{ NULL }", entry + "\n\t{ NULL }")
    parser = Path("crypto/asymmetric_keys/pkcs7_parser.c")
    data = (old / parser).read_text()
    start = data.index("\tcase OID_ownerid:")
    owner = data[start:data.index("#endif", start)]
    replace(src / parser, "\tcase OID_msSpOpusInfo:", owner + "\tcase OID_msSpOpusInfo:")
    replace(src / parser.with_suffix(".h"), "\tconst void\t*authattrs;",
            "\tconst void\t*authattrs;\n#define sinfo_has_owner_identifier 6\n"
            "\tconst char *ownerid;\n\tunsigned ownerid_len;")
    oid, = [line for line in (old / "include/linux/oid_registry.h").read_text().splitlines()
            if "OID_ownerid," in line]
    replace(inc / "oid_registry.h", "\tOID__NR\n", oid + "\n\tOID__NR\n")
    private = src / "fs/verity/fsverity_private.h"
    replace(private, "#define pr_fmt(fmt)", "#undef pr_fmt\n#define pr_fmt(fmt)")
    replace(private, "struct fsverity_info {", "#include <linux/xpm_types.h>\n"
            "struct fsverity_info {\n\tstruct cs_info fcs_info;\n\tint cert_type;")
    op = src / "fs/verity/open.c"
    replace(op, '#include "fsverity_private.h"', '#include "../code_sign/verify_cert_chain.h"\n'
            '#include <linux/code_sign.h>')
    replace(op, "desc->sig_size = 0;", "int version = code_sign_before_measurement_hook(desc);\n"
            "\tdesc->sig_size = 0;")
    replace(op, "desc->sig_size = sig_size;", "desc->sig_size = sig_size;\n"
            "\tcode_sign_after_measurement_hook(desc, version);")
    replace(op, "if (desc->version != 1) {", "if (code_sign_check_descriptor_hook(inode, desc))\n"
            "\t\treturn false;\n\tif (desc->version != 1) {")
    anchor = "if (vi->tree_params.block_size != PAGE_SIZE) {"
    replace(op, anchor, """if (desc->sig_size) {
		code_sign_verify_certchain(desc->signature, le32_to_cpu(desc->sig_size), vi, &err);
		if (err < 0)
			goto fail;
		vi->cert_type = err;
		err = 0;
	}

	""" + anchor)
    # Only build individual targets. Never link this probe into a phone image.
    with (src / "fs/Makefile").open("a") as out:
        out.write("\nobj-y += code_sign/\n")
    with (src / "fs/verity/Makefile").open("a") as out:
        out.write("\nccflags-y += -I$(srctree)/fs/verity\n")


def main(gki, ohos):
    config = (gki / "obj/.config").read_bytes()
    if hashlib.sha256(config).hexdigest() != "36aa8309f75e5ae47792268c44d3c087b30c5dc4ffca1add64480fe11c64ec05":
        raise ValueError("expected panther.config from the 6.1.162 build")
    pre = gki.parent / "pantah-stock/prebuilts"
    kt = pre / "kernel-build-tools/linux-x86"
    clang = pre / "clang/host/linux-x86/clang-r487747c/bin"
    if not (clang / "clang").is_file():
        raise FileNotFoundError(clang)
    os.environ.update(ARCH="arm64", LLVM="1", LOCALVERSION="-android14-11-panther-ohos61",
                      PATH=f"{clang}:{kt}/bin:{os.environ['PATH']}",
                      HOSTCFLAGS=f"-I{kt}/include", LIBRARY_PATH=f"{kt}/lib64",
                      HOSTLDFLAGS=f"-L{kt}/lib64 -Wl,-rpath,{kt}/lib64")
    linux = ohos / "kernel/linux"
    with tempfile.TemporaryDirectory(prefix="cs-check-", dir=Path.cwd()) as tmp:
        work = Path(tmp)
        print(work, flush=True)
        src = work / "src"
        obj = work / "obj"
        obj.mkdir()
        shutil.copytree(gki / "src", src, symlinks=True)
        for name in (".config", "abi_symbollist.raw"):
            shutil.copyfile(gki / "obj" / name, obj / name)
        prepare(src, linux)
        userspace = ohos / "base/security/code_signature/services/key_enable/utils/include"
        subprocess.run(["g++", "-std=c++17", "-I", userspace, "-x", "c++", "-fsyntax-only", "-"],
                       input='#include <sys/ioctl.h>\n#include <cstddef>\n#include "cert_path.h"\n'
                       + abi_checks(False), text=True, check=True)
        make = ["make", "-s", "-C", src, f"O={obj}", "-j16"]
        subprocess.run(make + ["olddefconfig"], check=True)
        subprocess.run(make + ["CONFIG_SECURITY_CODE_SIGN=y", "fs/code_sign/",
                               "fs/verity/", "crypto/asymmetric_keys/pkcs7_parser.o",
                               "security/selinux/"], check=True)
        for name in ("code_sign_misc", "code_sign_ioctl",
                     "code_sign_ext", "verify_cert_chain"):
            if not (obj / f"fs/code_sign/{name}.o").stat().st_size:
                raise ValueError(name)
        refs = subprocess.check_output(["llvm-nm", "-u", obj / "fs/verity/open.o"], text=True)
        for hook in ("verify_certchain", "check_descriptor", "before_measurement", "after_measurement"):
            if f"code_sign_{hook}" not in refs.split():
                raise ValueError(f"missing reference to {hook}")
        print("PASS compile only. App ID and activation support not established.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: check_codesign.py GKI_WORK_DIR OHOS_ROOT")
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
