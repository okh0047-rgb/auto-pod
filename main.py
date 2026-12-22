import os
import re
import requests


def api(path, data=None):
    response = requests.request(
        "GET" if data is None else "POST",
        "https://api.printify.com/v1/" + path + ".json",
        headers={"Authorization": "Bearer " + os.environ["PRINTIFY_API_TOKEN"],
                 "User-Agent": "AutoPOD/2.0"},
        json=data, timeout=100, allow_redirects=False)
    if not 200 <= response.status_code < 300:
        print("Printify", path.split("/")[0], response.status_code)
        raise RuntimeError("Printify request rejected")
    return response.json() if response.content else {}


def catalog():
    shops = [s for s in api("shops") if s["sales_channel"] == "etsy"]
    print("Etsy shop count", len(shops))
    if len(shops) != 1:
        raise ValueError("Expected exactly one Etsy shop")
    blue = "catalog/blueprints/282"
    title = api(blue)["title"]
    print("Blueprint 282:", title)
    if "poster" not in title.lower() or "matte" not in title.lower():
        raise ValueError("Expected matte poster")
    for provider in api(blue + "/print_providers"):
        pid = provider["id"]
        variants = api(f"{blue}/print_providers/{pid}/variants")["variants"]
        for v in variants:
            if not re.search(r'(?<![\d.])18\s*["″]?\s*[x×]\s*24(?![\d.])', v["title"], re.I):
                continue
            for ph in v["placeholders"]:
                if ph["position"] == "front" and abs(ph["width"]/ph["height"] - .75) < .025:
                    print("Selected", provider["title"], v["title"], ph["width"], ph["height"])
                    return shops[0]["id"], pid, v["id"], (ph["width"], ph["height"])
    raise ValueError("No vertical 18 x 24 front print area")


if __name__ == "__main__":
    import artwork
    from pathlib import Path
    shop, provider, variant, size = catalog()
    for p in Path("approved").glob("*.pod"):
        meta, img = artwork.unpack(p, os.environ["POD_ART_KEY"])
        print("Approved poster", img.size, "encoded length", len(artwork.render(img, size)))