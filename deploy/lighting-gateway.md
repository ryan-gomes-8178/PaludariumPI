# Garage lighting gateway

The dashboard and sensor collector stay on the application host. With a client configuration present, Lighting offers Garage and local radios. Garage traffic uses one mutually authenticated TLS connection per request over the private network, TCP port 18443. There is no polling of lights on startup. Remote failures never trigger local writes or automatic retries of commands.

## Private configuration

Both service accounts use ~/.config/pal-lighting/ (mode 0700). Generate a separate identity.key locally on each host with mode 0600. Use an end-entity certificate identity.crt with the correct clientAuth or serverAuth usage and the gateway IP in the server certificate's IP SAN. Exchange only the public certificates over a trusted connection as peer.crt. The TLS contexts trust only the configured peer. Check expiry with `openssl x509 -in ~/.config/pal-lighting/identity.crt -noout -enddate`. Rotate both endpoints before expiry and restart the gateway.

Use client.json on the application host with a "host" entry containing the garage host's private IPv4 address. Use server.json on the gateway with "bind" set to its private IPv4 address, "peer" set to the application host's private IPv4 address, and "fixtures" mapping exact uppercase Bluetooth addresses to "plant" or "arcadia". Place verified local Arcadia bindings in data/lighting/fixtures.json on both hosts. Keep these files out of Git.

## Service

Install the lighting package including its license under ~/.local/share/pal-lighting/lighting. Create a Python virtual environment at ~/.local/share/pal-lighting/env with Bleak and dbus-fast from lighting/requirements.txt. The service account needs BlueZ access. Install pal-lighting.service in ~/.config/systemd/user and use `systemctl --user daemon-reload` followed by `systemctl --user enable --now pal-lighting`. User lingering must be enabled for unattended boot. Update the gateway package separately when changing its protocol.

Verify with Scan nearby lights, then Import current settings or Read status & cycles. The gateway keeps native snapshots under its data/lighting directory. The dashboard host stores its own copy. The existing Fluval save path requires an explicit import through the same radio, an unchanged revision and backup before writing. Arcadia editing requires matching versions on both hosts. Upgrade the entire lighting package on the garage Pi, including arcadia.py and fluval_controls.py, before using new controls. Preserve the existing configuration, keys and data directory. Restart only the pal-lighting user service.

### Fixture editors

Scan on Garage and import the individual light. Drafts, profile copies, backup restoration and preview playback run locally. Editor saves require confirmation. The signed-in Live controls on the Plant and JungleDawn cards send mode and power commands immediately, without a second prompt. These remain in effect after closing the page. Select Auto or Professional to resume a program. Fluval sliders and P1-P4 preview a mix until Apply mix. JungleDawn Manual and On use the selected native level. Off sends level zero. A new import can replace unsaved drafts. After any uncertain result, read the device again before deciding whether another change is necessary.

* Fluval 0133 supports the active bank only. Mode switches immediately activate the stored bank. Manual power, effect, current-mix preset storage and one weekly Auto or Professional effect window are separate operations. Static channel saves replace an active effect. Some effects flash.
* Arcadia uses native device levels, not UV measurements or a universal conversion to brightness. The LED 80w and ProT5 54w bindings require exact product codes 0050 and 0036 respectively, verified factory login and all five custom slots. A 152-byte schedule needs sufficient transport capacity. Save a custom slot separately from activation. Built-in cycles are selectable but cannot be exported. Editing the active schedule may affect output immediately.
* ProT5 physical writes default to disabled. Do not set the per-fixture uvb_verified flag on the gateway until the exact model, native levels, exposure behavior and safe limits are independently validated and the owner explicitly approves. Even then the editor requires a separate UVB acknowledgement and per-save confirmation. No group writes, clock synchronization, lamp tests or password changes.

Protocol references include [LumenIZE](https://github.com/bini74/lumenize) and [fluvalble](https://github.com/MrMooreUK/fluvalble). Frame tests are simulations. They do not establish real fixture behavior.

For rollback, select the local adapter or move client.json out of the configuration directory on the dashboard host and refresh Lighting. Stop the gateway with `systemctl --user disable --now pal-lighting`. This leaves backups and native fixture schedules in place.


### Troubleshooting manual controls

The first garage connection allows 12 seconds for service discovery on both reads and changes. Only connection setup may retry. The garage operation budget is 40 seconds for a change, inside a 44-second network deadline and a 50-second worker limit. Deploy the matching gateway package before relying on these timings. The gateway logs the operation, fixture family, connection, send attempt, readback verification, disconnect errors and elapsed time to its service output.

A verified readback survives a Bluetooth disconnect error. An interrupted transaction after sending remains uncertain. Read the fixture again before deciding whether to change it. A zero manual level can persist even if the browser missed the result. Check the actual mode before leaving the fixture unattended.

### Dashboard scope

Guest cards show the last saved readings. Use Read for manual control to connect after a restart. A failed operation requires a fresh read before trying the quick controls again. No changes are queued for later delivery.

Fluval exports contain the editor bank. The five coloured bars represent programmed channel percentages, not a measured spectrum. Arcadia copies custom schedules within one browser tab and the same fixture model and role. Paste loads only the corresponding slot into a draft. JSON files are PaludariumPI exports with no claim of vendor import compatibility.

The dashboard does not manage vendor accounts, animal records, firmware, fixture passwords or full-power tests. ProT5 mode buttons edit a draft and follow the UVB restrictions above.
