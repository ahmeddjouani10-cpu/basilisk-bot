"""
get_pos.py — قراءة بيانات الرصيد/المركز الحالي من الشاشة فقط (Read-Only).

هذا الملف لا ينفذ أي نقر أو أمر على أي منصة. وظيفته الوحيدة قراءة رقم
(مثل رصيد الحساب المعروض في أعلى الشاشة) عبر OCR، بنفس أسلوب قراءة السعر
في engine.py، حتى تقدر الواجهة تعرضه في حاسبة المخاطر تلقائياً بدل الإدخال اليدوي.

إذا كان القصد من هذا الملف تنفيذ نقرات آلية فعلية على منصة التداول
(Auto-Execution)، فهذا يتعارض مع تصميم النظام الحالي (Signal-Only،
حيث القرار والتنفيذ يدويان بالكامل من طرف المستخدم). أخبرني إذا كان
هذا هو المقصود فعلاً قبل أي تطوير إضافي في هذا الاتجاه.
"""

import json
import cv2
import numpy as np
import pyautogui
import pytesseract
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def load_balance_region(config_path="config.json"):
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)
    # أضف "balance_region": [x1, y1, x2, y2] في config.json تحت coordinates
    # عند تحديد مكان رقم الرصيد على شاشتك
    return config["coordinates"].get("balance_region")


def get_account_balance(config_path="config.json"):
    """
    يرجع رقم الرصيد الحالي كـ float، أو None إذا فشلت القراءة
    أو لم يكن balance_region معرفاً في config.json.
    """
    region = load_balance_region(config_path)
    if region is None:
        return None

    x1, y1, x2, y2 = region
    screenshot = pyautogui.screenshot(region=(x1, y1, x2 - x1, y2 - y1))
    frame = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)

    raw_text = pytesseract.image_to_string(
        thresh, config="--psm 7 -c tessedit_char_whitelist=0123456789."
    ).strip()

    try:
        return float(raw_text)
    except ValueError:
        return None


if __name__ == "__main__":
    balance = get_account_balance()
    if balance is not None:
        print(f"الرصيد المقروء: {balance}")
    else:
        print("تعذّرت قراءة الرصيد — تأكد من ضبط balance_region في config.json")
