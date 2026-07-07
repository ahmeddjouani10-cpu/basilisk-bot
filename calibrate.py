"""
calibrate.py — أداة ضبط مناطق القراءة على شاشتك.

الاستخدام:
  python calibrate.py

1. افتح Pocket Option بجانب هذه الأداة
2. اضغط على زاويتين لتحديد كل منطقة (أعلى-يسار ثم أسفل-يمين)
3. انقر زر «حفظ» بالماوس (وليس لوحة المفاتيح) للحفظ في config.json

ملاحظة: الحفظ/الإعادة/الخروج تُنفَّذ بأزرار ماوس مرسومة على الصورة نفسها،
وليس باختصارات لوحة مفاتيح — لأن اختصارات s/r/q تفشل بصمت على أنظمة
Windows بتخطيط لوحة مفاتيح غير إنجليزي (عربي مثلاً)، حيث يصل لـ OpenCV
كود مختلف تماماً عن ASCII المتوقع.
"""

import json
import os

import cv2
import numpy as np
import pyautogui

CONFIG_PATH = "config.json"
REGIONS = [
    ("price_region", "منطقة السعر الحالي (المربع الأزرق)"),
    ("chart_region", "منطقة الشارت بالكامل"),
    ("pair_region", "منطقة اسم الزوج (AUD/CHF)"),
    ("payout_region", "منطقة العائد % (+92%)"),
    ("balance_region", "منطقة الرصيد (USD)"),
]

points = []
current_idx = 0
preview = None
saved = {}
pending_action = None  # يُضبط من on_mouse، ويُنفَّذ في الحلقة الرئيسية

BUTTONS = {}  # تُبنى في main() بإحداثيات حقيقية (نفس نظام إحداثيات preview)


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(config):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def _hit_test_button(x, y):
    for key, (x1, y1, x2, y2, label) in BUTTONS.items():
        if x1 <= x <= x2 and y1 <= y <= y2:
            return key
    return None


def on_mouse(event, x, y, flags, param):
    global points, preview, current_idx, pending_action
    if event != cv2.EVENT_LBUTTONDOWN:
        return

    # أولاً: هل النقرة على أحد أزرار الماوس (حفظ/إعادة/خروج)؟
    hit = _hit_test_button(x, y)
    if hit:
        print(f"[نقر] تم الضغط على زر: {hit}")
        pending_action = hit
        return

    if current_idx >= len(REGIONS):
        # كل المناطق حُدّدت بالفعل — أي نقر إضافي على الصورة يُتجاهل بأمان
        return

    points.append((x, y))
    if len(points) == 2:
        x1, y1 = points[0]
        x2, y2 = points[1]
        # صيغة [x1, y1, x2, y2] — هذا ما تتوقعه فعلياً capture_region() في vision_utils.py
        # (تحسب w = region[2]-region[0], h = region[3]-region[1])
        region = [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]
        key, label = REGIONS[current_idx]
        saved[key] = region
        print(f"✓ {label}: {region}")
        points = []
        current_idx += 1
        if current_idx >= len(REGIONS):
            print("\nتم تحديد كل المناطق — انقر زر «حفظ» بالماوس")
        else:
            _, next_label = REGIONS[current_idx]
            print(f"\nالتالي: {next_label}")


def _build_buttons():
    """أزرار ماوس بإحداثيات حقيقية (نفس نظام إحداثيات preview الكامل)."""
    defs = [("save", "حفظ"), ("quit", "خروج"), ("reset", "إعادة")]
    x, y, w, h, gap = 15, 15, 140, 48, 25
    buttons = {}
    for key, label in defs:
        buttons[key] = (x, y, x + w, y + h, label)
        x += w + gap
    return buttons


