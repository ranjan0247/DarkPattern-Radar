import re
import json
from datetime import datetime
import cv2
import numpy as np
import pytesseract

LOG_FILE = "scan_history.json"
MARKUP_WARN_PCT = 10.0

DARK_PATTERNS = {
    "Drip Pricing / Hidden Fee": re.compile(
        r"(convenience\s*fees?|platform\s*fees?|handling\s*(?:fee|charge)s?|packaging\s*(?:fee|charge)s?|booking\s*fees?|small\s*cart\s*fees?|cash/pay\s*on\s*delivery\s*fees?|marketplace\s*fees?)",
        re.I,
    ),
    "Sneaked Add-On / Pre-Checked Box": re.compile(
        r"(travel\s*insurance|trip\s*protection|extended\s*warranty|donate\s*(?:and\s*make\s*a\s*difference|\W*\s*\d+)|give\s*to\s*underprivileged|bookasmile|priority\s*delivery|gift\s*wrap|charity\s*contribution|skip\s*the\s*queue\s*with\s*vip)",
        re.I,
    ),
    "Fake Urgency / Scarcity": re.compile(
        r"(only\s*\d+\s*(?:left|rooms?|seats?|tickets?)|(?:offer|session)\s*ends\s*in\s*\d{1,2}:\d{2}|session\s*expires\s*in\s*\d{1,2}:\d{2}|ends\s*in\s*\d+\s*(?:mins?|sec)|hurry|selling\s*fast|limited\s*time\s*deal)",
        re.I,
    ),
    "Confirmshaming": re.compile(
        r"(no\s*thanks,?\s*i\s*(?:don't|do\s*not|prefer|hate)|i\s*will\s*risk\s*it|skip\s*protection)",
        re.I,
    ),
}

# 1. Itemized extra fees (added to bill)
EXTRA_FEE_LINE_RE = re.compile(
    r"(convenience\s*fees?|platform\s*fees?|handling\s*(?:fee|charge)s?|restaurant\s*packaging\s*charges?|packaging\s*(?:fee|charge)s?|booking\s*fees?|cash/pay\s*on\s*delivery\s*fees?|marketplace\s*fees?|gst(?:\s*\([^)]*\))?|taxes?|travel\s*insurance|trip\s*protection)"
    r"[^\d\n]{0,35}(\d[\d,]*(?:\.\d{1,2})?)",
    re.I,
)

# 2. Discount / coupon lines (subtracted from bill)
DISCOUNT_LINE_RE = re.compile(
    r"(?:coupon\s*discount|discount\s*on\s*mrp|promo\s*discount|instant\s*discount)[^\d\n]{0,35}(\d[\d,]*(?:\.\d{1,2})?)",
    re.I,
)

# 3. Base price & Final payable lines
BASE_PRICE_RE = re.compile(
    r"(?:total\s*mrp|items\s*:|item\s*total|subtotal|sub\s*total|base\s*fare|total\s*fare|ticket(?:\(s\))?\s*price|bag\s*total)[:\s\-]*[^\d\n]{0,35}(\d[\d,]*(?:\.\d{1,2})?)",
    re.I,
)
FINAL_PRICE_RE = re.compile(
    r"(?:grand\s*total|total\s*payable|amount\s*payable|to\s*pay|final\s*total|order\s*total|total\s*amount)[:\s\-]*[^\d\n]{0,35}(\d[\d,]*(?:\.\d{1,2})?)",
    re.I,
)

HIGHLIGHT_KEYWORDS = {
    "convenience", "platform", "handling", "packaging", "insurance",
    "protection", "donate", "underprivileged", "bookasmile", "hurry",
    "only", "left", "ends", "warranty", "marketplace", "vip", "expires"
}


def clean_rupee_ocr(raw_num_str, is_fee=False):
    """Strip common '₹' -> digit OCR artifacts (leading 7, 2, or 351)."""
    s = raw_num_str.strip().replace(",", "")
    # Fix multi-digit '₹' corruption like ₹313.74 -> 35135.74 or 3513.74
    if re.match(r"^351\d{2,4}(?:\.\d{2})?$", s):
        s = s[3:]
    # Fix leading '7' or '2' on decimal prices: 7271.95 -> 271.95, 79590.00 -> 9590.00, 275594.00 -> 75594.00
    if re.match(r"^[72]\d{3,5}\.\d{2}$", s):
        return float(s[1:])
    # Fix leading '7' or '2' on small decimal fees: 75.00 -> 5.00, 714.99 -> 14.99, 781.42 -> 81.42
    if is_fee and re.match(r"^[72]\d{1,2}\.\d{2}$", s) and float(s) > 20.0:
        return float(s[1:])
    # Fix leading '7' or '2' on 5- or 6-digit integer totals: 75999 -> 5999, 725876 -> 25876
    if re.match(r"^[72]\d{4,5}$", s):
        return float(s[1:])
    # Fix leading '7' or '2' on 3- or 4-digit integer fees: 2700 -> 700, 723 -> 23, 217 -> 17, 710 -> 10
    if re.match(r"^[72]\d{2,3}$", s) and int(s) > 200:
        return float(s[1:])
    return float(s)


