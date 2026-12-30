"""Verify the shipped openTARS KV260 firmware and report Vivado's static resource counts.

Run python -m kria.verify_xsa to print the result. Add --output kria/evidence/xsa.json
to regenerate the evidence. No Vivado installation, board or network is required.
"""
import argparse
import hashlib
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from array import array
from pathlib import Path


FIRMWARE = Path(__file__).resolve().parents[2] / "openTARS/deploy/kv260/firmware"
XSA_SHA256 = "a1f9eebc3923c00eef2b49163ef7cd2f411ffc8409e617befa7100dd833a9f8e"
FW_SHA256 = "82915d78669f33bb2a9deb63f53f0d333c1309a707c2882a2b0ad886351985ed"


def decode_bit(bit):
    """Parse Vivado's length-prefixed .bit header and swap bytes in each payload word."""
    stream = io.BytesIO(bit)

    def number(size):
        return int.from_bytes(stream.read(size), "big")

    stream.read(number(2))  # preamble
    if number(2) != 1:
        raise ValueError("Invalid first field length")
    header = {}
    for tag in "abcd":
        if stream.read(1) != tag.encode():
            raise ValueError(f"Missing .bit field {tag}")
        header[tag] = stream.read(number(2)).rstrip(b"\0").decode("ascii")
    if stream.read(1) != b"e":
        raise ValueError("Missing .bit payload")
    size = number(4)
    offset = stream.tell()
    payload = stream.read()
    if not size or len(payload) != size or size % 4:
        raise ValueError("Invalid .bit payload length")
    words = array("I", payload)
    if words.itemsize != 4:
        raise RuntimeError("Expected a 32-bit unsigned int")
    words.byteswap()
    return header, offset, words.tobytes()


def verify(folder):
    xsa = (folder / "tars_kv260.xsa").read_bytes()
    xsa_hash = hashlib.sha256(xsa).hexdigest()
    if xsa_hash != XSA_SHA256:
        raise ValueError(f"Unexpected XSA SHA-256: {xsa_hash}")
    with zipfile.ZipFile(io.BytesIO(xsa)) as archive:
        root = ET.fromstring(archive.read("sysdef.xml"))
        bit_name = root.find("./File[@Type='BIT']").attrib["Name"]
        bit = archive.read(bit_name)
    header, offset, converted = decode_bit(bit)
    deployed = (folder / "tars_kv260/tars_kv260.bit.bin").read_bytes()
    fw_hash = hashlib.sha256(deployed).hexdigest()
    if fw_hash != FW_SHA256 or converted != deployed:
        raise ValueError("Firmware mismatch. Do not attribute this XSA's resources to that bitstream.")
    info = root.find("SYSTEMINFO").attrib
    if info["PART"] != header["b"]:
        raise ValueError("Part mismatch between .bit and sysdef.xml")
    used = root.find("USEDRESOURCES").attrib
    resources = {}
    for name in ("DSP", "LUT", "FF", "BRAM"):
        n, total = int(used[name]), int(info[name])
        resources[name] = dict(used=n, available=total, percent=round(100 * n / total, 2))
    return {
        "xsa": "deploy/kv260/firmware/tars_kv260.xsa",
        "xsa_sha256": xsa_hash,
        "vivado": root.find("TOOL_VERSION").attrib["Version"],
        "mode": root.find("MODE").attrib["Name"],
        "device": {k: info[k] for k in ("BOARD", "PART", "ARCH", "PACKAGE", "DEVICE", "SPEED")},
        "bit": {
            "member": bit_name,
            "sha256": hashlib.sha256(bit).hexdigest(),
            "design": header["a"],
            "date": header["c"],
            "time": header["d"],
            "header_bytes": offset,
            "payload_bytes": len(converted),
            "payload_byteswapped32_sha256": hashlib.sha256(converted).hexdigest(),
        },
        "firmware": "deploy/kv260/firmware/tars_kv260/tars_kv260.bit.bin",
        "firmware_sha256": fw_hash,
        "payload_byteswapped32_matches_firmware": True,
        "resource_fields": {"used": "sysdef.xml:/Project/USEDRESOURCES",
                            "available": "sysdef.xml:/Project/SYSTEMINFO"},
        "resources": resources,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=FIRMWARE, help="directory containing the XSA")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = json.dumps(verify(args.firmware), indent=2)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8", newline="\n")
    print(report)
