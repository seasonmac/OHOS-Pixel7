// One private socket pair. No external debugger, listener, or other VM.
#include "ecmascript/napi/include/jsnapi.h"
#include "debugger_service.h"
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <mutex>
#include <sys/socket.h>
#include <unistd.h>

using namespace panda::ecmascript::tooling;
using namespace std::chrono_literals;
using Api = panda::JSNApi;

static bool handshake(int peer)
{
    const char request[] = "GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\n"
        "Connection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n";
    if (write(peer, request, sizeof(request)-1) != sizeof(request)-1) return false;
    std::string result;
    while (result.size() < 2048) {
        char c;
        if (read(peer,&c,1) != 1) return false;
        result += c;
        if (result.find("\r\n\r\n") != std::string::npos) return result.find(" 101 ") != std::string::npos;
    }
    return false;
}

static bool receive(int fd, std::string &reply)
{
    uint8_t header[2];
    if (recv(fd,header,2,MSG_WAITALL) != 2 || header[0] != 0x81 || header[1] > 126) return false;
    size_t size = header[1];
    if (size == 126) {
        if (recv(fd,header,2,MSG_WAITALL) != 2) return false;
        size = header[0]*256U + header[1];
    }
    reply.resize(size);
    return size && recv(fd,reply.data(),size,MSG_WAITALL) == static_cast<ssize_t>(size);
}

int main(int argc, char **argv)
{
    setbuf(stdout,nullptr);
    alarm(20);
    Dl_info info {};
    if (argc != 3 || !dladdr(reinterpret_cast<void *>(OnMessage), &info) ||
        !info.dli_fname || std::string(info.dli_fname) != argv[1]) return 1;
    printf("mapped %s\n", info.dli_fname);
    const bool control = std::string(argv[2]) == "control";
    if (control != (std::string(argv[1]) == "/system/lib64/platformsdk/libark_tooling.so")) return 1;
    int pair[2];
    if (socketpair(AF_UNIX,SOCK_STREAM,0,pair)) return 2;
    const int peer = pair[0], owner = getproctid();
    std::mutex mutex;
    std::condition_variable posted;
    std::function<void()> pending;
    bool closing = false;
    int sender = 0;
    Api::DebuggerPostTask post = [&](std::function<void()> &&task) {
        std::lock_guard<std::mutex> lock(mutex);
        if (closing) return;
        sender = getproctid();
        pending = std::move(task);
        posted.notify_one();
    };
    panda::RuntimeOption opts;
    auto vm = Api::CreateJSVM(opts);
    Api::DebugOption debug {"libark_inspector.z.so", false};
    if (!vm || !Api::NotifyDebugMode(owner,vm,debug,0,post,true)) return 3;
    puts("registered");
    if (!Api::StartDebuggerForSocketPair(owner,pair[1]) || !handshake(peer)) return 4;
    puts("connected");
    std::string reply;
    auto command = [&](int id, std::string body) {
        if (body.size() >= 126) return false;
        // Fixed test frames travel only between the two ends of this local pair.
        uint8_t frame[132] = {0x81, static_cast<uint8_t>(0x80 | body.size()), 1, 2, 3, 4};
        for (size_t i=0;i<body.size();i++) frame[6+i] = body[i] ^ frame[2+i%4];
        if (write(peer,frame,6+body.size()) != static_cast<ssize_t>(6+body.size())) return false;
        if (control) {
            // Never start the profiler on a baseline with the known crash.
            if (id != 1 || !receive(peer,reply)) return false;
            std::lock_guard<std::mutex> lock(mutex);
            printf("baseline owner=%d status=%d posted=%d\n",owner,GetDispatchStatus(vm),bool(pending));
            return GetDispatchStatus(vm)==2 && !pending && reply.find("\"protocols\"")!=std::string::npos;
        }
        std::unique_lock<std::mutex> lock(mutex);
        if (!posted.wait_for(lock,3s,[&]{return bool(pending);})) {
            printf("no task id=%d status=%d\n",id,GetDispatchStatus(vm));
            return false;
        }
        auto task = std::move(pending);
        pending = nullptr;
        int from = sender;
        lock.unlock();
        int queued = GetDispatchStatus(vm);
        printf("id=%d owner=%d sender=%d queued=%d\n",id,owner,from,queued);
        if (from == owner || queued != 0 || getproctid()!=owner) return false;
        task();
        int status = GetDispatchStatus(vm);
        if (status != 2 || !receive(peer,reply)) return false;
        printf("status=%d responder=%d bytes=%zu\n",status,getproctid(),reply.size());
        return reply.find("\"id\":"+std::to_string(id)+",") != std::string::npos &&
               reply.find("\"error\"") == std::string::npos;
    };
    bool ok = command(1,R"({"id":1,"method":"Profiler.enable","params":{}})") &&
              (control || (command(2,R"({"id":2,"method":"Profiler.setSamplingInterval","params":{"interval":500}})") &&
              command(3,R"({"id":3,"method":"Profiler.start","params":{}})")));
    if (ok && !control) {
        {
            panda::LocalScope scope(vm);
            ok = Api::Execute(vm,std::string(argv[2]),"_GLOBAL::func_main_0");
        }
        printf("executed=%d\n",ok);
        ok = command(4,R"({"id":4,"method":"Profiler.stop","params":{}})") && ok;
        if (ok) {
            FILE *file = fopen("profile.json","wx");
            ok = file && fwrite(reply.data(),1,reply.size(),file)==reply.size();
            if (file && fclose(file)) ok=false;
        }
    }
    // Inspector owns the callable's vtable. End its lifetime before dlclose.
    {
        std::lock_guard<std::mutex> lock(mutex);
        closing = true;
        pending = nullptr;
    }
    // Keep the peer open while Inspector sends its WebSocket close frame.
    if (!Api::StopDebugger(vm)) ok=false;
    close(peer);
    puts("detached");
    Api::DestroyJSVM(vm);
    puts("destroyed");
    return ok ? 0 : 5;
}
