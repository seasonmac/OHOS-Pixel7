"""Confirm only a healthy, verified panther r2 on A. Defaults to read-only."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

PARTS = {
    'by-name/boot_a': 'a58df3a1aeec8c7137c668fce15273fd27b6cd30062235d6ebe45421b6913471',
    'by-name/init_boot_a': '105ecad5ca9c72cb80225cf47ce17e534c0fe772568a268b3de96e08a45571c1',
    'by-name/vbmeta_a': '1da5f20833c9bf8c65d0a46ec03c457319c52951d793e231a45631606fbf89c8',
    'dm-0': 'ada64dfd2e470ec1816e5c303a7f504c83cbb90bb71fb0df0f89252eecce3512',
    'dm-1': 'd407d3732a8a654fe7b9eeb3c8411af37ff0217a5bd9478af5dbdeb51c45aa0e',
}


WAKE_PARTS = {
    **PARTS,
    'by-name/vendor_boot_a': 'd5fe050684bee41cb03f096c130f6e9513bc6ab3cc45dec2b6b8bbd0cba12011',
    'dm-0': 'abf4fdf5cbde69423aa70e7a1f7689c5351f0848fa7699382363417dca8a3f0a',
    'dm-1': '859292c4988c5f76e346be1a37254d590245367897591e3147e6a3d142d12598',
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(target, sdk, backup, confirm, wake_pair23=False):
    def hdc(*args):
        return subprocess.check_output(['hdc', '-t', target, *args], text=True, timeout=45).strip()

    def shell(command):
        return hdc('shell', command)

    def healthy():
        require(shell('param get ohos.boot.hardware') == 'panther', 'hardware')
        require(shell("grep '^androidboot.slot_suffix ' /proc/bootconfig") ==
                'androidboot.slot_suffix = "_a"', 'not running A')
        require(shell('param get bootevent.boot.completed') == 'true', 'boot incomplete')
        require(shell('cat /sys/devices/platform/14700000.ufs/pixel/boot_lun_enabled') ==
                '0x00000001', 'boot LUN')
        require(shell('readlink /dev/block/by-name/devinfo') == '/dev/block/sdd1' and
                shell('cat /sys/class/block/sdd1/size') == '16' and
                shell("grep ^PARTNAME= /sys/class/block/sdd1/uevent") == 'PARTNAME=devinfo',
                'unexpected partition')
        for name in ('com.ohos.launcher', 'render_service'):
            require(shell('pidof ' + name).isdigit(), name)
        require(shell('test -c /dev/code_sign && echo yes') == 'yes', 'missing code_sign')
        boot = shell('cat /proc/sys/kernel/random/boot_id')
        require(re.fullmatch('[0-9a-f-]{36}', boot), 'boot ID')
        return boot

    boot_id = healthy()
    print('boot', boot_id, flush=True)
    if wake_pair23:
        if __package__:
            from .compare_kernel import check
        else:
            from compare_kernel import check
        require(check(target, Path('out/p1-kernel/r2/candidate/boot.img')), 'temporary kernel')
        require(shell('cat /sys/block/dm-0/dm/name /sys/block/dm-1/dm/name').splitlines() ==
                ['system_a', 'vendor_a'], 'unexpected partition mapping')
        require(' / ext4 ro,' in shell('cat /proc/mounts'), 'writable root')
        require(shell('sha256sum /system/lib64/libdms.z.so').split()[0] ==
                'c4db87fc2781c0a9be1ab0da9fd3e61d0524f50be5fbafb6c0183ad10ecb2586', 'wrong DMS')
        for name in ('foundation', 'composer_host', 'hdcd'):
            require(shell('pidof ' + name).isdigit(), name)
        require('Current State: AWAKE' in shell('hidumper -s PowerManagerService -a "-s"') and
                shell('cat /sys/class/backlight/panel0-backlight/bl_power') == '0', 'not awake')
        backup = backup/'wake-pair23'
    for part, expected in (WAKE_PARTS if wake_pair23 else PARTS).items():
        require(shell('sha256sum /dev/block/' + part).split()[0] == expected, part)
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp)/'confirm'
        subprocess.run([sdk/'llvm/bin/clang', '--target=aarch64-linux-ohos',
                        '--sysroot='+str(sdk/'sysroot'), '-std=c11', '-O2', '-Wall', '-Wextra',
                        '-Werror', Path(__file__).with_name('confirm.c'), '-o', binary], check=True)
        remote = shell('mktemp -d /data/local/tmp/slot.XXXXXXXX')
        require(re.fullmatch(r'/data/local/tmp/slot\.[A-Za-z0-9]{8}', remote), 'temp dir')
        try:
            hdc('file', 'send', binary, remote+'/confirm')
            require(shell('sha256sum '+remote+'/confirm').split()[0] ==
                    hashlib.sha256(binary.read_bytes()).hexdigest(), 'binary digest')
            state = shell(f'cd {remote} && chmod 700 confirm && ./confirm --check && echo OK')
            print(state, flush=True)
            require(state.endswith('OK'), 'unrecognized DevInfo')
            if 'plan=0' in state:
                return
            require('retry=2 active=1 successful=0 plan=1' in state, 'slot state')
            backup.mkdir(mode=0o700, parents=True, exist_ok=True)
            original = backup/(boot_id+'.bin')
            require(shell(f'cd {remote} && umask 077 && dd if=/dev/block/sdd1 of=before '
                          'bs=128 count=1 2>/dev/null && echo OK') == 'OK', 'read backup')
            hdc('file', 'recv', remote+'/before', Path(tmp)/'before')
            data = (Path(tmp)/'before').read_bytes()
            require(len(data) == 128 and hashlib.sha256(data).hexdigest() ==
                    shell(f'sha256sum {remote}/before').split()[0], 'backup digest')
            if not original.exists():
                with original.open('xb') as stream:
                    original.chmod(0o600)
                    stream.write(data)
            require(original.read_bytes() == data, 'prior backup differs')
            if not confirm:
                print('backup verified, no change')
                return
            require(healthy() == boot_id, 'device changed')
            result = shell(f'cd {remote} && ./confirm --confirm before && echo OK')
            print(result)
            require('readback matches exactly' in result and result.endswith('OK'), 'check device state')
        finally:
            shell(f'cd {remote} && unlink confirm; test ! -f {remote}/before || unlink {remote}/before; '
                  f'rmdir {remote}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('--sdk', type=Path, default=Path.home()/'Library/OpenHarmony/Sdk/23/native')
    parser.add_argument('--backup', type=Path, default=Path('out/p1-kernel/r2/slot'))
    parser.add_argument('--wake-pair23', action='store_true')
    parser.add_argument('--confirm', action='store_true')
    run(**vars(parser.parse_args()))
