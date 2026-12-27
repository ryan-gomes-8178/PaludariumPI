# Recover one WeMo plug

Run from the application root using its virtual environment. On a separate provisioning
machine use Python 3.10+ with pywemo==2.1.2 and OpenSSL on PATH. Keep management
on an independent connection. The tool never resets or switches a relay.

1. Run `python contrib/wemo_recovery.py` on the local subnet. If discovery fails,
   use `--ip ADDRESS` with a DHCP lease. Record the model, firmware, MAC and
   state (0 off, 1 on, 8 standby). Filter discovery with `--mac MAC`.
2. Confirm model and firmware support before any Wi-Fi reset. Check that the
   appliance can tolerate downtime. Join only that plug's setup AP, inspect its
   address and MAC again, then run
   `python contrib/wemo_recovery.py --ip SETUP_IP --mac MAC --setup SSID`.
   Use a trusted 2.4 GHz WPA2/AES network. Enter the password at the hidden prompt.
   If setup times out, check the router before retrying.
3. Verify the station on the target SSID in the router, back up router settings
   and reserve its DHCP address. Setup submission alone does not prove association.
   From the application host run
   `python contrib/wemo_recovery.py --ip RESERVED_IP --mac MAC`.
   Require a fresh state read and matching identity.
4. During a safe maintenance window with the application stopped, repeat the
   previous command with `--configure data/terrariumpi.db`. This backs up SQLite
   beside the database and updates only the address for the existing MAC-derived
   WeMo relay ID. Protect the backup as sensitive data. If the ID differs, investigate
   the original mapping before proceeding. Restart the service and verify the
   same appliance and state in the application. If necessary restore the backup
   with SQLite's .restore while stopped.
