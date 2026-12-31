"""Offline OHOS code_sign compile and optional kernel link on a private panther GKI copy."""
import argparse
from contextlib import nullcontext
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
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


def verity_checks():
    fields = {"version": 0, "hash_algorithm": 4, "block_size": 8, "salt_size": 12,
              "salt_ptr": 16, "sig_size": 24, "sig_ptr": 32, "tree_offset": 96,
              "root_hash_ptr": 104, "data_size": 112, "flags": 120, "cs_version": 124}
    checks = ["sizeof(struct code_sign_enable_arg) == 128",
              "FS_IOC_ENABLE_CODE_SIGN == 0x408066c8"]
    checks.extend(f"__builtin_offsetof(struct code_sign_enable_arg, {name}) == {offset}"
                  for name, offset in fields.items())
    return "".join(f'static_assert({expr}, "verity ABI");\n' for expr in checks)


def link_objects(obj):
    objects = [obj / "fs/f2fs/file.o", obj / "crypto/asymmetric_keys/pkcs7_parser.o"]
    for subdir in ("fs/code_sign", "fs/verity"):
        objects.extend(sorted((obj / subdir).glob("*.o")))
    linked = obj / "codesign.partial.o"
    subprocess.run(["ld.lld", "-r", "-o", linked, *objects], check=True)
    defined = subprocess.check_output(["llvm-nm", "--defined-only", linked], text=True).split()
    for func in ("fsverity_ioctl_enable_code_sign", "fsverity_enable_with_descriptor",
                 "code_sign_ioctl", "elf_file_enable_fs_verity", "get_developer_mode_state",
                 "pkcs7_parse_message", "code_sign_verify_certchain"):
        if func not in defined:
            raise ValueError(f"missing implementation of {func}")
    consumers = {"fs/f2fs/file.o": ["fsverity_ioctl_enable_code_sign", "fsverity_ioctl_enable"],
                 "fs/code_sign/code_sign_elf.o": ["fsverity_enable_with_descriptor", "kernel_read",
                                                  "get_developer_mode_state"],
                 "fs/code_sign/verify_cert_chain.o": ["get_developer_mode_state", "pkcs7_parse_message"],
                 "fs/verity/open.o": ["fsverity_verify_signature", "code_sign_verify_certchain",
                                      "code_sign_check_descriptor", "code_sign_before_measurement",
                                      "code_sign_after_measurement"]}
    for path, expected in consumers.items():
        refs = subprocess.check_output(["llvm-nm", "-u", obj / path], text=True).split()
        missing = set(expected).difference(refs)
        if missing:
            raise ValueError(f"{path} missing references to {sorted(missing)}")
    print(f"ARM64 relocatable link passed for {len(objects)} objects")


def port_developer(driver, linux):
    xpm = linux / "common_modules/xpm"
    for name in ("developer/dsmm_developer.h", "developer/dsmm_developer.c", "core/xpm_log.h"):
        shutil.copy(xpm / name, driver)
    # Use only the developer-state reader. Do not advertise full XPM support.
    for name in ("code_sign_elf.c", "verify_cert_chain.c"):
        path = driver / name
        if path.read_text().count("#ifdef CONFIG_SECURITY_XPM\n") != 2:
            raise ValueError(name)
        path.write_text(path.read_text().replace("#ifdef CONFIG_SECURITY_XPM\n",
                                                 "#ifdef CONFIG_DSMM_DEVELOPER_ENABLE\n"))
    with (driver / "Makefile").open("a") as out:
        out.write("\nobj-y += dsmm_developer.o\nccflags-y += -DCONFIG_DSMM_DEVELOPER_ENABLE\n")
    elf = driver / "code_sign_elf.c"
    replace(elf, "#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 6, 0)\n"
            "#include <linux/pagemap.h>\n#endif", "#include <linux/pagemap.h>")
    for code in ("\tmm_segment_t fs;", "\tfs = get_fs();\n\tset_fs(KERNEL_DS);", "\tset_fs(fs);"):
        replace(elf, "#if LINUX_VERSION_CODE < KERNEL_VERSION(6, 6, 0)\n" + code + "\n#endif\n", "")
    replace(elf, "sign_block_t sign_block;", "int err;\n\tsign_block_t sign_block;")
    replace(elf, "int err = get_block_headers(", "err = get_block_headers(")
    replace(elf, "if (cnt != sign_block.sign_head.sign_data_size) {",
            "if (cnt != sign_block.sign_head.sign_data_size) {\n\t\terr = cnt < 0 ? cnt : -EIO;")
    for buf in ("sign_data_ptr", "sign_head_ptr"):
        replace(elf, "vfs_read(fp, " + buf, "kernel_read(fp, " + buf)
    replace(elf, "read sign head from file failed: return value %lu, expect %u",
            "read sign head from file failed: return value %zd, expect %zu")


