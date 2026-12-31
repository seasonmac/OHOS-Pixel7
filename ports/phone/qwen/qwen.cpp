#include "qwen.h"
#include "tempo.h"
#include <deque>

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cctype>
#include <cstring>
#include <memory>
#include <sstream>
#include <string>
#include <utility>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <signal.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>
#include <openssl/err.h>
#include <openssl/rand.h>
#include <openssl/sha.h>
#include <openssl/ssl.h>
#include <nlohmann/json.hpp>

namespace {
using namespace std;
using Json = nlohmann::json;
using Clock = chrono::steady_clock;
constexpr char HOST[] = "llm-akszlfnbvbh7rvr2.cn-beijing.maas.aliyuncs.com";
constexpr char PATH[] = "/api-ws/v1/realtime?model=qwen3.8-livetranslate-flash-realtime";
constexpr char ROOTS[] = "/system/etc/ssl/certs/cacert.pem";
constexpr int MAX_MESSAGE = 2 * 1024 * 1024;

struct Fd {
    int value;
    ~Fd() { if (value >= 0) close(value); }
};

string trim(const string &s)
{
    auto i = s.find_first_not_of(" \t\r");
    return i == string::npos ? "" : s.substr(i, s.find_last_not_of(" \t\r") - i + 1);
}

bool credentials(const char *path, string &key)
{
    if (!path || *path != '/') return false;
    Fd f {open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)};
    struct stat st {};
    if (f.value < 0 || fstat(f.value, &st) || !S_ISREG(st.st_mode) || st.st_uid != geteuid() ||
        (st.st_mode & 077) || st.st_size <= 0 || st.st_size > 8192) return false;
    char buf[8193];
    ssize_t n = read(f.value, buf, sizeof(buf));
    if (n != st.st_size) return false;
    istringstream input(string(buf, size_t(n)));
    OPENSSL_cleanse(buf, sizeof(buf));
    bool endpoint = false;
    string line;
    while (getline(input, line)) {
        line = trim(line);
        if (line.empty() || line[0] == '#') continue;
        auto eq = line.find('=');
        if (eq == string::npos) return false;
        auto name = trim(line.substr(0, eq)), val = trim(line.substr(eq + 1));
        if (val.size() >= 2 && (val.front() == '\'' || val.front() == '"') && val.back() == val.front())
            val = val.substr(1, val.size() - 2);
        if (name == "ENDPOINT") {
            if (endpoint || val != string("wss://") + HOST + PATH) return false;
            endpoint = true;
        } else if (name == "APIKEY") {
            if (!key.empty() || val.empty() || val.size() > 1024 ||
                val.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~+/=")
                    != string::npos) return false;
            key = val;
        }
    }
    return !key.empty();
}

int waitFor(int fd, short mode, Clock::time_point until)
{
    pollfd entry {fd, mode, 0};
    for (;;) {
        auto ms = chrono::duration_cast<chrono::milliseconds>(until - Clock::now()).count();
        if (ms < 0) return 0;
        int n = poll(&entry, 1, static_cast<int>(ms) + 1);
        if (n < 0 && errno == EINTR) continue;
        if (n > 0 && !(entry.revents & mode)) return -1;
        return n;
    }
}

int dial()
{
    addrinfo hints {}, *list = nullptr;
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_family = AF_UNSPEC;
    if (getaddrinfo(HOST, "443", &hints, &list)) return -1;
    unique_ptr<addrinfo, decltype(&freeaddrinfo)> owner(list, freeaddrinfo);
    for (auto *ai = list; ai; ai = ai->ai_next) {
        Fd fd {socket(ai->ai_family, SOCK_STREAM, ai->ai_protocol)};
        if (fd.value < 0 || fcntl(fd.value, F_SETFD, FD_CLOEXEC) || fcntl(fd.value, F_SETFL, O_NONBLOCK)) continue;
        if (connect(fd.value, ai->ai_addr, ai->ai_addrlen)) {
            if (errno != EINPROGRESS || waitFor(fd.value, POLLOUT, Clock::now()+4s) < 1) continue;
            int err = 0;
            socklen_t size = sizeof(err);
            if (getsockopt(fd.value, SOL_SOCKET, SO_ERROR, &err, &size) || err) continue;
        }
        return exchange(fd.value, -1);
    }
    return -1;
}

