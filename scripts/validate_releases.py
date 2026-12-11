"""Verify public release descriptors against pinned publisher keys and immutable Git objects."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = b"Mather.ContentRelease.v1\n"
FEEDS = {"memory-gallery": "memory-gallery/pack.json", "ios-learning": "ios/catalog.json"}


def verify(envelope_bytes, feed, keys, read_manifest):
    if len(envelope_bytes) > 16_384:
        raise ValueError("Oversized descriptor")
    envelope = json.loads(envelope_bytes)
    payload = base64.b64decode(envelope["payload"], validate=True)
    signature = base64.b64decode(envelope["signature"], validate=True)
    if len(payload) > 4096 or len(signature) != 64:
        raise ValueError("Invalid payload or signature size")
    key = Ed25519PublicKey.from_public_bytes(base64.b64decode(keys[envelope["keyID"]], validate=True))
    key.verify(signature, DOMAIN + payload)
    release = json.loads(payload)
    if release["formatVersion"] != 1 or release["feed"] != feed:
        raise ValueError("Wrong release format or feed")
    pattern = r"https://raw\.githubusercontent\.com/ganesh47/mather-content/([0-9a-f]{40})/" + re.escape(FEEDS[feed])
    match = re.fullmatch(pattern, release["manifestURL"])
    if not match or not re.fullmatch(r"[0-9a-f]{64}", release["manifestSHA256"]):
        raise ValueError("Manifest must use the expected immutable repository path")
    manifest = read_manifest(match[1], FEEDS[feed])
    if len(manifest) > 5_000_000 or hashlib.sha256(manifest).hexdigest() != release["manifestSHA256"]:
        raise ValueError("Manifest digest mismatch")
    pack = json.loads(manifest)
    version = release["contentVersion"]
    if type(version) is not int or not 0 < version <= 2**31 - 1 or pack["contentVersion"] != version or pack["schemaVersion"] != 1:
        raise ValueError("Manifest version mismatch")
    return release


def main():
    keys = json.loads((ROOT / '.github/content-publisher.json').read_text())["publicKeys"]
    for feed, path in FEEDS.items():
        descriptor = ROOT / Path(path).parent / 'release.json'
        release = verify(descriptor.read_bytes(), feed, keys,
            lambda commit, file: subprocess.check_output(['git', '-C', str(ROOT), 'show', f'{commit}:{file}']))
        current = json.loads((ROOT / path).read_text())
        if current['contentVersion'] != release['contentVersion']:
            raise ValueError(f"Sign the reviewed {feed} candidate before publishing its new content version")
        print(f"Verified {feed} signature, immutable manifest and content version {release['contentVersion']}")


if __name__ == '__main__':
    main()
