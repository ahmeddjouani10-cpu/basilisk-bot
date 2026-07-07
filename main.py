import threading
import queue
import time
import sys
import io
from engine import TradingEngine
from gui import SniperGUI

# إصلاح مشكلة الترميز العربي في Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def main():
    # 1. إنشاء قناة التواصل
    q = queue.Queue()

    try:
        # 2. تهيئة المحرك (The Beast Engine)
        engine = TradingEngine(message_queue=q)

        # 3. تهيئة الواجهة - تمرير الـ Queue والمحرك معاً لـ SniperGUI
        # هذا السطر هو الذي أصلحنا فيه الخطأ (أضفنا engine بعد q)
        app = SniperGUI(q, engine)

        # 4. تشغيل المحرك في خيط منفصل (Thread)
        engine_thread = threading.Thread(target=engine.run, daemon=True)
        engine_thread.start()

        # 5. دالة تحديث البيانات في الواجهة من الـ Queue
        def check_queue():
            try:
                while True:
                    data = q.get_nowait()
                    app.update_ui(data)
            except queue.Empty:
                pass
            # فحص كل 10 مللي ثانية لسرعة خارقة لمواكبة السعر
            app.after(10, check_queue)

        # بدء عملية الفحص الدوري
        app.after(10, check_queue)
        
        print("[SYSTEM] تم إطلاق الوحش بنجاح - المراقبة نشطة")
        app.mainloop()

    except Exception as e:
        print(f"[ERROR] حدث خطأ أثناء التشغيل: {e}")

if __name__ == "__main__":
    main()