string encode(const unsigned char *data, int size)
{
    string out(4 * ((size + 2) / 3) + 1, 0);
    out.resize(EVP_EncodeBlock(reinterpret_cast<unsigned char *>(out.data()), data, size));
    return out;
}

string decode(const string &s)
{
    if (s.empty() || s.size() % 4 || s.size() > MAX_MESSAGE) return {};
    string pcm(s.size() / 4 * 3, 0);
    int n = EVP_DecodeBlock(reinterpret_cast<unsigned char *>(pcm.data()),
                            reinterpret_cast<const unsigned char *>(s.data()), s.size());
    if (n <= 0) return {};
    n -= (s.back() == '=') + (s[s.size()-2] == '=');
    if (n <= 0 || n % 2 || encode(reinterpret_cast<const unsigned char *>(pcm.data()), n) != s) return {};
    pcm.resize(n);
    return pcm;
}

class WebSocket {
    SSL *ssl;
    int fd;
    string wire, partial;
    bool continued = false;

    int ready(int result, Clock::time_point end)
    {
        int error = SSL_get_error(ssl, result);
        if (error != SSL_ERROR_WANT_READ && error != SSL_ERROR_WANT_WRITE) return -1;
        short want = error == SSL_ERROR_WANT_WRITE ? POLLOUT : POLLIN;
        return waitFor(fd, want, end);
    }

    bool sendAll(const string &s)
    {
        auto end = Clock::now() + 5s;
        for (size_t offset = 0; offset < s.size();) {
            ERR_clear_error();
            int n = SSL_write(ssl, s.data()+offset, s.size()-offset);
            if (n > 0) offset += n;
            else if (ready(n, end) < 1) return false;
        }
        return true;
    }

    // SSL may already contain decrypted records even when the fd isn't readable.
    int fill(Clock::time_point end)
    {
        char buf[16384];
        for (;;) {
            ERR_clear_error();
            int n = SSL_read(ssl, buf, sizeof(buf));
            if (n > 0) {
                wire.append(buf, n);
                return 1;
            }
            int rc = ready(n, end);
            if (rc < 1) return rc;
        }
    }

public:
    WebSocket(SSL *s, int socket) : ssl(s), fd(socket) {}
    bool handshake()
    {
        auto end = Clock::now() + 8s;
        for (;;) {
            ERR_clear_error();
            int n = SSL_connect(ssl);
            if (n == 1) return SSL_get_verify_result(ssl) == X509_V_OK;
            if (ready(n, end) < 1) return false;
        }
    }

