/* Fixed, separate mailboxes: one VPN must never consume the other's grant. */
#ifndef L8_VPN_CLIENTS_H
#define L8_VPN_CLIENTS_H
#include <stddef.h>
#include <string.h>
struct l8vpn_client { const char *key, *executable, *mailbox; };
static const struct l8vpn_client l8vpn_clients[] = {
    { "karing", "karingService", "/private/var/jb/etc/liter8-vpn/karing.token" },
    { "clashmi", "clashmiService", "/private/var/jb/etc/liter8-vpn/clashmi.token" },
};
static inline const struct l8vpn_client *l8vpn_client_for(const char *name, int process) {
    if (!name) return NULL;
    for (size_t i=0; i<sizeof(l8vpn_clients)/sizeof(l8vpn_clients[0]); i++) {
        const struct l8vpn_client *c=&l8vpn_clients[i];
        if (!strcmp(name, process ? c->executable : c->key)) return c;
    }
    return NULL;
}
#endif
