import os
import json
import time
import requests

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
REPLICATE_API_TOKEN = os.environ["REPLICATE_API_TOKEN"]
PRINTIFY_API_TOKEN = os.environ["PRINTIFY_API_TOKEN"]

PRINTIFY_HEADERS = {
    "Authorization": f"Bearer {PRINTIFY_API_TOKEN}",
    "Content-Type": "application/json",
}
REPLICATE_HEADERS = {
    "Authorization": f"Bearer {REPLICATE_API_TOKEN}",
    "Content-Type": "application/json",
    "Prefer": "wait",
}


def generate_concept_and_seo():
    """1단계: Gemini API로 시즌 트렌드 기반 포스터 기획 및 Etsy SEO 생성"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    prompt = """
    You are an Etsy POD bestseller strategist. Create ONE unique, high-converting poster concept for the upcoming spring home decor & housewarming season (Japandi, Mid-century modern, or Minimalist Botanical style).
    Return ONLY valid JSON with these exact keys:
    {
      "image_prompt": "flat front-facing full-bleed wall art poster design, [detailed subject, color palette, texture, style], no borders, no margins, no text",
      "title": "Etsy SEO title strictly under 140 characters",
      "description": "Engaging 3-paragraph Etsy product description for a matte vertical art poster (unframed)",
      "tags": ["13 etsy seo tags", "each strictly under 20 characters", "no special characters"]
    }
    """
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    res = requests.post(url, json=payload, timeout=60)
    res.raise_for_status()
    text = res.json()["candidates"][0]["content"]["parts"][0]["text"]
    data = json.loads(text)
    # Etsy 태그 20자 제한 및 13개 제한 강제 보정
    data["tags"] = [t[:20].strip() for t in data["tags"] if t.strip()][:13]
    data["title"] = data["title"][:140]
    return data


def generate_and_upscale_image(image_prompt):
    """2단계: Replicate(Flux)로 3:4 포스터 생성 후 Real-ESRGAN으로 4배 업스케일링"""
    # 2-1. 이미지 생성 (Flux Schnell)
    gen_url = "https://api.replicate.com/v1/models/black-forest-labs/flux-schnell/predictions"
    gen_payload = {
        "input": {
            "prompt": image_prompt,
            "aspect_ratio": "3:4",
            "output_format": "png",
            "num_outputs": 1,
        }
    }
    gen_res = requests.post(gen_url, headers=REPLICATE_HEADERS, json=gen_payload, timeout=120)
    gen_res.raise_for_status()
    raw_image_url = gen_res.json()["output"][0]

    # 2-2. 인쇄용 고해상도 4x 업스케일링 (300 DPI 확보)
    up_url = "https://api.replicate.com/v1/predictions"
    up_payload = {
        "version": "f121d640bd286e1fdc67f9799164c1d5be36ff74576ee11c803ae5b665dd46aa",
        "input": {"image": raw_image_url, "scale": 4},
    }
    up_res = requests.post(up_url, headers=REPLICATE_HEADERS, json=up_payload, timeout=180)
    up_res.raise_for_status()
    up_data = up_res.json()

    # 비동기 완료 대기
    while up_data.get("status") not in ("succeeded", "failed", "canceled"):
        time.sleep(5)
        up_data = requests.get(up_data["urls"]["get"], headers=REPLICATE_HEADERS, timeout=60).json()

    if up_data.get("status") != "succeeded":
        raise RuntimeError(f"Upscale failed: {up_data}")

    return up_data["output"]


def publish_to_printify_and_etsy(seo, image_url):
    """3단계: Printify 상점/품목 자동 조회 → 이미지 업로드 → 상품 생성 → Etsy 발행"""
    base = "https://api.printify.com/v1"

    # 3-1. Etsy 연동 상점 ID 자동 조회
    shops = requests.get(f"{base}/shops.json", headers=PRINTIFY_HEADERS, timeout=30).json()
    etsy_shop = next((s for s in shops if s.get("sales_channel") == "etsy"), shops[0])
    shop_id = etsy_shop["id"]

    # 3-2. 무광 세로 포스터(Blueprint 282) 인쇄소 및 18x24 옵션 자동 조회
    blueprint_id = 282
    providers = requests.get(
        f"{base}/catalog/blueprints/{blueprint_id}/print_providers.json",
        headers=PRINTIFY_HEADERS,
        timeout=30,
    ).json()
    provider_id = providers[0]["id"]

    variants_data = requests.get(
        f"{base}/catalog/blueprints/{blueprint_id}/print_providers/{provider_id}/variants.json",
        headers=PRINTIFY_HEADERS,
        timeout=30,
    ).json()["variants"]
    target_variant = next(
        (v for v in variants_data if "18" in v["title"] and "24" in v["title"]),
        variants_data[0],
    )
    variant_id = target_variant["id"]

    # 3-3. Printify에 고해상도 이미지 업로드
    upload_res = requests.post(
        f"{base}/uploads/images.json",
        headers=PRINTIFY_HEADERS,
        json={"file_name": f"poster_{int(time.time())}.png", "url": image_url},
        timeout=60,
    )
    upload_res.raise_for_status()
    image_id = upload_res.json()["id"]

    # 3-4. 상품 생성 ($29.00 = 2900 센트)
    product_payload = {
        "title": seo["title"],
        "description": seo["description"],
        "tags": seo["tags"],
        "blueprint_id": blueprint_id,
        "print_provider_id": provider_id,
        "variants": [{"id": variant_id, "price": 2900, "is_enabled": True}],
        "print_areas": [
            {
                "variant_ids": [variant_id],
                "placeholders": [
                    {
                        "position": "front",
                        "images": [
                            {"id": image_id, "x": 0.5, "y": 0.5, "scale": 1, "angle": 0}
                        ],
                    }
                ],
            }
        ],
    }
    prod_res = requests.post(
        f"{base}/shops/{shop_id}/products.json",
        headers=PRINTIFY_HEADERS,
        json=product_payload,
        timeout=60,
    )
    prod_res.raise_for_status()
    product_id = prod_res.json()["id"]

    # 3-5. Etsy로 발행
    pub_payload = {
        "title": True,
        "description": True,
        "images": True,
        "variants": True,
        "tags": True,
    }
    pub_res = requests.post(
        f"{base}/shops/{shop_id}/products/{product_id}/publish.json",
        headers=PRINTIFY_HEADERS,
        json=pub_payload,
        timeout=60,
    )
    pub_res.raise_for_status()
    print(f"발행 완료! 상품명: {seo['title']} (Printify ID: {product_id})")


if __name__ == "__main__":
    seo_data = generate_concept_and_seo()
    print("1. 기획/SEO 완료:", seo_data["title"])
    final_image_url = generate_and_upscale_image(seo_data["image_prompt"])
    print("2. 고해상도 이미지 제작 완료:", final_image_url)
    publish_to_printify_and_etsy(seo_data, final_image_url)