    bool upgrade(const string &key, int &status)
    {
        unsigned char random[16];
        if (RAND_bytes(random, sizeof(random)) != 1) return false;
        auto nonce = encode(random, sizeof(random));
        string request = string("GET ") + PATH + " HTTP/1.1\r\nHost: " + HOST +
            "\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
            "Sec-WebSocket-Key: " + nonce + "\r\nAuthorization: Bearer " + key + "\r\n\r\n";
        bool ok = sendAll(request);
        OPENSSL_cleanse(request.data(), request.size());
        if (!ok) return false;

        auto end = Clock::now() + 8s;
        size_t cut;
        while ((cut = wire.find("\r\n\r\n")) == string::npos)
            if (wire.size() > 16384 || fill(end) < 1 || Clock::now() > end) return false;
        if (cut > 16384) return false;
        istringstream headers(wire.substr(0, cut));
        wire.erase(0, cut+4);
        string line, version;
        if (!getline(headers, line) || !(istringstream(line) >> version >> status) ||
            version != "HTTP/1.1" || status != 101) return false;
        auto challenge = nonce + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
        unsigned char digest[SHA_DIGEST_LENGTH];
        if (!SHA1(reinterpret_cast<const unsigned char *>(challenge.data()), challenge.size(), digest))
            return false;
        bool accepted = false, ws = false, conn = false;
        while (getline(headers, line)) {
            auto sep = line.find(':');
            if (sep == string::npos) return false;
            auto name = line.substr(0, sep), value = trim(line.substr(sep+1));
            auto lower = [](unsigned char c) { return tolower(c); };
            transform(name.begin(), name.end(), name.begin(), lower);
            if (name == "sec-websocket-accept") {
                if (accepted || value != encode(digest, sizeof(digest))) return false;
                accepted = true;
            } else if (name == "sec-websocket-extensions" || name == "sec-websocket-protocol") return false;
            transform(value.begin(), value.end(), value.begin(), lower);
            if (name == "upgrade") ws = value == "websocket";
            if (name == "connection") {
                istringstream tokens(value);
                string token;
                while (getline(tokens, token, ',')) if (trim(token) == "upgrade") conn = true;
            }
        }
        return accepted && ws && conn;
    }

    bool send(const string &s, int op = 1)
    {
        if (s.size() > 65535) return false;
        string packet(1, char(128 | op));
        if (s.size() >= 126) {
            packet += char(254);
            packet += char(s.size() >> 8);
            packet += char(s.size());
        } else packet += char(s.size() | 128);
        unsigned char mask[4];
        if (RAND_bytes(mask, 4) != 1) return false;
        packet.append(reinterpret_cast<const char *>(mask), 4);
        for (size_t i = 0; i < s.size(); ++i) packet += char(s[i] ^ mask[i % 4]);
        return sendAll(packet);
    }

    // Deliver one complete text message. Carry partial frames across upload ticks.
    int receive(string &message, Clock::time_point end)
    {
        for (;;) {
            if (wire.size() >= 2) {
                auto p = reinterpret_cast<const unsigned char *>(wire.data());
                int op = p[0] & 15;
                bool fin = p[0] & 128;
                uint64_t size = p[1] & 127;
                int ext = size == 127 ? 8 : size == 126 ? 2 : 0;
                if ((p[0] & 112) || (p[1] & 128) || (op >= 8 && (!fin || ext)) ||
                    (op < 8 && op != (continued ? 0 : 1)) || op > 10) return SA30_PROTOCOL;
                size_t header = 2 + ext;
                if (wire.size() >= header) {
                    if (ext) {
                        size = 0;
                        for (int i = 0; i < ext; ++i) size = size * 256 + p[i+2];
                        if (size < (ext == 2 ? 126u : 65536u)) return SA30_PROTOCOL;
                    }
                    if (size > MAX_MESSAGE || (op < 8 && size + partial.size() > MAX_MESSAGE))
                        return SA30_PROTOCOL;
                    if (wire.size() >= header + size) {
                        auto part = wire.substr(header, size);
                        wire.erase(0, header + size);
                        if (op == 8) return SA30_PROTOCOL; // closed before session.finished
                        if (op == 9 && !send(part, 10)) return SA30_NETWORK;
                        if (op < 8) {
                            partial += part;
                            continued = !fin;
                            if (fin) {
                                if (partial.empty()) return SA30_PROTOCOL;
                                message.swap(partial);
                                return SA30_OK;
                            }
                        }
                        if (Clock::now() >= end) return SA30_OK;
                        continue;
                    }
                }
            }
            int n = fill(end);
            if (n <= 0) return n ? SA30_NETWORK : SA30_OK;
            if (Clock::now() > end) return SA30_OK;
        }
    }
};

const Json &field(const Json &obj, const char *key)
{
    static const Json missing = nullptr;
    auto it = obj.find(key);
    return it == obj.end() ? missing : *it;
}

