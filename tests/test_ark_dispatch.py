"""Exercise the candidate against a small GN-like Ninja graph, without OHOS."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ports.phone.ark import build_candidate as candidate


@unittest.skipUnless(all(shutil.which(c) for c in ('ninja', 'c++', 'patch')), 'needs native tools')
class DispatchTest(unittest.TestCase):
    def test_owner_and_isolation(self):
        diff = Path(candidate.__file__).with_name('dispatch.patch').read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            try:
                os.chdir(tmp)
                self.exercise(diff)
            finally:
                os.chdir(old)

    def exercise(self, diff):
        def put(name, text):
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            return path

        ninja = Path('prebuilts/build-tools/linux-x86/bin/ninja')
        ninja.parent.mkdir(parents=True)
        ninja.symlink_to(shutil.which('ninja'))
        put('include/ecmascript/debugger/js_debugger_manager.h', '''
#include <cstdint>
#include <utility>
int getproctid() { return 17; }
''')
        put('include/ffrt.h', 'unsigned task; unsigned ffrt_this_task_get_id() { return task; }')
        src = put('arkcompiler/toolchain/tooling/dynamic/debugger_service.cpp', '\n'*18 + '''
#include "ecmascript/debugger/js_debugger_manager.h"

namespace panda::ecmascript::tooling {
struct ProtocolHandler {
    enum class DispatchStatus { READY, DISPATCHING };
    DispatchStatus state = DispatchStatus::READY;
    int queued = 0, drained = 0;
    void DispatchCommand(int) { queued++; }
    DispatchStatus GetDispatchStatus() { return state; }
    ProtocolHandler* GetJSThreadNoCheck() { return this; }
    unsigned GetThreadId() { return 17; }
};
void receive(ProtocolHandler* handler) {
        auto vm = handler;
        int message = 0;
''' + '\n'*44 + '''        handler->DispatchCommand(std::move(message));
        if (handler->GetDispatchStatus() != ProtocolHandler::DispatchStatus::DISPATCHING) {
            // In attach mode, there is no async thread to consume the message queue.
            handler->drained++;
        }
}
}
int main() {
    using namespace panda::ecmascript::tooling;
    ProtocolHandler h;
    task = 18;
    receive(&h);
    if (h.queued != 1 || h.drained) return 1;
    task = 17;
    receive(&h);
    if (h.drained != 1) return 2;
    task = 0;
    receive(&h);
    if (h.drained != 2) return 3;
    h.state = ProtocolHandler::DispatchStatus::DISPATCHING;
    receive(&h);
    return h.queued != 4 || h.drained != 2;
}
''')
        out = Path('out/panther')
        base = put(out/'arkcompiler/toolchain/libark_tooling.so', 'baseline')
        original = src.read_bytes()
        put(out/'toolchain.ninja', '''rule cxx
  command = c++ -std=c++17 $defines $include_dirs -c $in -o $out
rule solink
  command = c++ $in -o $output_dir/libark_tooling.so && cp $output_dir/libark_tooling.so $root_out_dir/lib.unstripped/$output_dir/libark_tooling.so
''')
        obj = out/'obj/arkcompiler/toolchain/tooling'
        put(obj/'dynamic/libark_ecma_debugger_set.ninja', '''defines = -DOHOS_PLATFORM -DENABLE_FFRT_INTERFACES
include_dirs = -I../../include
build obj/debugger_service.o: cxx original.cpp
''')
        put(obj/'libark_ecma_debugger.ninja', '''defines = -DUNUSED
build arkcompiler/toolchain/libark_tooling.so ./lib.unstripped/arkcompiler/toolchain/libark_tooling.so: solink obj/debugger_service.o || obj/unused.stamp
  output_dir = arkcompiler/toolchain
''')
        with self.assertRaises(ValueError):
            candidate.build(diff)
        with patch.object(candidate, 'digest', side_effect=[
            '4525fa1718ab5054ab62cd5a3cfde38bcd6361d761d0ce43a6e86971ee08c258',
            'dfb159fc70e077f2caf4188a1777fec0a41a47fd293924da614fa85936317202',
            'test-only',
        ]):
            candidate.build(diff)
        binary, = out.glob('ark-candidate-*/libark_tooling.so')
        subprocess.run([str(binary)], check=True)
        self.assertEqual(src.read_bytes(), original)
        self.assertEqual(base.read_text(), 'baseline')
