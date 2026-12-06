from concurrent.futures import ThreadPoolExecutor, as_completed
import platform
import re
import socket
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Dict, List, Optional
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


@dataclass
class PrinterDevice:
    name: str
    ip: Optional[str] = None
    protocol: str = "System"
    supports_scan: bool = False
    supports_duplex: bool = True
    status: str = "Prête"
    ink_levels: dict = None

    def __post_init__(self):
        if self.ink_levels is None:
            self.ink_levels = {}


def fetch_real_ink_levels(ip: str) -> Dict[str, int]:
    """Lit les vrais niveaux d'encre depuis le serveur interne HP (/DevMgmt/ConsumableConfigDyn.xml)."""
    levels: Dict[str, int] = {}
    if not ip:
        return levels

    for scheme in ("http", "https"):
        try:
            url = f"{scheme}://{ip}/DevMgmt/ConsumableConfigDyn.xml"
            resp = requests.get(url, timeout=1.5, verify=False)
            if resp.status_code != 200 or "ConsumableInfo" not in resp.text:
                continue

            root = ET.fromstring(resp.text)
            for elem in root.iter():
                if elem.tag.endswith("ConsumableInfo"):
                    label_code = ""
                    pct_val = None
                    for child in elem:
                        tag_name = child.tag.split("}")[-1]
                        if tag_name == "ConsumableLabelCode" and child.text:
                            label_code = child.text.strip().upper()
                        elif tag_name == "ConsumablePercentageLevelRemaining" and child.text:
                            try:
                                pct_val = max(0, min(100, int(child.text.strip())))
                            except ValueError:
                                pass

                    if pct_val is not None:
                        if label_code in ("K", "BK", "BLACK"):
                            levels["Noir (K)"] = pct_val
                        elif label_code in ("C", "CYAN"):
                            levels["Cyan (C)"] = pct_val
                        elif label_code in ("M", "MAGENTA"):
                            levels["Magenta (M)"] = pct_val
                        elif label_code in ("Y", "YELLOW"):
                            levels["Jaune (Y)"] = pct_val
                        elif label_code in ("CMY", "TRI", "COLOR"):
                            # Cartouche tricolore HP (ex. HP 305 couleur sur ENVY 6000)
                            levels["Cyan (C)"] = pct_val
                            levels["Magenta (M)"] = pct_val
                            levels["Jaune (Y)"] = pct_val
            if levels:
                return levels
        except Exception:
            continue

    return levels


def get_candidate_subnets() -> List[str]:
    subnets: List[str] = []
    try:
        out = subprocess.check_output(["ip", "-4", "addr", "show"], text=True, stderr=subprocess.DEVNULL)
        for prefix in re.findall(r"inet\s+(\d+\.\d+\.\d+)\.\d+/\d+", out):
            if not prefix.startswith("127.") and prefix not in subnets:
                subnets.append(prefix)
    except Exception:
        pass

    try:
        win_out = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "(Get-NetIPAddress -AddressFamily IPv4).IPAddress"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        for line in win_out.splitlines():
            ip = line.strip()
            parts = ip.split(".")
            if len(parts) == 4 and not ip.startswith(("127.", "169.254.", "172.")):
                prefix = f"{parts[0]}.{parts[1]}.{parts[2]}"
                if prefix not in subnets:
                    subnets.insert(0, prefix)
    except Exception:
        pass

    for fallback in ("192.168.0", "192.168.1"):
        if fallback not in subnets:
            subnets.append(fallback)

    return subnets


def probe_ip_device(ip: str, timeout: float = 0.45) -> Optional[PrinterDevice]:
    for scheme, port in (("http", 80), ("https", 443)):
        try:
            url = f"{scheme}://{ip}:{port}/eSCL/ScannerCapabilities"
            resp = requests.get(url, timeout=timeout, verify=False)
            if resp.status_code == 200 and ("ScannerCapabilities" in resp.text or "pwg:" in resp.text):
                model = f"Multifonction eSCL ({ip})"
                for tag in ("<pwg:MakeAndModel>", "<scan:MakeAndModel>"):
                    if tag in resp.text:
                        end_tag = tag.replace("<", "</")
                        raw_val = resp.text.split(tag, 1)[1].split(end_tag, 1)[0].strip()
                        if raw_val:
                            model = raw_val
                            break
                ink = fetch_real_ink_levels(ip)
                return PrinterDevice(
                    name=model,
                    ip=ip,
                    protocol="eSCL/IPP",
                    supports_scan=True,
                    supports_duplex=True,
                    status="En ligne (eSCL)",
                    ink_levels=ink,
                )
        except Exception:
            pass

    for port, proto in ((631, "IPP"), (9100, "Raw9100")):
        try:
            with socket.create_connection((ip, port), timeout=timeout):
                ink = fetch_real_ink_levels(ip)
                return PrinterDevice(
                    name=f"Imprimante Réseau ({ip})",
                    ip=ip,
                    protocol=proto,
                    supports_scan=False,
                    supports_duplex=True,
                    status=f"En ligne ({proto})",
                    ink_levels=ink,
                )
        except Exception:
            continue

    return None


def list_system_printers() -> List[PrinterDevice]:
    devices: List[PrinterDevice] = []
    system_name = platform.system().lower()
    ps_bin = "powershell" if "windows" in system_name else "powershell.exe"

    try:
        cmd = [ps_bin, "-NoProfile", "-Command", "Get-Printer | Select-Object -ExpandProperty Name"]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
        for line in res.stdout.splitlines():
            name = line.strip()
            if name and not any(skip in name for skip in ("OneNote", "Fax", "XPS", "Root Print Queue")):
                devices.append(
                    PrinterDevice(
                        name=name,
                        protocol="Windows Spooler",
                        supports_scan=True,
                        supports_duplex=True,
                        status="Imprimante Windows",
                    )
                )
    except Exception:
        pass

    return devices


def discover_all_devices(specific_ip: Optional[str] = None) -> List[PrinterDevice]:
    net_devices: List[PrinterDevice] = []
    sys_devices: List[PrinterDevice] = list_system_printers()
    seen_keys = set()

    if specific_ip:
        ip_clean = specific_ip.strip()
        dev = probe_ip_device(ip_clean, timeout=1.0)
        if not dev:
            dev = PrinterDevice(
                name=f"Imprimante IP ({ip_clean})",
                ip=ip_clean,
                protocol="Manuel",
                supports_scan=True,
                supports_duplex=True,
                status="Ajoutée manuellement",
                ink_levels=fetch_real_ink_levels(ip_clean),
            )
        return [dev] + sys_devices

    subnets = get_candidate_subnets()
    candidate_ips: List[str] = ["192.168.0.100"]
    for prefix in subnets[:3]:
        for host in range(1, 255):
            ip = f"{prefix}.{host}"
            if ip not in candidate_ips:
                candidate_ips.append(ip)

    with ThreadPoolExecutor(max_workers=64) as pool:
        futures = {pool.submit(probe_ip_device, ip, 0.25): ip for ip in candidate_ips}
        for fut in as_completed(futures):
            try:
                dev = fut.result()
                if dev:
                    key = f"{dev.name.lower()}_{dev.ip or ''}"
                    if key not in seen_keys:
                        seen_keys.add(key)
                        net_devices.append(dev)
            except Exception:
                pass

    return net_devices + sys_devices
