"""
notifications.py — إشعارات سطح المكتب فقط. لا علاقة له بأي تنفيذ أو نقر آلي.
"""

try:
    from plyer import notification
    PLYER_AVAILABLE = True
except ImportError:
    PLYER_AVAILABLE = False


def notify_signal(direction, trade_duration, position_size, confidence):
    """
    يعرض إشعار سطح مكتب عند صدور إشارة SNIPE_MODE.
    إذا لم تكن مكتبة plyer مثبتة، يطبع تنبيهاً في الطرفية بدلاً من ذلك
    بدل ما يفشل السكريبت بالكامل.
    """
    direction_ar = "شراء (BUY)" if direction == "BUY" else "بيع (SELL)"

    title = f"BASILISK — إشارة {direction_ar}"
    message = (
        f"الاتجاه: {direction_ar}\n"
        f"المدة المقترحة: {trade_duration} ثانية\n"
        f"حجم الصفقة المقترح: {position_size}\n"
        f"مستوى الثقة (هندسي نسبي): {confidence}%\n"
        f"(هذا اقتراح تحليلي وليس ضماناً — القرار والتنفيذ يدويان بالكامل)"
    )

    if PLYER_AVAILABLE:
        try:
            notification.notify(title=title, message=message, timeout=10)
            return True
        except Exception as e:
            print(f"[إشعار سطح المكتب فشل: {e}]")
            print(message)
            return False
    else:
        print(f"[تنبيه — plyer غير مثبتة]\n{title}\n{message}")
        return False