bool format(const Json &audio, const char *side, int rate)
{
    auto &fmt = field(field(audio, side), "format");
    return field(fmt, "type") == "pcm" && field(fmt, "sample_rate") == rate &&
           (!fmt.contains("channels") || field(fmt, "channels") == 1) &&
           (!fmt.contains("bits_per_sample") || field(fmt, "bits_per_sample") == 16);
}

class Speech {
    struct Turn {
        string source, translation;
        int64_t start=0, end=-1, raw=0, adjusted=0;
        vector<short> tail;
    };
    deque<Turn> turns;
    Sa30QwenWrite sink;
    Sa30TempoReport report;
    void* context;
    static string id(const Json& event,const char* key) {
        const auto& value=field(event,key);
        if(!value.is_string() || value.get_ref<const string&>().size()>256) return {};
        return value.get<string>();
    }
    bool deliver(Turn& t,int count,int64_t sourceMs,bool final) {
        const int64_t target=sourceMs*24;
        int64_t need=target-t.adjusted;
        if(!final) {
            // The final VAD boundary isn't available yet. Estimate the source
            // fraction corresponding to this prefix, retaining a correction tail.
            const int64_t prefix=t.raw-int64_t(t.tail.size())+count;
            need=min(prefix,int64_t(double(target)*prefix/t.raw))-t.adjusted;
        }
        if(sourceMs<=0) need=count;
        const int length=int(clamp<int64_t>(need,count*2/5,final ? count*3/2 : count));
        vector<short> block(t.tail.begin(),t.tail.begin()+count);
        auto pcm=sa30::stretch(block,length);
        if(!pcm.empty() && sink(context,reinterpret_cast<const unsigned char*>(pcm.data()),int(pcm.size()*2))) return false;
        t.adjusted+=pcm.size();
        t.tail.erase(t.tail.begin(),t.tail.begin()+count);
        report(context,sourceMs,(t.raw-int64_t(t.tail.size()))/24,t.adjusted/24,final);
        return true;
    }
    bool finish(Turn& t) {
        if(!t.raw) return true;
        return deliver(t,int(t.tail.size()),t.end>t.start ? t.end-t.start : 0,true);
    }
public:
    Speech(Sa30QwenWrite write,Sa30TempoReport timing,void* ctx):sink(write),report(timing),context(ctx){}
    bool event(const Json& e,const Json& type) {
        if(!report) return true;
        if(type=="input_audio_buffer.speech_started") {
            auto key=id(e,"item_id");
            auto& a=field(e,"audio_start_ms");
            if(key.empty() || !a.is_number_integer() || a<0 || a>INT32_MAX) return true;
            if(turns.size()==8) {
                if(!finish(turns.front())) return false;
                turns.pop_front();
            }
            turns.emplace_back();
            turns.back().source=key;
            turns.back().start=a.get<int64_t>();
        } else if(type=="conversation.item.created") {
            const auto& item=field(e,"item");
            auto prev=id(e,"previous_item_id");
            if(field(item,"role")=="assistant")
                for(auto& t:turns) if(t.source==prev) t.translation=id(item,"id");
        } else if(type=="input_audio_buffer.speech_stopped") {
            auto key=id(e,"item_id");
            auto& end=field(e,"audio_end_ms");
            for(auto& t:turns) if(t.source==key && end.is_number_integer() && end>t.start && end<=INT32_MAX)
                t.end=end.get<int64_t>();
        } else if(type=="response.audio.done") {
            auto key=id(e,"item_id");
            for(auto it=turns.begin();it!=turns.end();++it) {
                if(!key.empty() && it->translation==key) {
                    if(!finish(*it)) return false;
                    turns.erase(it);
                    break;
                }
            }
        } else if(type=="session.finished") {
            for(auto& t:turns) if(!finish(t)) return false;
            turns.clear();
        }
        return true;
    }
    bool audio(const Json& e,const string& pcm,int64_t sentMs) {
        auto key=id(e,"item_id");
        for(auto& t:turns) if(!key.empty() && t.translation==key) {
            auto offset=t.tail.size();
            t.tail.resize(offset+pcm.size()/2);
            memcpy(t.tail.data()+offset,pcm.data(),pcm.size());
            t.raw+=pcm.size()/2;
            auto duration=max<int64_t>(0,(t.end>=0 ? t.end : sentMs)-t.start);
            while(t.tail.size()>=36000)
                if(!deliver(t,12000,duration,false)) return false;
            return true;
        }
        return sink(context,reinterpret_cast<const unsigned char*>(pcm.data()),int(pcm.size()))==0;
    }
};

