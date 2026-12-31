// OHOS keeps Wi-Fi routes in policy tables absent from /proc/net/route.
#include <arpa/inet.h>
// SDK 23 exports sockaddr_storage through both musl and Linux UAPI.
#define sockaddr_storage kernel_sockaddr_storage
#include <linux/rtnetlink.h>
#undef sockaddr_storage
#include <net/if.h>
#include <stdint.h>
#include <string.h>

static int wlan_gateway(void)
{
    unsigned index = if_nametoindex("wlan0");
    int fd = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, NETLINK_ROUTE);
    if (!index || fd < 0) return 4;
    struct {
        struct nlmsghdr header;
        struct rtmsg route;
    } req = {
        .header = {.nlmsg_len = NLMSG_LENGTH(sizeof(struct rtmsg)),
                   .nlmsg_type = RTM_GETROUTE, .nlmsg_flags = NLM_F_REQUEST | NLM_F_DUMP,
                   .nlmsg_seq = 1},
        .route = {.rtm_family = AF_INET}
    };
    struct sockaddr_nl addr = {.nl_family = AF_NETLINK};
    if (sendto(fd, &req, req.header.nlmsg_len, 0, (struct sockaddr *)&addr, sizeof(addr)) < 0) return 5;
    struct in_addr found = {0};
    for (;;) {
        _Alignas(struct nlmsghdr) char buf[32768];
        ssize_t len = recv(fd, buf, sizeof(buf), MSG_TRUNC);
        if (len <= 0 || len > (ssize_t)sizeof(buf)) return 6;
        for (struct nlmsghdr *h = (struct nlmsghdr *)buf; NLMSG_OK(h,len); h = NLMSG_NEXT(h,len)) {
            if (h->nlmsg_seq != 1 || (h->nlmsg_flags & NLM_F_DUMP_INTR)) return 7;
            if (h->nlmsg_type == NLMSG_DONE) {
                puts(found.s_addr ? inet_ntoa(found) : "NONE");
                close(fd);
                return 0;
            }
            if (h->nlmsg_type != RTM_NEWROUTE || h->nlmsg_len < NLMSG_LENGTH(sizeof(struct rtmsg))) return 8;
            struct rtmsg *route = NLMSG_DATA(h);
            if (route->rtm_family != AF_INET || route->rtm_dst_len || route->rtm_type != RTN_UNICAST) continue;
            unsigned iface = 0;
            struct in_addr gateway = {0};
            int left = RTM_PAYLOAD(h);
            for (struct rtattr *attr = RTM_RTA(route); RTA_OK(attr,left); attr = RTA_NEXT(attr,left)) {
                if (RTA_PAYLOAD(attr) != 4) continue;
                if (attr->rta_type == RTA_OIF) memcpy(&iface, RTA_DATA(attr), sizeof(iface));
                if (attr->rta_type == RTA_GATEWAY) memcpy(&gateway, RTA_DATA(attr), sizeof(gateway));
            }
            if (iface != index || !gateway.s_addr) continue;
            if (found.s_addr && found.s_addr != gateway.s_addr) return 9;
            found = gateway;
        }
        if (len) return 10;
    }
}