def port_verity(src, new):
    uapi = Path("include/uapi/linux/fsverity.h")
    data = (new / uapi).read_text()
    start = data.index("struct code_sign_enable_arg {")
    end = data.index("\n", data.index("#define FS_IOC_ENABLE_CODE_SIGN", start))
    replace(src / uapi, "struct fsverity_digest {", data[start:end] + "\n\nstruct fsverity_digest {")
    header = src / "include/linux/fsverity.h"
    anchor = "int fsverity_ioctl_enable(struct file *filp, const void __user *arg);"
    replace(header, anchor, anchor + """
int fsverity_ioctl_enable_code_sign(struct file *filp, const void __user *uarg);
int fsverity_enable_with_descriptor(struct file *filp, void *desc, size_t size);""")
    f2fs = src / "fs/f2fs/file.c"
    data = f2fs.read_text()
    begin = data.index("static int f2fs_ioc_enable_verity(")
    func = data[begin:data.index("\n}", begin)+2]
    replace(f2fs, func, func + "\n\n" + func.replace("enable_verity(", "enable_code_sign(")
            .replace("fsverity_ioctl_enable(", "fsverity_ioctl_enable_code_sign("))
    dispatch = "case FS_IOC_ENABLE_VERITY:\n\t\treturn f2fs_ioc_enable_verity(filp, arg);"
    replace(f2fs, dispatch, dispatch + "\n\tcase FS_IOC_ENABLE_CODE_SIGN:\n"
            "\t\treturn f2fs_ioc_enable_code_sign(filp, arg);")
    compat = "\tcase FS_IOC_ENABLE_VERITY:\n"
    data = f2fs.read_text()
    if data.count(compat) != 2:
        raise ValueError("unexpected F2FS compat handler")
    i = data.rindex(compat)
    f2fs.write_text(data[:i] + "\tcase FS_IOC_ENABLE_CODE_SIGN:\n" + data[i:])
    verity = src / "fs/verity"
    enable = verity / "enable.c"
    gki = enable.read_text()
    upstream = (new / "fs/verity/enable.c").read_text()
    # Preserve GKI hash request allocation and Android-specific hash callbacks.
    prefix = gki[:gki.index("static int enable_verity(")]
    declarations = upstream[upstream.index("static int check_file_and_enable_verity("):
                            upstream.index("#endif /* !CONFIG_SECURITY_CODE_SIGN */") + len("#endif /* !CONFIG_SECURITY_CODE_SIGN */")]
    enable.write_text(prefix + declarations + "\n\n" + upstream[upstream.index("static int enable_verity("):])
    replace(enable, "build_merkle_tree(filp, &params, desc->root_hash, desc->data_size)",
            "build_merkle_tree(filp, &params, desc->root_hash)")
    replace(enable, "struct inode *inode = file_inode(filp);\n\tstruct fsverity_enable_arg arg;",
            "struct fsverity_enable_arg arg;")
    replace(enable, '#include "fsverity_private.h"', '#include "fsverity_private.h"\n'
            '#include <linux/code_sign.h>')
    with (verity / "Makefile").open("a") as out:
        out.write("\nccflags-y += -DCONFIG_SECURITY_CODE_SIGN\n")
    with enable.open("a") as out:
        out.write("\n" + verity_checks())
    replace(enable, "int algo_index;", "struct fsverity_hash_alg *alg;")
    data = enable.read_text()
    start = data.index("algo_index = desc->hash_algorithm;")
    end = data.index("if (copy_from_user(desc->root_hash", start)
    replace(enable, data[start:end], """alg = fsverity_get_hash_alg(inode, desc->hash_algorithm);
	if (IS_ERR(alg))
		return PTR_ERR(alg);

	""")
    replace(enable, "fsverity_hash_algs[algo_index].digest_size", "alg->digest_size")
    replace(enable, "if (arg.tree_offset % arg.block_size != 0)",
            "if (!arg.block_size || arg.tree_offset % arg.block_size != 0)")
    replace(enable, "if (arg.pgtypeinfo_off >", "if (arg.pgtypeinfo_size / 8 > arg.data_size ||\n"
            "\t    arg.pgtypeinfo_off >")
    replace(enable, "if (inode->i_size < tree_offset + params->tree_size)",
            "if (tree_offset > inode->i_size || params->tree_size > inode->i_size - tree_offset)")
    replace(enable, "/* Prepare the Merkle tree parameters */", """if (desc_size < sizeof(*desc) ||
	    le32_to_cpu(desc->sig_size) != desc_size - sizeof(*desc) ||
	    desc->version != 1 || desc->salt_size > sizeof(desc->salt) ||
	    code_sign_check_descriptor_hook(inode, desc) < 0)
		return -EINVAL;

	/* Prepare the Merkle tree parameters */""")
    for path in (verity / "open.c", verity / "fsverity_private.h"):
        data = path.read_text()
        start = data.index("int fsverity_init_merkle_tree_params(")
        proto = data[start:data.index(")", start)]
        replace(path, proto, proto + ", u64 data_size")
    op = verity / "open.c"
    replace(op, "blocks = ((u64)inode->i_size +", "blocks = (data_size +")
    replace(op, "desc->salt, desc->salt_size);", "desc->salt, desc->salt_size, le64_to_cpu(desc->data_size));")
    replace(op, "if (memchr_inv(desc->__reserved,", "if (!CONST_CAST_CODE_SIGN_DESC(desc)->cs_version &&\n"
            "\t    memchr_inv(desc->__reserved,")
    # Partial-file mappings require additional VM enforcement before deployment.
    # Retain GKI full-file checks on this compile-only branch.
    replace(enable, "if (desc_size < sizeof(*desc) ||",
            "if (desc_size < sizeof(*desc) || le64_to_cpu(desc->data_size) != inode->i_size ||")


