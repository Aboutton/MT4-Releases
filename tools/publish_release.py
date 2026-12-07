r"""Prepare a firmware release for the MT4 gauge.

Usage (from the repo folder):
    python tools/publish_release.py PATH\TO\MT4_Motec.ino.bin 1.1 "New gear page, faster boost number"
    [--key C:\Users\User\Documents\Arduino\LD7-keys\ld7_ota_private.pem]
    [--serial CC68C78E02CC]      custom build for ONE unit: writes devices/<serial>.json and leaves version.json alone

What it does:
  1. copies the .bin to firmware/MT4_V<version>.bin  (firmware/MT4_V<version>_<serial>.bin for a custom build)
  2. signs the SHA-256 of the file with the private key (ECDSA P-256, DER, base64)
  3. rewrites version.json (the file the gauge checks), or with --serial writes devices/<serial>.json instead.
     A unit that has its own devices/<serial>.json ignores version.json completely, so publish a new custom build
     for that unit after every public release, or it will stay on the custom version.
Then commit and push; the gauges see the new version from that moment. The private signing key must never be added to this repo.
Needs:  pip install cryptography
"""
import argparse
import base64
import hashlib
import json
import os
import shutil
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils

DEFAULT_KEY = r"C:\Users\User\Documents\Arduino\LD7-keys\ld7_ota_private.pem"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bin")
    ap.add_argument("version", help="e.g. 1.1 (public) or 1.1.1 (custom build for one unit)")
    ap.add_argument("notes", help="one line shown on the gauge (max 60 characters)")
    ap.add_argument("--key", default=DEFAULT_KEY)
    ap.add_argument("--serial", default="", help="12 hex characters shown on page 6 of the gauge")
    a = ap.parse_args()

    parts = a.version.split(".")
    if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
        sys.exit("version must look like 1.1 (public) or 1.1.1 (custom build)")
    serial = a.serial.upper()
    if serial and (len(serial) != 12 or any(c not in "0123456789ABCDEF" for c in serial)):
        sys.exit("serial must be the 12 hex characters shown on page 6, e.g. CC68C78E02CC")
    if len(a.notes) > 60:
        sys.exit("notes: 60 characters at most (the gauge screen is small)")

    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data = open(a.bin, "rb").read()
    if len(data) < 100000 or data[0] != 0xE9:
        sys.exit("this does not look like an ESP32 app image (use MT4_Motec.ino.bin, not the merged / bootloader file)")
    if (b"MT4 V" + a.version.encode() + b"\x00") not in data:
        sys.exit(f"this .bin does not say 'MT4 V{a.version}': it is an old build. Set the version in fw_version.h to {a.version}, "
                 "then Sketch > Export Compiled Binary again, and use the new file.")
    name = f"MT4_V{a.version}_{serial}.bin" if serial else f"MT4_V{a.version}.bin"
    shutil.copyfile(a.bin, os.path.join(repo, "firmware", name))

    digest = hashlib.sha256(data).digest()
    key = serialization.load_pem_private_key(open(a.key, "rb").read(), password=None)
    sig = key.sign(digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))

    info = {
        "product": "MT4",
        "version": a.version,
        "file": "firmware/" + name,
        "size": len(data),
        "sha256": digest.hex(),
        "sig": base64.b64encode(sig).decode(),
        "notes": a.notes,
    }
    if serial:
        info["serial"] = serial
        os.makedirs(os.path.join(repo, "devices"), exist_ok=True)
        out = "devices/" + serial + ".json"
    else:
        out = "version.json"
    with open(os.path.join(repo, out), "w", newline="\n") as f:
        json.dump(info, f, indent=2)
        f.write("\n")
    print("wrote firmware/" + name + " and " + out)
    print("next:  git add -A  &&  git commit -m \"Release V" + a.version + "\"  &&  git push")


if __name__ == "__main__":
    main()