int stream(WebSocket &ws, Sa30QwenRead source, Sa30QwenWrite sink, void *opaque, Sa30QwenStats &stats, Sa30TempoReport report)
{
    Speech speech(sink,report,opaque);
    constexpr char update[] = R"({"type":"session.update","session":{"input_modalities":["audio"],)"
                              R"("output_modalities":["text","audio"],"audio":{"input":{"format":{"type":"pcm",)"
                              R"("sample_rate":16000}}},"translation":{"language":"en"}}})";
    if (!ws.send(update)) return SA30_NETWORK;
    bool ready = false, finishing = false;
    auto start = Clock::now(), deadline = start + 10s;
    for (;;) {
        if (Clock::now() >= deadline) return SA30_TIMEOUT;
        bool sent = false;
        if (ready && !finishing) {
            unsigned char input[3200];
            int n = source(opaque, input, sizeof(input));
            if (n < -1) return SA30_CANCEL;
            if (n == -1) {
                if (!stats.input_bytes) return SA30_NO_AUDIO;
                if (!ws.send(R"({"type":"session.finish"})")) return SA30_NETWORK;
                finishing = true;
                deadline = Clock::now() + 15s;
            } else if (n > 0) {
                if (n % 2 || n > int(sizeof(input))) return SA30_PCM;
                if (!stats.input_bytes) start = Clock::now();
                auto event = R"({"type":"input_audio_buffer.append","audio":")" + encode(input, n) + "\"}";
                if (!ws.send(event)) return SA30_NETWORK;
                stats.input_bytes += n;
                sent = true;
                deadline = Clock::now() + 60s;
            }
        }
        string message;
        int rc = ws.receive(message, Clock::now() + (sent ? 0ms : 10ms));
        if (rc) return rc;
        if (message.empty()) continue;
        auto event = Json::parse(message, [](int depth, Json::parse_event_t, Json &) {
            return depth < 64;
        }, false);
        auto &type = field(event, "type");
        if (type == "error" || (!type.is_string() && event.contains("code"))) return SA30_SERVICE;
        if (!type.is_string()) return SA30_PROTOCOL;
        if(!speech.event(event,type)) return SA30_CANCEL;
        if (type == "session.updated") {
            if (ready) return SA30_PROTOCOL;
            auto &session = field(event, "session");
            auto &audio = field(session, "audio");
            if (!format(audio, "input", 16000) || !format(audio, "output", 24000) ||
                field(field(session, "translation"), "language") != "en") return SA30_PCM;
            ready = true;
            deadline = Clock::now() + 60s;
        } else if (type == "response.audio.delta") {
            if (!stats.input_bytes) return SA30_PROTOCOL;
            auto &delta = field(event, "delta");
            if (!delta.is_string()) return SA30_PCM;
            auto pcm = decode(delta.get_ref<const string &>());
            if (pcm.empty()) return SA30_PCM;
            auto elapsed = chrono::duration_cast<chrono::milliseconds>(Clock::now() - start).count();
            if (!speech.audio(event,pcm,stats.input_bytes/32))
                return SA30_CANCEL;
            if (!stats.output_bytes) stats.first_packet_ms = elapsed;
            stats.output_bytes += pcm.size();
        } else if (type == "session.finished") {
            if (!finishing) return SA30_PROTOCOL;
            ws.send(string("\x03\xe8", 2), 8);
            return stats.output_bytes ? SA30_OK : SA30_NO_AUDIO;
        }
    }
}

