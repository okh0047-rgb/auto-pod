"""Prepare encrypted packages locally, validate them again inside Actions."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import sys

from nacl.public import PrivateKey, PublicKey, SealedBox
from PIL import Image, ImageOps

CHECKS = {"composition", "trim", "no_text_or_logos", "originality", "metadata"}


def inspect_poster(source, meta):
    with Image.open(io.BytesIO(source)) as im:
        if im.format not in ("PNG", "JPEG") or im.mode not in ("RGB", "RGBA"):
            raise ValueError("Expected RGB artwork")
        if im.width * im.height > 48000000 or getattr(im, "n_frames", 1) != 1:
            raise ValueError("Invalid dimensions or frames")
        if im.mode == "RGBA" and im.getextrema()[3][0] < 255:
            raise ValueError("Transparent poster")
        image = ImageOps.exif_transpose(im).convert("RGB")
    if image.width < 1024 or image.height < 1360 or abs(image.width/image.height-.75) > .01:
        raise ValueError("Use a portrait 3:4 original of at least 1024 x 1360")
    if max(b-a for a,b in image.getextrema()) < 30:
        raise ValueError("Insufficient contrast")
    digest = hashlib.sha256(image.tobytes()).hexdigest()
    if meta["source_sha256"] != hashlib.sha256(source).hexdigest():
        raise ValueError("Source changed after review")
    if meta["reviewer"] != "GPT" or meta["decision"] != "pass" or len(meta["review_note"].strip()) < 30:
        raise ValueError("No GPT review")
    if any(meta["checks"].get(k) is not True for k in CHECKS):
        raise ValueError("Incomplete GPT review")
    tags = meta["tags"]
    if len(tags) != 13 or len({t.lower() for t in tags}) != 13 or not all(
            re.fullmatch(r"[A-Za-z0-9 ]{1,20}", t) for t in tags):
        raise ValueError("Expected 13 unique Etsy tags")
    if not 10 <= len(meta["title"]) <= 140 or not 100 <= len(meta["description"]) <= 5000:
        raise ValueError("Invalid listing")
    if "AI" not in meta["description"] or any(c in meta["description"]+meta["title"] for c in "<>"):
        raise ValueError("Use plain text and disclose AI generation")
    return digest, image


def pack(path, review, folder=Path("approved")):
    source = path.read_bytes()
    meta = json.loads(review.read_text(encoding="utf-8-sig"))
    digest, _ = inspect_poster(source, meta)
    pub = PublicKey(base64.b64decode(Path("art.pub").read_text()))
    folder.mkdir(exist_ok=True)
    target = folder / (digest + ".pod")
    with target.open("xb") as f:
        f.write(SealedBox(pub).encrypt(json.dumps(meta).encode() + b"\n" + source))
    print("Approved package", target)


def unpack(path, key):
    plaintext = SealedBox(PrivateKey(base64.b64decode(key))).decrypt(path.read_bytes())
    header, source = plaintext.split(b"\n", 1)
    meta = json.loads(header)
    digest, image = inspect_poster(source, meta)
    if digest != path.stem:
        raise ValueError("Incorrect artwork identity")
    return meta, image


def render(image, size):
    # Match the provider's bleed area without stretching the composition.
    image = ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)
    for quality in (96, 93, 90, 87, 84):
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=quality, optimize=True, dpi=(300,300))
        if buf.tell() < 4900000:
            return base64.b64encode(buf.getvalue()).decode()
    raise ValueError("File too large at safe quality")


if __name__ == "__main__":
    pack(Path(sys.argv[1]), Path(sys.argv[2]))