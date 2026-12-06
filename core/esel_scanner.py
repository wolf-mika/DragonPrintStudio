import time
from pathlib import Path
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def scan_via_escl(
    ip: str,
    output_dir: str,
    dpi: int = 300,
    color_mode: str = "Couleur",
) -> str:
    escl_color = "Grayscale8" if color_mode.lower() in ("niveaux de gris", "grayscale", "gray") else "RGB24"

    # Profil compatible HP ENVY / Canon / Epson / Brother eSCL 2.0+
    scan_settings_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<scan:ScanSettings xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm" xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03">
  <pwg:Version>2.6</pwg:Version>
  <pwg:ScanRegions>
    <pwg:ScanRegion>
      <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
      <pwg:XOffset>0</pwg:XOffset>
      <pwg:YOffset>0</pwg:YOffset>
      <pwg:Width>2550</pwg:Width>
      <pwg:Height>3507</pwg:Height>
    </pwg:ScanRegion>
  </pwg:ScanRegions>
  <pwg:InputSource>Platen</pwg:InputSource>
  <scan:ColorMode>{escl_color}</scan:ColorMode>
  <scan:XResolution>{dpi}</scan:XResolution>
  <scan:YResolution>{dpi}</scan:YResolution>
  <pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat>
</scan:ScanSettings>"""

    headers = {"Content-Type": "text/xml; charset=utf-8"}
    last_error = None

    # HP ENVY 6000 exige souvent HTTPS (443) pour créer un ScanJob, sinon HTTP (80)
    for scheme, port in (("https", 443), ("http", 80)):
        base_url = f"{scheme}://{ip}:{port}/eSCL"
        try:
            resp = requests.post(
                f"{base_url}/ScanJobs",
                data=scan_settings_xml.encode("utf-8"),
                headers=headers,
                timeout=12,
                verify=False,
            )
            if resp.status_code not in (200, 201):
                last_error = f"{scheme.upper()} {resp.status_code}: {resp.text[:200]}"
                continue

            location = resp.headers.get("Location")
            if not location:
                last_error = "Réponse 201 sans en-tête Location."
                continue

            job_url = location if location.startswith("http") else f"{scheme}://{ip}:{port}{location}"
            doc_url = f"{job_url.rstrip('/')}/NextDocument"

            # Attendre jusqu'à 25 secondes que le chariot de numérisation finisse la page
            for _ in range(25):
                time.sleep(1.0)
                doc_resp = requests.get(doc_url, timeout=20, verify=False)
                if doc_resp.status_code == 200 and len(doc_resp.content) > 1000:
                    out_folder = Path(output_dir)
                    out_folder.mkdir(parents=True, exist_ok=True)
                    filename = out_folder / f"DragonScan_{int(time.time())}.jpg"
                    filename.write_bytes(doc_resp.content)
                    return str(filename)
                if doc_resp.status_code in (404, 410):
                    break

            last_error = "Délai dépassé lors de la récupération de l'image scannée."
        except Exception as exc:
            last_error = str(exc)

    raise RuntimeError(f"Échec numérisation eSCL sur {ip} : {last_error}")
