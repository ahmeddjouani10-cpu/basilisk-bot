import re, cv2, numpy as np, pyautogui, pytesseract

# تأكد من مسار التيسيراكت في جهازك
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def capture_region(region):
    if not region: return None
    # التقاط المنطقة المحددة
    shot = pyautogui.screenshot(region=(region[0], region[1], region[2]-region[0], region[3]-region[1]))
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)

def parse_price_text(text):
    if not text: return None
    # تنظيف النص ليحتوي فقط على أرقام ونقطة
    cleaned = re.sub(r"[^0-9.]", "", text.replace(",", "."))
    try:
        val = float(cleaned)
        # تصحيح السعر إذا قرأه البوت خطأ - محسّن
        # للأسعار مثل 0.53089 التي تُقرأ كـ 531.32000 أو 53089
        if val > 100000: val /= 100000
        elif val > 10000: val /= 10000
        elif val > 1000: val /= 1000
        elif val > 100: val /= 100
        elif val > 10: val /= 10
        # نطاق أوسع - السماح بأسعار من 0.001 إلى 100
        if val < 0.001 or val > 100:
            return None
        return round(val, 5)
    except:
        return None

def read_price(price_region):
    """قراءة السعر بدقة عالية محسّنة جداً"""
    frame = capture_region(price_region)
    if frame is None: return None
    
    # تحسين الصورة لزيادة دقة OCR
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    
    # تطبيق Gaussian Blur لتقليل الضوضاء
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    
    # تطبيق Adaptive Threshold لتحسين التباين
    thresh = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2)
    
    # إزالة الضوضاء الصغيرة
    kernel = np.ones((2, 2), np.uint8)
    cleaned = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
    
    # تكبير الصورة أكثر لتحسين القراءة
    scale = 3
    resized = cv2.resize(cleaned, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    
    # قراءة الأرقام فقط مع إعدادات محسّنة جداً
    config = r'--psm 7 --oem 3 --dpi 300 -c tessedit_char_whitelist=0123456789.'
    raw = pytesseract.image_to_string(resized, config=config).strip()
    
    return parse_price_text(raw)

def ocr_text_from_region(region):
    frame = capture_region(region)
    if frame is None: return ""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return pytesseract.image_to_string(gray, config=r'--psm 7').strip()

def parse_pair_text(text):
    if not text: return None
    match = re.search(r"[A-Z]{3}/[A-Z]{3}", text.upper().replace(" ", ""))
    return match.group(0) if match else None

def parse_balance_text(text):
    if not text: return None
    # البحث عن الأرقام في نص الرصيد
    nums = re.findall(r"[\d.]+", text.replace(",", ""))
    try:
        return float(nums[0]) if nums else None
    except:
        return None

def parse_trade_result(text):
    """قراءة نتيجة الصفقة - ربح أو خسارة"""
    if not text: return None
    text_upper = text.upper()
    
    # البحث عن كلمات تدل على النتيجة
    if "WIN" in text_upper or "PROFIT" in text_upper or "ربح" in text_upper:
        return "WIN"
    elif "LOSS" in text_upper or "LOSE" in text_upper or "خسارة" in text_upper:
        return "LOSS"
    elif "+" in text and "$" in text:
        return "WIN"
    elif "-" in text and "$" in text:
        return "LOSS"
    
    return None