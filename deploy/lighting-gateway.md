# Garage lighting gateway

The dashboard and sensor collector stay on the application host. With a client configuration present, Lighting offers Garage and local radios. Garage traffic uses one mutually authenticated TLS connection per request over the private network, TCP port 18443. There is no polling of lights on startup. Remote failures never trigger local writes or automatic retries of commands.

## Private configuration

Both service accounts use ~/.config/pal-lighting/ (mode 0700). Generate a separate identity.key locally on each host with mode 0600. Use an end-entity certificate identity.crt with the correct clientAuth or serverAuth usage and the gateway IP in the server certificate's IP SAN. Exchange only the public certificates over a trusted connection as peer.crt. The TLS contexts trust only the configured peer. Check expiry with `openssl x509 -in ~/.config/pal-lighting/identity.crt -noout -enddate`. Rotate both endpoints before expiry and restart the gateway.

Use client.json on the application host with a "host" entry containing the garage host's private IPv4 address. Use server.json on the gateway with "bind" set to its private IPv4 address, "peer" set to the application host's private IPv4 address, and "fixtures" mapping exact uppercase Bluetooth addresses to "plant" or "arcadia". Place verified local Arcadia bindings in data/lighting/fixtures.json on both hosts. Keep these files out of Git.

## Service

Install the lighting package including its license under ~/.local/share/pal-lighting/lighting. Create a Python virtual environment at ~/.local/share/pal-lighting/env with Bleak and dbus-fast from lighting/requirements.txt. The service account needs BlueZ access. Install pal-lighting.service in ~/.config/systemd/user and use `systemctl --user daemon-reload` followed by `systemctl --user enable --now pal-lighting`. User lingering must be enabled for unattended boot. Update the gateway package separately when changing its protocol.

Verify with Scan nearby lights, then Import current settings or Read status & cycles. The gateway keeps native snapshots under its data/lighting directory. The dashboard host stores its own copy. The existing Fluval save path requires an explicit import through the same radio, an unchanged revision and backup before writing. Arcadia writes remain locked.

For rollback, select the local adapter or move client.json out of the configuration directory on the dashboard host and refresh Lighting. Stop the gateway with `systemctl --user disable --now pal-lighting`. This leaves backups and native fixture schedules in place.