def _draw_buttons(canvas, scale):
    for key, (x1, y1, x2, y2, label) in BUTTONS.items():
        color = (0, 230, 118) if key != "quit" else (60, 60, 220)
        p1 = (int(x1 * scale), int(y1 * scale))
        p2 = (int(x2 * scale), int(y2 * scale))
        cv2.rectangle(canvas, p1, p2, color, -1)
        cv2.rectangle(canvas, p1, p2, (20, 20, 20), 2)
        text_pos = (p1[0] + 14, p1[1] + int((p2[1] - p1[1]) / 2) + 6)
        cv2.putText(canvas, label, text_pos, cv2.FONT_HERSHEY_SIMPLEX, 0.65, (10, 10, 10), 2)


def main():
    global preview, current_idx, pending_action, BUTTONS

    print("=BASILISK Calibrate=")
    print(f"سيُحفظ التعديل في: {os.path.abspath(CONFIG_PATH)}")
    if not os.path.exists(CONFIG_PATH):
        print(f"⚠ تحذير: لا يوجد {CONFIG_PATH} في هذا المجلد — شغّل السكربت من مجلد المشروع نفسه.")
        return

    print("افتح Pocket Option ثم اضغط Enter...")
    input()

    shot = pyautogui.screenshot()
    preview = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)
    scale = 0.55
    display = cv2.resize(preview, None, fx=scale, fy=scale)

    BUTTONS = _build_buttons()

    _, first_label = REGIONS[0]
    print(f"حدّد: {first_label}")
    print("انقر نقطتين (أعلى-يسار، أسفل-يمين) على المنطقة، ثم استخدم أزرار الماوس بالأعلى للحفظ/الإعادة/الخروج")

    cv2.namedWindow("Calibrate", cv2.WINDOW_NORMAL)
    cv2.setMouseCallback("Calibrate", lambda e, x, y, f, p: on_mouse(
        e, int(x / scale), int(y / scale), f, p
    ))

    running = True
    while running:
        canvas = display.copy()

        for key, region in saved.items():
            x1, y1, x2, y2 = region
            cv2.rectangle(
                canvas,
                (int(x1 * scale), int(y1 * scale)),
                (int(x2 * scale), int(y2 * scale)),
                (0, 230, 118),
                2,
            )
            cv2.putText(
                canvas, key, (int(x1 * scale), int(y1 * scale) - 6),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 230, 118), 1,
            )

        if current_idx < len(REGIONS):
            cv2.putText(
                canvas, REGIONS[current_idx][1], (10, 90),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 230, 118), 2,
            )

        _draw_buttons(canvas, scale)
        cv2.imshow("Calibrate", canvas)
        cv2.waitKey(30)  # لا نعتمد على قيمة المفتاح إطلاقاً — فقط لتحديث النافذة

        if pending_action == "quit":
            running = False
        elif pending_action == "reset":
            saved.clear()
            points.clear()
            current_idx = 0
            print("أُعيد التعيين — ابدأ من جديد")
        elif pending_action == "save":
            if saved:
                config = load_config()
                config["coordinates"].update(saved)
                save_config(config)
                print(f"\nتم الحفظ في {os.path.abspath(CONFIG_PATH)}")
                running = False
            else:
                print("لا توجد مناطق محددة بعد — حدّد منطقة واحدة على الأقل قبل الحفظ")

        pending_action = None

    cv2.destroyAllWindows()

    if saved.get("price_region"):
        from vision_utils import capture_region, ocr_price_from_frame
        config = load_config()
        frame = capture_region(saved.get("price_region"))

        if frame is None:
            print("تحذير: capture_region أرجعت None — تحقق أن عرض/ارتفاع price_region موجبان (x2>x1 و y2>y1)")
        else:
            debug_path = os.path.abspath("debug_price_crop.png")
            cv2.imwrite(debug_path, frame)
            print(f"[تشخيص] حُفظت الصورة الملتقطة هنا: {debug_path}")
            print("افتحها وتأكد أنها تُظهر رقم السعر كاملاً وواضحاً (بدون قصّ حروف أو خلفية زائدة)")

            price = ocr_price_from_frame(frame, fast=True)
            if price is not None:
                print(f"اختبار السعر: {price} ✓")
            else:
                print("تحذير: لم يُقرأ السعر من هذا القصّ — راجع debug_price_crop.png لمعرفة السبب")


if __name__ == "__main__":
    main()