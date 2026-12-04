"""NetworkManager's system bus API. Credentials only travel in the activation request."""
import ipaddress
import os
import subprocess
import pwd
from time import monotonic, sleep
from uuid import uuid4

SERVICE = "org.freedesktop.NetworkManager"
ROOT = "/org/freedesktop/NetworkManager"
SETTINGS = ROOT + "/Settings"
DEVICE = SERVICE + ".Device"
WIRELESS = DEVICE + ".Wireless"
ACTIVE = SERVICE + ".Connection.Active"
PROFILE = SERVICE + ".Settings.Connection"
WIFI = "802-11-wireless"
SECURITY = WIFI + "-security"


def security(flags, wpa, rsn):
    methods = wpa | rsn
    if methods & 0x200 or methods & 0x2000:
        return "Enterprise"
    if methods & 0x400:
        return "WPA3"
    if methods & 0x100:
        return "WPA2" if rsn & 0x100 else "WPA"
    if methods & (0x800 | 0x1000):
        return "Enhanced open"
    return "Legacy" if flags & 1 else "Open"


class Network:
    def __init__(self):
        import dbus
        self.dbus = dbus
        self.bus = dbus.SystemBus(private=True)

    def close(self):
        self.bus.close()

    def interface(self, path, name):
        return self.dbus.Interface(self.bus.get_object(SERVICE, path, introspect=False), name)

    def props(self, path, name):
        return self.interface(path, "org.freedesktop.DBus.Properties").GetAll(name, timeout=4)

    def devices(self):
        return [(str(p), self.props(p, DEVICE)) for p in self.interface(ROOT, SERVICE).GetDevices(timeout=4)]

    def status(self):
        manager = self.props(ROOT, SERVICE)
        result = dict(wifi="", wired="", connected="", wireless_connected=False, signal=None,
                      name="", carrier=False, wired_connected=False,
                      enabled=bool(manager["WirelessEnabled"]), hardware=bool(manager["WirelessHardwareEnabled"]))
        result["addresses"] = []
        result["ipv6"] = []
        for path, d in self.devices():
            if not d["Managed"]:
                continue
            connected = int(d["State"]) == 100
            if connected and int(d["DeviceType"]) in (1, 2):
                for family, field in ((4, "addresses"), (6, "ipv6")):
                    config = f"Ip{family}Config"
                    ip = str(d.get(config, "/"))
                    if ip != "/":
                        for entry in self.props(ip, f"{SERVICE}.IP{family}Config").get("AddressData", ()):
                            if entry.get("address"):
                                result[field].append((str(d["Interface"]), str(entry["address"])))
            if int(d["DeviceType"]) == 1:
                carrier = bool(self.props(path, DEVICE + ".Wired")["Carrier"])
                if not result["wired"] or (carrier and not result["carrier"]) or connected:
                    result.update(wired=path, carrier=carrier, wired_connected=connected)
            elif int(d["DeviceType"]) == 2 and (not result["wifi"] or connected):
                result.update(wifi=path, wireless_connected=connected, name="", signal=None)
                ap = self.props(path, WIRELESS)["ActiveAccessPoint"] if connected else "/"
                if str(ap) != "/":
                    try:
                        attrs = self.props(ap, SERVICE + ".AccessPoint")
                    except self.dbus.DBusException as error:
                        if not error.get_dbus_name().endswith(("UnknownObject", "UnknownMethod")):
                            raise
                    else:
                        result.update(signal=int(attrs["Strength"]), name=bytes(attrs["Ssid"]).decode(errors="replace"))
        result["connected"] = "Ethernet" if result["wired_connected"] else "Wi-Fi" if result["wireless_connected"] else ""
        return result

    def scan(self, device):
        iface = self.interface(device, WIRELESS)
        before = self.props(device, WIRELESS)["LastScan"]
        try:
            iface.RequestScan(self.dbus.Dictionary({}, signature="sv"), timeout=5)
        except self.dbus.DBusException as exc:
            # NetworkManager rate-limits rescans while cached BSS data is available.
            if not str(exc.get_dbus_name()).endswith("NotAllowed") or not iface.GetAccessPoints(timeout=4):
                raise
        else:
            until = monotonic() + 8
            while monotonic() < until and self.props(device, WIRELESS)["LastScan"] == before:
                sleep(0.25)
        networks = {}
        for path in iface.GetAccessPoints(timeout=4):
            try:
                p = self.props(path, SERVICE + ".AccessPoint")
            except self.dbus.DBusException as exc:
                if exc.get_dbus_name().endswith("UnknownMethod") or exc.get_dbus_name().endswith("UnknownObject"):
                    continue
                raise
            ssid = bytes(p["Ssid"])
            if not ssid:
                continue
            mode = security(int(p["Flags"]), int(p["WpaFlags"]), int(p["RsnFlags"]))
            strength = int(p["Strength"])
            key = (ssid, mode)
            if key not in networks or networks[key][0] < strength:
                networks[key] = (strength, str(path))
        return sorted([(ssid, mode, strength, path) for (ssid, mode), (strength, path) in networks.items()],
                      key=lambda row: -row[2])

    def profiles(self):
        result = []
        for path in self.interface(SETTINGS, SERVICE + ".Settings").ListConnections(timeout=5):
            if int(self.props(path, PROFILE).get("Flags", 0)) & (1 | 4 | 8):
                continue
            s = self.interface(path, PROFILE).GetSettings(timeout=4)
            c = s["connection"]
            if c["type"] not in (WIFI, "802-3-ethernet"):
                continue
            result.append((str(path), str(c["id"]), str(c["type"]), bytes(s.get(WIFI, {}).get("ssid", []))))
        return result

    def wired_up(self, device):
        available = {str(path) for path in self.props(device, DEVICE).get("AvailableConnections", ())}
        saved = next((p[0] for p in self.profiles() if p[2] == "802-3-ethernet" and p[0] in available), None)
        if saved:
            self.activate(saved, device)
        else:
            self.join(device, remember=True)

    def ipv4(self, profile):
        settings = self.interface(profile, PROFILE).GetSettings(timeout=5)
        v4 = settings.get("ipv4", {})
        addresses = [f'{v["address"]}/{v["prefix"]}' for v in v4.get("address-data", ())]
        # Read all configured addresses. Editing must preserve a multi-address profile.
        dns = [str(a["address"]) for a in v4.get("dns-data", ()) if "address" in a]
        if not dns and v4.get("dns"):
            import socket
            import struct
            dns = [socket.inet_ntoa(struct.pack("=I", int(a))) for a in v4["dns"]]
        return str(v4.get("method", "auto")), ", ".join(addresses), str(v4.get("gateway", "")), ", ".join(dns)

    def configure_ipv4(self, profile, manual, addresses, gateway, dns):
        data = self.interface(profile, PROFILE).GetSettings(timeout=5)
        try:
            addresses = ",".join(str(ipaddress.IPv4Interface(a.strip())) for a in addresses.split(",") if a.strip()) if manual else ""
            gateway = str(ipaddress.IPv4Address(gateway.strip())) if manual and gateway.strip() else ""
            dns = ",".join(str(ipaddress.IPv4Address(a.strip())) for a in dns.split(",") if a.strip())
        except ValueError:
            raise ValueError("Enter valid IPv4 addresses. Include a prefix length for each interface address.") from None
        if manual and not addresses:
            raise ValueError("Enter an IPv4 address and prefix, for example 192.168.1.20/24.")
        # Modify only these settings in one transaction. NetworkManager retains other
        # profile settings, including credentials which are never requested here.
        cmd = ["nmcli", "--wait", "10", "connection", "modify", "uuid", str(data["connection"]["uuid"]),
               "ipv4.method", "manual" if manual else "auto", "ipv4.addresses", addresses,
               "ipv4.gateway", gateway, "ipv4.dns", dns, "ipv4.ignore-auto-dns", "yes" if dns else "no"]
        if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15).returncode:
            raise ValueError("NetworkManager could not save these settings. Check your permission to edit this profile.")

    def set_radio(self, enabled):
        self.interface(ROOT, "org.freedesktop.DBus.Properties").Set(SERVICE, "WirelessEnabled",
                                                                 self.dbus.Boolean(enabled, variant_level=1), timeout=8)

    def disconnect(self, device):
        self.interface(device, DEVICE).Disconnect(timeout=8)

    def forget(self, path):
        self.interface(path, PROFILE).Delete(timeout=8)

    def wait_active(self, path):
        until = monotonic() + 45
        while monotonic() < until:
            state = int(self.props(path, ACTIVE)["State"])
            if state == 2:
                return
            if state in (3, 4):
                raise ValueError("Connection failed. Check the password, signal or Ethernet cable.")
            sleep(0.4)
        raise ValueError("Connection timed out. Check the signal, DHCP service or cable.")

    def activate(self, profile, device):
        self.wait_active(self.interface(ROOT, SERVICE).ActivateConnection(self.dbus.ObjectPath(profile), self.dbus.ObjectPath(device), self.dbus.ObjectPath("/"), timeout=10))

    def join(self, device, ssid=None, mode=None, password="", ap="/", remember=True, hidden=False):
        d = self.dbus
        con_type = WIFI if ssid is not None else "802-3-ethernet"
        if ssid is not None and not 1 <= len(ssid) <= 32:
            raise ValueError("Enter a network name between 1 and 32 bytes.")
        if mode in ("Enterprise", "Legacy"):
            raise ValueError("Use an existing profile configured for this network’s authentication method.")
        c = {"id": ssid.decode(errors="replace") if ssid is not None else "Wired connection",
             "uuid": str(uuid4()), "type": con_type, "autoconnect": d.Boolean(remember),
             "permissions": d.Array(["user:" + pwd.getpwuid(os.getuid()).pw_name + ":"], signature="s")}
        settings = {"connection": c, "ipv4": {"method": "auto"}, "ipv6": {"method": "auto"}}
        if ssid is not None:
            settings[WIFI] = {"ssid": d.ByteArray(ssid), "mode": "infrastructure", "hidden": d.Boolean(hidden)}
            if mode in ("WPA2", "WPA", "WPA3"):
                if not password:
                    raise ValueError("Enter the Wi-Fi password.")
                settings[SECURITY] = {"key-mgmt": "sae" if mode == "WPA3" else "wpa-psk", "psk": password}
            elif mode == "Enhanced open":
                settings[SECURITY] = {"key-mgmt": "owe"}
        else:
            settings[con_type] = {}
        manager = self.interface(ROOT, SERVICE)
        encoded = d.Dictionary({k: d.Dictionary(v, signature="sv") for k, v in settings.items()}, signature="sa{sv}")
        profile, active, _ = manager.AddAndActivateConnection2(
            encoded, d.ObjectPath(device), d.ObjectPath(ap), d.Dictionary({"persist": "disk" if remember else "volatile"}, signature="sv"), timeout=10)
        try:
            self.wait_active(active)
        except Exception:
            try:
                self.forget(profile)
            except d.DBusException:
                pass
            raise
