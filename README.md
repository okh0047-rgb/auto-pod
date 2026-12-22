# Reviewed poster publishing

GPT generates the art and reviews the actual file in the owner's local Codex session. GitHub does not generate images or call a paid image model. Only the designated maintainer should have write access to main.

## Intake
Use a current clone of main. Keep original images and review JSON outside this public repo. Install requirements.txt. Review the vertical 3:4 artwork visually, including trim, unfamiliar signatures, recognizable IP and product match. Reject questionable images. Make a JSON record with source_sha256 (lowercase SHA256 of file bytes), reviewer "GPT", decision "pass", review_note (at least 30 characters), checks (composition, trim, no_text_or_logos, originality, metadata all true), English title, description disclosing AI and 13 distinct tags. Never approve without review.

Run python artwork.py ORIGINAL REVIEW_JSON. Commit only the new approved/<pixel digest>.pod. The encrypted package contains both image and metadata. Never commit the private key, review file or original. Only the trusted intake process attests visual approval; automated checks cannot verify legal clearance. Do not rotate POD_ART_KEY while any package is pending. Keep art.pub paired with it.

## Release
Daily 00:00 UTC on main, one new package per run. Manual dispatch defaults to a read-only check. A true publish input creates one 18 x 24 inch matte vertical Sensaria poster at USD 29 and requests Etsy publication. Standard Etsy charges may apply. Requires PRINTIFY_API_TOKEN, POD_ART_KEY and the workflow's contents:write permission. Missing, ambiguous or changed catalog data must stop processing. Image resizing matches the provider print area and does not create additional native detail.

## Recovery
Tags pod/claim/<digest> and pod/done/<digest> are durable receipts. If a claim lacks a done tag, inspect the existing Printify product and Etsy first. Do not clear the claim or rerun creation blindly. Complete the existing publication if safe and record the done tag only after confirmation. If a provider error occurs before creation, confirm that no product exists before releasing a claim. Avoid logging customer data, keys or raw responses.