def preprocess_for_accuracy(image_bytes):
    """Upscale 2x, auto-invert Dark Mode screenshots, and binarize for clean OCR."""
    file_bytes = np.asarray(bytearray(image_bytes), dtype=np.uint8)
    img = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)

    upscaled = cv2.resize(img, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    grey = cv2.cvtColor(upscaled, cv2.COLOR_BGR2GRAY)

    if np.mean(grey) < 127:
        grey = cv2.bitwise_not(grey)

    _, binary = cv2.threshold(grey, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return upscaled, binary


def extract_universal_amounts(raw_text):
    """Extract base price, fees, and final payable with accounting sanity-checks."""
    # 1. Itemized extra fees
    itemized_extras = []
    seen_labels = set()
    for match in EXTRA_FEE_LINE_RE.finditer(raw_text):
        label = match.group(1).strip().title()
        amt = clean_rupee_ocr(match.group(2), is_fee=True)
        if label.lower() not in seen_labels and 0 < amt < 50000:
            seen_labels.add(label.lower())
            itemized_extras.append({"label": label, "amount": amt})

    extras_sum = round(sum(item["amount"] for item in itemized_extras), 2)

    # 2. Discounts (e.g., Myntra Coupon Discount)
    discounts_sum = 0.0
    for match in DISCOUNT_LINE_RE.finditer(raw_text):
        d_amt = clean_rupee_ocr(match.group(1), is_fee=False)
        if 0 < d_amt < 50000:
            discounts_sum += d_amt
    discounts_sum = round(discounts_sum, 2)

    # 3. Base and Final candidates (ignore tiny stray OCR numbers < 50)
    base_candidates = [clean_rupee_ocr(m.group(1)) for m in BASE_PRICE_RE.finditer(raw_text)]
    base_candidates = [v for v in base_candidates if v >= 50] or base_candidates

    final_candidates = [clean_rupee_ocr(m.group(1)) for m in FINAL_PRICE_RE.finditer(raw_text)]
    final_candidates = [v for v in final_candidates if v >= 50] or final_candidates

    base_val = min(base_candidates) if base_candidates else None

    # Reject corrupted OCR spikes (> 2.5x base price, like ₹313 -> 35135) and pick the true final total
    if base_val is not None:
        sane_finals = [v for v in final_candidates if v <= base_val * 2.5]
        raw_final = max(sane_finals) if sane_finals else None
        expected_final = round(base_val + extras_sum - discounts_sum, 2)

        if raw_final is None:
            final_val = expected_final
        elif raw_final == base_val and (extras_sum > 0 or discounts_sum > 0):
            # Header matched base price instead of final total -> use verified math
            final_val = expected_final
        else:
            final_val = raw_final
    else:
        final_val = max(final_candidates) if final_candidates else None
        if final_val is not None and extras_sum > 0 and final_val > extras_sum:
            base_val = round(final_val - extras_sum + discounts_sum, 2)

    # 5. Compute Great Deal savings vs. Extra Markup
    is_great_deal = False
    savings = 0.0
    pct_saved = 0.0

    if base_val is not None and final_val is not None and final_val < base_val:
        is_great_deal = True
        savings = round(base_val - final_val, 2)
        pct_saved = round((savings / base_val) * 100, 1) if base_val > 0 else 0.0
        extra_charge = extras_sum
    elif base_val is not None and final_val is not None and final_val >= base_val:
        extra_charge = round(final_val - base_val, 2)
    else:
        extra_charge = extras_sum

    pct_increase = round((extra_charge / base_val) * 100, 1) if (base_val and base_val > 0 and not is_great_deal) else 0.0

    return {
        "base_price": base_val,
        "final_price": final_val,
        "extra_charge": extra_charge,
        "pct_increase": pct_increase,
        "is_great_deal": is_great_deal,
        "savings": savings,
        "pct_saved": pct_saved,
        "itemized_extras": itemized_extras,
        "is_excessive": (not is_great_deal) and (pct_increase > MARKUP_WARN_PCT or extra_charge > 25.0),
    }


def analyze_checkout(image_bytes, source_name="Checkout Screenshot"):
    """Full pipeline: Preprocess -> OCR -> Pattern & Universal Price Diff -> Visual Overlay."""
    upscaled_color, binary = preprocess_for_accuracy(image_bytes)

    custom_config = r"--oem 3 --psm 6"
    raw_text = pytesseract.image_to_string(binary, config=custom_config)
    box_data = pytesseract.image_to_data(binary, config=custom_config, output_type=pytesseract.Output.DICT)

    findings = []
    for category, pattern in DARK_PATTERNS.items():
        for match in pattern.finditer(raw_text):
            findings.append({"category": category, "matched_text": match.group(0).strip()})

    price_diff = extract_universal_amounts(raw_text)

    score = len(findings) + (2 if price_diff["is_excessive"] else 0)
    status = "SAFE" if score == 0 else ("CAUTION" if score <= 2 else "HIGH RISK")

    annotated = upscaled_color.copy()
    for i, word in enumerate(box_data["text"]):
        clean = re.sub(r"[^a-z]", "", word.strip().lower())
        if clean in HIGHLIGHT_KEYWORDS:
            x, y, w, h = box_data["left"][i], box_data["top"][i], box_data["width"][i], box_data["height"][i]
            cv2.rectangle(annotated, (x - 6, y - 6), (x + w + 6, y + h + 6), (0, 0, 255), 3)

    annotated_rgb = cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB)

    try:
        with open(LOG_FILE, "r") as f:
            logs = json.load(f)
    except FileNotFoundError:
        logs = []
    logs.append({
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "source": source_name,
        "status": status,
        "flags": len(findings),
        "price_diff": price_diff,
    })
    with open(LOG_FILE, "w") as f:
        json.dump(logs, f, indent=2)

    return {
        "status": status,
        "findings": findings,
        "price_diff": price_diff,
        "raw_text": raw_text,
        "annotated_image": annotated_rgb,
    }