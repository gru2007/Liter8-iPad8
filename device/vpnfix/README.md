# Karing and Clash Mi on the SEP-less iPad 8 port

The existing `l8localauth` fix permits the explicit no-passcode approval flow.
On iPad11,6 / 23H30, nehelper saved the VPN configuration successfully, but
karingService then received a sandbox denial reading its own App Group
`service.json` and reported that the file did not exist.

This separate repair issues a read/write sandbox extension for the existing
`group.com.nebula.karing` or `group.com.nebula.clashmi` directory. Each service
(`karingService`, `clashmiService`) consumes only its own fixed mailbox through
ElleKit; all other processes return before opening a mailbox. It does not
change app entitlements, app binaries, metadata, persona,
or authentication results. The token stays on the device, root:mobile 0640.

Provisioning installs the tweak, its filter and the issuer
(`/var/jb/usr/libexec/liter8/l8vpn-issue`) from `tweaks.list` and turns the
`vpn` switch on. Tokens last for the current boot, so `liter8 fw tweaks` finds
each installed client's app group from its container metadata and issues a new
grant after every boot. It requires the Liter8/ElleKit injection, which the same command
enables. The issuer rejects other models/builds. Disconnect and reconnect
the VPN afterwards. After reinstalling either app, run `fw tweaks` again.
The existing single-directory issuer invocation remains Karing-compatible;
`l8vpn-issue <verified-directory> clashmi` selects the separate Clash Mi mailbox.
Missing apps are skipped, duplicate groups fail, and `--check` never issues grants.

On iPad11,6 / 23H128, Clash Mi 1.0.33 first failed to save its VPN profile:
nehelper's `canEvaluatePolicy:2` returned LocalAuthentication -1000 / ACM -3,
followed by NEConfigurationErrorDomain 10 and NEVPNErrorDomain 5. Restarting
`system/com.apple.nehelper` after injection activated the existing `l8localauth`
shim; the next attempt progressed to `VpnError:file not exist .../service.json`.
The named file existed in the uniquely verified Clash Mi App Group, mobile-owned
and mode 0644. The separate Clash Mi grant addresses extension access to that
directory. `fw tweaks` now restarts nehelper once per boot when both `vpn` and
`localauth` are enabled, with a separate retryable stamp; check/disabled paths
leave it alone. It does not restart nesessionmanager or a running VPN extension.

`python3 device/liter8_tweaks.py disable vpn` removes the activation marker;
disconnect the VPN to terminate its extension and release its consumed grant. Files remain
installed but inert, so re-enabling is reversible. This is a two-client repair,
not a general fix for missing personal persona or all VPN applications.

Verified 2026-10-07: `l8vpn: ... consumed=1 pid=6655`, followed by the primary
VPN session becoming connected at 19:10:30 and Karing clearing its prior file
error. The user confirmed VPN works. Tokens/configuration contents are never
included in the repository.

Host validation: `python3 Tests/tweaks-tests.py` covers client discovery,
missing/duplicate/unsafe metadata, disabled/check activation and nehelper restart
gating/failure. `python3 Tests/vpnfix-tests.py` compiles the real consumer with
mocked identity/sandbox syscalls and checks mailbox isolation, wrong processes,
disabled mode and unsafe token files. These do not prove iOS injection or a
connected tunnel; record the device result separately. Karing repeat-connect and
next-boot behavior after this change require device verification.
