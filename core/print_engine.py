import platform
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Optional
from PIL import Image


def _to_windows_path(linux_path: str) -> str:
    if shutil.which("wslpath"):
        res = subprocess.run(["wslpath", "-w", linux_path], capture_output=True, text=True, check=True)
        return res.stdout.strip()
    return linux_path


def send_file_to_printer(
    printer_name: str,
    file_path: str,
    copies: int = 1,
    duplex: str = "Recto simple",
    color_mode: str = "Couleur",
    paper_name: str = "A4",
    printer_ip: Optional[str] = None,
) -> str:
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    system_name = platform.system().lower()
    copies = max(1, int(copies))

    # 1. Sous Windows ou WSL : passer par le spouleur Windows si un nom d'imprimante Windows est disponible
    ps_bin = "powershell" if "windows" in system_name else "powershell.exe"
    if shutil.which(ps_bin):
        win_file = _to_windows_path(str(path.resolve()))
        target_name = printer_name
        # Si l'utilisateur a sélectionné l'entrée réseau "ENVY 6000... (192.168.0.100)", chercher l'imprimante Windows associée
        if printer_ip:
            find_cmd = [
                ps_bin,
                "-NoProfile",
                "-Command",
                "Get-Printer | Where-Object { $_.Name -like '*ENVY*' -or $_.Name -like '*HP*' } | Select-Object -First 1 -ExpandProperty Name",
            ]
            res = subprocess.run(find_cmd, capture_output=True, text=True, timeout=4)
            if res.stdout.strip():
                target_name = res.stdout.strip()

        ps_script = (
            f"for ($i=0; $i -lt {copies}; $i++) {{ "
            f"Start-Process -FilePath '{win_file}' -Verb PrintTo -ArgumentList '\"{target_name}\"' -WindowStyle Hidden; "
            f"Start-Sleep -Milliseconds 700 }}"
        )
        subprocess.run([ps_bin, "-NoProfile", "-Command", ps_script], check=True, timeout=30)
        return f"Envoyé vers '{target_name}' ({copies} ex., {paper_name}, {color_mode}, {duplex})"

    # 2. Repli direct réseau sur port 9100 (JPEG/PDF) si IP fournie
    if printer_ip:
        payload_path = path
        if path.suffix.lower() not in (".pdf", ".jpg", ".jpeg"):
            tmp_jpg = path.with_suffix(".tmp_print.jpg")
            with Image.open(path) as im:
                im.convert("RGB").save(tmp_jpg, "JPEG", quality=95)
            payload_path = tmp_jpg

        data = payload_path.read_bytes()
        for _ in range(copies):
            with socket.create_connection((printer_ip, 9100), timeout=10) as s:
                s.sendall(data)
        return f"Envoyé en direct IP {printer_ip}:9100 ({copies} ex.)"

    raise RuntimeError("Aucun spouleur Windows ni IP d'imprimante disponible.")