def prepare(src, linux):
    driver = src / "fs/code_sign"
    shutil.copytree(linux / "common_modules/code_sign", driver)
    port_developer(driver, linux)
    ioctl = driver / "code_sign_ioctl.c"
    replace(ioctl, "NULL, AVC_STRICT);", "NULL);")
    replace(ioctl, "copy_from_user(&info, args,", "copy_from_user(&info, (void __user *)args,")
    replace(driver / "verify_cert_chain.c", "sinfo->index, cert->id, sinfo->sig->auth_ids[0]);",
            "sinfo->index);")
    replace(driver / "code_sign_ext.c", "full_name_hash(cs_salt,",
            "full_name_hash((const void *)(unsigned long)cs_salt,")
    old = linux / "linux-5.10"
    new = linux / "linux-6.6"
    port_verity(src, new)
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
    # Keep the GKI enum OID unchanged. Only the private PKCS#7 parser needs
    # the OHOS owner attribute. DER value octets for 1.3.6.1.4.1.2011.2.376.1.4.1.
    registry = (old / "include/linux/oid_registry.h").read_text()
    if not any("OID_ownerid," in line and "/* 1.3.6.1.4.1.2011.2.376.1.4.1 */" in line
               for line in registry.splitlines()):
        raise ValueError("unexpected owner attribute")
    replace(src / parser, "enum OID\tlast_oid;", "bool last_ownerid;\n\tenum OID\tlast_oid;")
    replace(src / parser, "ctx->last_oid = look_up_OID(value, vlen);", """static const u8 owner_oid[] = {
		0x2b, 0x06, 0x01, 0x04, 0x01, 0x8f, 0x5b, 0x02, 0x82, 0x78, 0x01, 0x04, 0x01
	};
	ctx->last_oid = look_up_OID(value, vlen);
	ctx->last_ownerid = vlen == sizeof(owner_oid) && !memcmp(value, owner_oid, vlen);
	if (ctx->last_ownerid)
		return 0;""")
    anchor = "switch (ctx->last_oid) {\n\tcase OID_contentType:"
    replace(src / parser, anchor, owner.replace("\tcase OID_ownerid:", "if (ctx->last_ownerid) {")
            + "\t}\n\t" + anchor)
    replace(src / parser.with_suffix(".h"), "\tconst void\t*authattrs;",
            "\tconst void\t*authattrs;\n#define sinfo_has_owner_identifier 6\n"
            "\tconst char *ownerid;\n\tunsigned ownerid_len;")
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
    replace(op, "if (desc->version != 1) {", "if (code_sign_check_descriptor_hook(inode, desc) < 0)\n"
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
    # The optional full link checks GKI compatibility. No device image is packaged.
    with (src / "fs/Makefile").open("a") as out:
        out.write("\nobj-y += code_sign/\n")
    with (src / "fs/verity/Makefile").open("a") as out:
        out.write("\nccflags-y += -I$(srctree)/fs/verity\n")


def main(gki, ohos, link_dir=None):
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
    if link_dir is not None:
        link_dir.mkdir(mode=0o700)
    workspace = (nullcontext(link_dir) if link_dir is not None else
                 tempfile.TemporaryDirectory(prefix="cs-check-", dir=Path.cwd()))
    with workspace as tmp:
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
        sdk = ohos / "prebuilts/ohos-sdk/linux/26.0.0/native"
        cxx = [sdk / "llvm/bin/clang++", "-target", "aarch64-linux-ohos",
               "--sysroot=" + str(sdk / "sysroot"), "-std=c++17", "-I", userspace,
               "-x", "c++", "-fsyntax-only", "-"]
        subprocess.run(cxx, input='#include <sys/ioctl.h>\n#include <cstddef>\n#include "cert_path.h"\n'
                       + abi_checks(False), text=True, check=True)
        for header in (linux / "patches/linux-6.6/prebuilts/usr/include/linux/fsverity.h",
                       sdk / "sysroot/usr/include/linux/fsverity.h"):
            subprocess.run(cxx, input=f'#include "{header}"\n' + verity_checks(), text=True, check=True)
        make = ["make", "-s", "-C", src, f"O={obj}", "-j16"]
        subprocess.run(make + ["olddefconfig"], check=True)
        subprocess.run(make + ["CONFIG_SECURITY_CODE_SIGN=y", "fs/code_sign/",
                               "fs/verity/", "fs/f2fs/file.o", "crypto/asymmetric_keys/pkcs7_parser.o",
                               "security/selinux/"], check=True)
        for name in ("code_sign_misc", "code_sign_ioctl",
                     "code_sign_ext", "verify_cert_chain", "code_sign_elf", "dsmm_developer"):
            if not (obj / f"fs/code_sign/{name}.o").stat().st_size:
                raise ValueError(name)
        link_objects(obj)
        if link_dir is None:
            print("PASS compile and partial link only. App ID and activation support not established.")
            return
        print("Linking experimental kernel and modules for compatibility checks", flush=True)
        subprocess.run(make + ["CONFIG_SECURITY_CODE_SIGN=y", "Image.lz4", "modules"], check=True)
        if (obj / "include/config/kernel.release").read_bytes() != (gki / "obj/include/config/kernel.release").read_bytes():
            raise ValueError("kernel release changed")
        if (obj / "Module.symvers").read_bytes() != (gki / "obj/Module.symvers").read_bytes():
            raise ValueError("module symbol table changed")
        if (obj / ".config").read_bytes() != config:
            raise ValueError("kernel configuration changed")
        print("PASS kernel link and symbol table comparison only. Not for flashing.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gki", type=Path)
    parser.add_argument("ohos", type=Path)
    parser.add_argument("--link-dir", type=Path, help="new private directory for full kernel link")
    args = parser.parse_args()
    main(args.gki.resolve(), args.ohos.resolve(), args.link_dir.absolute() if args.link_dir else None)
