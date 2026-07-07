"""اختبار سريع لقراءة السعر من Pocket Option."""

from vision_utils import default_chart_region, read_price, capture_region, find_pocketoption_price_crop
import cv2
import json
import os

CONFIG = "config.json"

def main():
    coords = {}
    if os.path.exists(CONFIG):
        with open(CONFIG, encoding="utf-8") as f:
            coords = json.load(f).get("coordinates", {})

    price = read_price(
        price_region=coords.get("price_region"),
        chart_region=coords.get("chart_region"),
        screen_region=coords.get("screen_region"),
    )

    if price:
        print(f"✓ السعر المقروء: {price}")
    else:
        print("✗ فشل قراءة السعر")
        print("  1. افتح Pocket Option على يسار الشاشة")
        print("  2. شغّل: python calibrate.py")
        region = coords.get("chart_region") or default_chart_region()
        frame = capture_region(region)
        if frame is not None:
            crop = find_pocketoption_price_crop(frame)
            cv2.imwrite("debug_chart.png", frame)
            cv2.imwrite("debug_price_crop.png", crop)
            print("  3. راجع debug_chart.png و debug_price_crop.png")

if __name__ == "__main__":
    main()
