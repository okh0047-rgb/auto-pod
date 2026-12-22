import time
from datetime import datetime, timezone
from pathlib import Path
import artwork
import os
import re
import requests


# One-time publishing pause. The normal 00:00 UTC run is 09:00 in Seoul.
RESUME_AT_UTC = datetime(2026, 12, 27, tzinfo=timezone.utc)


def api(path, data=None, page=None):
    response = requests.request(
        "GET" if data is None else "POST",
        "https://api.printify.com/v1/" + path + ".json",
        headers={"Authorization": "Bearer " + os.environ["PRINTIFY_API_TOKEN"],
                 "User-Agent": "AutoPOD/2.0"},
        params={"page":page} if page else None, json=data, timeout=100, allow_redirects=False)
    if not 200 <= response.status_code < 300:
        print("Printify", path.split("/")[0], response.status_code)
        raise RuntimeError("Printify request rejected: " + str(response.status_code))
    return response.json() if response.content else {}


def catalog():
    shops = [s for s in api("shops") if s["sales_channel"] == "etsy"]
    print("Etsy shop count", len(shops))
    if len(shops) != 1:
        raise ValueError("Expected exactly one Etsy shop")
    blue = "catalog/blueprints/282"
    title = api(blue)["title"]
    print("Blueprint 282:", title)
    if title.lower() != "matte vertical posters":
        raise ValueError("Expected matte poster")
    for provider in api(blue + "/print_providers"):
        if provider["title"] != "Sensaria":
            continue
        pid = provider["id"]
        variants = api(f"{blue}/print_providers/{pid}/variants")["variants"]
        for v in variants:
            if not re.search(r'(?<![\d.])18\s*["″]?\s*[x×]\s*24(?![\d.])', v["title"], re.I):
                continue
            for ph in v["placeholders"]:
                if ph["position"] == "front" and (ph["width"], ph["height"]) == (5400, 7200):
                    print("Selected", provider["title"], v["title"], ph["width"], ph["height"])
                    return shops[0]["id"], pid, v["id"], (ph["width"], ph["height"])
    raise ValueError("No vertical 18 x 24 front print area")




def marker(name, create=False):
    # Atomic refs survive runner restarts and prevent duplicate external writes.
    root = "https://api.github.com/repos/okh0047-rgb/auto-pod/git/"
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"]}
    ref = "tags/pod/" + name
    if create:
        r = requests.post(root + "refs", headers=headers, timeout=30,
                          json={"ref":"refs/" + ref, "sha":os.environ["GITHUB_SHA"]})
        if r.status_code != 201:
            raise RuntimeError(f"Claim unavailable: {r.status_code}")
    else:
        r = requests.get(root + "ref/" + ref, headers=headers, timeout=30)
        if r.status_code == 404:
            return False
        r.raise_for_status()
        return True


def next_poster():
    for path in sorted(Path("approved").glob("*.pod")):
        if not re.fullmatch("[0-9a-f]{64}", path.stem) or path.is_symlink():
            raise ValueError("Unexpected package")
        if marker("done/" + path.stem):
            continue
        if marker("claim/" + path.stem):
            raise RuntimeError("Pending product: reconcile Printify and Etsy before retrying")
        return path


def product(meta, provider, variant, image_id):
    return {
        "title":meta["title"], "description":meta["description"], "tags":meta["tags"],
        "blueprint_id":282, "print_provider_id":provider,
        "variants":[{"id":variant,"price":2900,"is_enabled":True}],
        "print_areas":[{"variant_ids":[variant],"placeholders":[{
            "position":"front","images":[{"id":image_id,"x":0.5,"y":0.5,"scale":1,"angle":0}]
        }]}]
    }


def validate_product(item, variant, title):
    enabled = [v for v in item["variants"] if v["is_enabled"]]
    if (item["title"] != title or len(enabled) != 1 or enabled[0]["id"] != variant
            or enabled[0]["price"] != 2900 or not enabled[0].get("is_available", True)
            or item.get("external") or item.get("is_locked")):
        raise ValueError("Review product before publishing")


def run(live):
    if live and datetime.now(timezone.utc) < RESUME_AT_UTC:
        print("Publishing paused until 2026-12-27 09:00 KST. No poster claimed.")
        return
    path = next_poster()
    if not path:
        print("No new approved posters")
        return
    meta, image = artwork.unpack(path, os.environ["POD_ART_KEY"])
    shop, provider, variant, size = catalog()
    data = artwork.render(image, size)
    print("Approved poster", path.stem[:12], image.size, size)
    if not live:
        print("TEST only. No submission.")
        return
    products = f"shops/{shop}/products"
    # Do not create a second listing with the same title, even from a different file.
    page = 1
    while True:
        listing = api(products, page=page)
        if any(p["title"].strip().casefold() == meta["title"].strip().casefold()
               for p in listing["data"]):
            raise ValueError("Product title already exists")
        if page >= listing["last_page"]:
            break
        page += 1
    uploaded = api("uploads/images", {"file_name":path.stem+".jpg","contents":data})
    if (uploaded["width"], uploaded["height"]) != size:
        raise ValueError("Unexpected print dimensions")
    marker("claim/" + path.stem, True)
    item = api(products, product(meta, provider, variant, uploaded["id"]))
    print("Product created", item["id"])
    endpoint = products + "/" + item["id"]
    for _ in range(18):
        current = api(endpoint)
        validate_product(current, variant, meta["title"])
        if current.get("images"):
            break
        time.sleep(5)
    else:
        raise RuntimeError("Mockups unavailable, kept draft")
    api(endpoint + "/publish", {k:True for k in
        ("title","description","images","variants","tags","shipping_template")})
    for _ in range(36):
        time.sleep(5)
        current = api(endpoint)
        external = (current.get("external") or {}).get("id")
        if external and not current.get("is_locked") and current.get("visible") is True:
            print("Published Etsy listing", external)
            marker("done/" + path.stem, True)
            return
    raise RuntimeError("Pending Etsy confirmation. Check existing product, do not duplicate.")


if __name__ == "__main__":
    run(os.getenv("LIVE") == "true")