int connected(int fd, const char *roots, const string &token, Sa30QwenRead source,
              Sa30QwenWrite sink, void *opaque, Sa30QwenStats &stats, Sa30TempoReport report)
{
    if (fcntl(fd, F_SETFL, O_NONBLOCK)) return SA30_NETWORK;
    unique_ptr<SSL_CTX, decltype(&SSL_CTX_free)> ctx(SSL_CTX_new(TLS_client_method()), SSL_CTX_free);
    if (!ctx || !SSL_CTX_set_min_proto_version(ctx.get(), TLS1_2_VERSION) ||
        !SSL_CTX_load_verify_locations(ctx.get(), roots, nullptr)) return SA30_TLS;
    SSL_CTX_set_verify(ctx.get(), SSL_VERIFY_PEER, nullptr);
    unique_ptr<SSL, decltype(&SSL_free)> ssl(SSL_new(ctx.get()), SSL_free);
    if (!ssl || !SSL_set_fd(ssl.get(), fd) || !SSL_set_tlsext_host_name(ssl.get(), HOST) ||
        !SSL_set1_host(ssl.get(), HOST)) return SA30_TLS;
    WebSocket ws(ssl.get(), fd);
    if (!ws.handshake()) return SA30_TLS;
    stats.tls_verified = 1;
    if (!source) return SA30_OK;
    if (!ws.upgrade(token, stats.http_status)) return SA30_UPGRADE;
    return stream(ws, source, sink, opaque, stats,report);
}

int run(const string &key, Sa30QwenRead source, Sa30QwenWrite sink, void *opaque, Sa30QwenStats &stats,
        Sa30TempoReport report=nullptr)
{
    Fd socket {dial()};
    if (socket.value < 0) return SA30_NETWORK;
#ifdef SO_NOSIGPIPE
    int enable = 1;
    if (setsockopt(socket.value, SOL_SOCKET, SO_NOSIGPIPE, &enable, sizeof(enable))) return SA30_NETWORK;
    return connected(socket.value, ROOTS, key, source, sink, opaque, stats,report);
#else
    // Never change the SA's process-wide signal handler.
    sigset_t set, old, pending;
    sigemptyset(&set);
    sigaddset(&set, SIGPIPE);
    if (pthread_sigmask(SIG_BLOCK, &set, &old)) return SA30_NETWORK;
    sigpending(&pending);
    int rc = connected(socket.value, ROOTS, key, source, sink, opaque, stats,report);
    if (!sigismember(&pending, SIGPIPE)) {
        timespec now {};
        sigtimedwait(&set, nullptr, &now);
    }
    pthread_sigmask(SIG_SETMASK, &old, nullptr);
    return rc;
#endif
}
} // namespace

int sa30_qwen_check_tls(void)
{
    Sa30QwenStats stats {};
    return run({}, nullptr, nullptr, nullptr, stats);
}

int sa30_qwen_run(const char *path, Sa30QwenRead source, Sa30QwenWrite sink,
                  void *opaque, Sa30QwenStats *stats)
{
    return sa30_qwen_run_paced(path,source,sink,opaque,stats,nullptr);
}

int sa30_qwen_run_paced(const char *path, Sa30QwenRead source, Sa30QwenWrite sink,
                        void *opaque, Sa30QwenStats *stats,Sa30TempoReport report)
{
    if (!stats) return SA30_CONFIG;
    *stats = {0, 0, -1, 0, 0};
    string key;
    if (!source || !sink || !credentials(path, key)) return SA30_CONFIG;
    int rc = run(key, source, sink, opaque, *stats,report);
    OPENSSL_cleanse(key.data(), key.size());
    return rc;
}
