import time, json, numpy as np
from plyer import notification
from vision_utils import read_price, ocr_text_from_region, parse_pair_text, parse_balance_text, parse_trade_result

class TradingEngine:
    def __init__(self, message_queue, config_path="config.json"):
        self.queue = message_queue
        self.is_running = True
        self.price_history = []
        self.max_history_size = 30  # زيادة من 20 إلى 30 شمعة
        self._signal_lock = False
        with open(config_path, "r", encoding="utf-8") as f:
            self.config = json.load(f)
        self.analysis_duration = 60
        
        # متغيرات جديدة للعداد والوضع
        self.mode = "idle"  # idle, single, continuous
        self.cycle_start_time = None
        self.cycle_active = False
        self.early_signal_sent = False
        
        # فلترة الأسعار الخاطئة
        self.last_valid_price = None
        self.price_buffer = []
        self.buffer_size = 3
        
        # متتبع الصفقات
        self.current_trade_result = None
        self.last_trade_check_time = 0
        
        # متغيرات اكتشاف الاندفاعات
        self.price_velocities = []
        self.price_accelerations = []
        self.momentum_direction = None  # UP, DOWN, NONE
        self.momentum_start_time = None
        self.momentum_strength = 0
        self.entry_points_sent = []
        
        # متغيرات اكتشاف التراجع
        self.reversal_detected = False
        self.reversal_signal_sent = False
        self.last_velocity = 0
        self.last_acceleration = 0
        
        # متغيرات القمم والقيعان
        self.support_levels = []  # مستويات الدعم
        self.resistance_levels = []  # مستويات المقاومة
        self.bounce_points = []  # نقاط الارتداد
        self.breakthrough_points = []  # نقاط الاختراق
        
        # متغيرات إدارة الإشارات
        self.last_signal_direction = None  # آخر اتجاه إشارة
        self.last_signal_time = 0  # وقت آخر إشارة
        self.signal_cooldown = 60  # فترة الانتظار قبل الإشارة العكسية (ثواني)
        self.confirmation_signal_sent = False  # تم إرسال إشارة التأكيد
        
        # متغيرات تتبع الزوج
        self.current_pair = None  # الزوج الحالي
        self.last_pair = None  # آخر زوج تم قراءته
        
        # متغيرات تسجيل الإشارات
        self.signal_history = []  # تاريخ الإشارات
        self.max_signal_history = 20  # أقصى عدد من الإشارات المخزنة
        
        # نظام التعلم من الإشارات السابقة
        self.signal_performance = {}  # أداء كل نوع من الإشارات
        self.indicator_weights = {  # أوزان المؤشرات الأولية
            'breakout': 1.0,
            'momentum': 0.9,
            'trend': 0.8,
            'structure': 0.85,
            'rsi': 0.75,
            'candlestick': 0.95
        }
        
        # تحليل متعدد الأطر الزمنية
        self.timeframe_analysis = {
            'short': [],  # 5-10 نقاط
            'medium': [],  # 15-20 نقطة
            'long': []  # 25-30 نقطة
        }
        
        # نظام التمييز بين OTC والسوق الحقيقي
        self.market_type = "OTC"  # OTC أو REAL
        self.otc_keywords = ["OTC", "OTC", "otc"]  # كلمات تدل على OTC
        
        # سجل الصفقات
        self.trade_history = []  # سجل الصفقات
        self.max_trade_history = 50  # أقصى عدد من الصفقات المخزنة
        self.active_trade = None  # الصفقة النشطة حالياً
        self.trade_start_time = None  # وقت بداية الصفقة
        self.trade_duration = 60  # مدة الصفقة بالثواني
        self.trade_end_time = None  # وقت نهاية الصفقة المحدد بدقة 

    def detect_price_wall(self, prices):
        """اكتشاف الجدار السعري - مبسط وأقل صرامة"""
        if len(prices) < 5:
            return None, 0
        
        prices_array = np.array(prices)
        price_range = np.max(prices_array) - np.min(prices_array)
        if price_range == 0:
            return None, 0
        
        # تسامح أوسع - 0.0003
        tolerance = 0.0003
        
        # تجميع النقاط المتقاربة
        clusters = {}
        for p in prices_array:
            found = False
            for cluster_price in list(clusters.keys()):
                if abs(p - cluster_price) <= tolerance:
                    old_count = clusters[cluster_price]
                    new_avg = (cluster_price * old_count + p) / (old_count + 1)
                    del clusters[cluster_price]
                    clusters[new_avg] = old_count + 1
                    found = True
                    break
            if not found:
                clusters[p] = 1
        
        if not clusters:
            return None, 0
        
        wall_price = max(clusters, key=clusters.get)
        wall_strength = clusters[wall_price]
        
        # تقليل القوة المطلوبة إلى 2
        if wall_strength < 2:
            return None, 0
        
        return wall_price, wall_strength
    
    def check_candle_pattern(self, current_price, previous_price):
        """فحص نمط الشمعة للقرار - أقل صرامة"""
        if previous_price is None:
            return None
        
        body_size = abs(current_price - previous_price)
        
        # فتيل طويل + جسم صغير = ارتداد (أقل صرامة)
        if body_size < 0.00005:
            return "BOUNCE"
        # جسم كبير قوي = اختراق (أقل صرامة)
        elif body_size > 0.00015:
            return "BREAKTHROUGH"
        
        return None
    
    def calculate_momentum(self, prices):
        """حساب الزخم السعري - السرعة والتسارع"""
        if len(prices) < 5:
            return None, None, None
        
        # حساب السرعة (التغير في السعر لكل وحدة زمنية)
        velocities = []
        for i in range(1, len(prices)):
            velocity = prices[i] - prices[i-1]
            velocities.append(velocity)
        
        # حساب التسارع (التغير في السرعة)
        accelerations = []
        for i in range(1, len(velocities)):
            acceleration = velocities[i] - velocities[i-1]
            accelerations.append(acceleration)
        
        avg_velocity = np.mean(velocities)
        avg_acceleration = np.mean(accelerations) if accelerations else 0
        
        return avg_velocity, avg_acceleration, velocities
    
    def detect_momentum_surge(self, prices):
        """اكتشاف الاندفاعات السعرية القوية - محسّن بالقمم والقيعان"""
        if len(prices) < 8:
            return None, 0
        
        avg_velocity, avg_acceleration, velocities = self.calculate_momentum(prices)
        if avg_velocity is None:
            return None, 0
        
        # تحليل القمم والقيعان لتعزيز القرار
        peaks, valleys = self.detect_peaks_and_valleys(prices)
        
        # عتبات الاندفاع
        velocity_threshold = 0.00008  # تقليل العتبة لزيادة الحساسية
        acceleration_threshold = 0.00004  # تقليل عتبة التسارع
        
        # تحديد الاتجاه والقوة
        direction = None
        strength = 0
        
        if abs(avg_velocity) > velocity_threshold:
            if avg_velocity > 0:
                direction = "UP"
                strength = abs(avg_velocity) * 15000  # زيادة معامل القوة
            else:
                direction = "DOWN"
                strength = abs(avg_velocity) * 15000
            
            # تعزيز القوة بالتسارع
            if avg_acceleration > 0 and direction == "UP":
                strength += abs(avg_acceleration) * 15000
            elif avg_acceleration < 0 and direction == "DOWN":
                strength += abs(avg_acceleration) * 15000
            
            # تعزيز القوة بناءً على القمم والقيعان
            if direction == "UP" and len(valleys) > 0:
                # إذا كان هناك قيعان حديثة، قد يكون ارتداد
                recent_valleys = [v for v in valleys if prices[-1] - v < 0.001]
                if len(recent_valleys) >= 2:
                    strength += 30  # ارتداد من قاع قوي
            
            elif direction == "DOWN" and len(peaks) > 0:
                # إذا كان هناك قمم حديثة، قد يكون ارتداد
                recent_peaks = [p for p in peaks if p - prices[-1] < 0.001]
                if len(recent_peaks) >= 2:
                    strength += 30  # ارتداد من قمة قوية
        
        return direction, strength
    
    def should_send_signal(self, direction, now):
        """التحقق من إمكانية إرسال الإشارة بناءً على قواعد الإشارات"""
        # إذا لم تكن هناك إشارة سابقة، السماح بالإرسال
        if self.last_signal_direction is None:
            return True, "NEW_SIGNAL"
        
        # حساب الوقت منذ آخر إشارة
        time_since_last = now - self.last_signal_time
        
        # إذا كان الاتجاه نفسه، السماح بالإرسال دائماً
        if direction == self.last_signal_direction:
            # إشارة تأكيدية بعد 10 ثواني
            if time_since_last >= 10 and not self.confirmation_signal_sent:
                return True, "CONFIRMATION"
            return False, "SAME_DIRECTION_WAIT"
        
        # إذا كان الاتجاه عكسياً، التحقق من فترة الانتظار
        if direction != self.last_signal_direction:
            if time_since_last >= self.signal_cooldown:
                return True, "REVERSAL_ALLOWED"
            return False, "COOLDOWN_ACTIVE"
        
        return True, "UNKNOWN"
    
    def send_signal_with_rules(self, direction, signal_type, conf, pair, now):
        """إرسال إشارة مع تطبيق القواعد"""
        can_send, reason = self.should_send_signal(direction, now)
        
        if not can_send:
            return False, reason
        
        # تحديد نوع الإشارة
        if reason == "CONFIRMATION":
            self.confirmation_signal_sent = True
            conf = min(conf + 10, 95)  # زيادة الثقة للتأكيد
            signal_type = f"{signal_type}_CONFIRMATION"
        elif reason == "REVERSAL_ALLOWED":
            self.confirmation_signal_sent = False
            signal_type = f"{signal_type}_REVERSAL"
            # عدم إعادة تعيين العداد - يستمر في العد
            self.early_signal_sent = False
        elif reason == "NEW_SIGNAL":
            self.confirmation_signal_sent = False
        
        # إرسال الإشارة
        self.queue.put({"state": "EARLY_SIGNAL", "dir": direction, "conf": conf, "pair": pair or "OTC", "type": signal_type})
        
        # تحديث آخر إشارة
        self.last_signal_direction = direction
        self.last_signal_time = now
        
        # إشعار
        try:
            notification.notify(title=f"📊 إشارة {direction}", message=f"{signal_type} - ثقة: {conf}%", timeout=2)
        except:
            pass
        
        return True, reason
    
    def detect_reversal(self, prices, current_momentum_dir):
        """اكتشاف بداية التراجع - نهاية الاندفاع وبداية العكس"""
        if len(prices) < 10 or not current_momentum_dir:
            return False, None
        
        avg_velocity, avg_acceleration, velocities = self.calculate_momentum(prices)
        if avg_velocity is None:
            return False, None
        
        # علامات التراجع:
        # 1. تباطؤ السرعة بشكل كبير
        # 2. عكس التسارع
        # 3. تغير في اتجاه السرعة الأخيرة
        
        velocity_slowdown = False
        acceleration_reversal = False
        velocity_reversal = False
        
        # تباطؤ السرعة
        if self.last_velocity != 0:
            velocity_change = abs(avg_velocity) - abs(self.last_velocity)
            if velocity_change < -0.00005:  # تباطؤ كبير
                velocity_slowdown = True
        
        # عكس التسارع
        if self.last_acceleration != 0:
            if (avg_acceleration > 0 and self.last_acceleration < 0) or \
               (avg_acceleration < 0 and self.last_acceleration > 0):
                acceleration_reversal = True
        
        # عكس اتجاه السرعة
        if current_momentum_dir == "UP" and avg_velocity < -0.00005:
            velocity_reversal = True
        elif current_momentum_dir == "DOWN" and avg_velocity > 0.00005:
            velocity_reversal = True
        
        # تحديث القيم الأخيرة
        self.last_velocity = avg_velocity
        self.last_acceleration = avg_acceleration
        
        # التراجع يحدث إذا كان هناك عكس في السرعة أو تباطؤ كبير + عكس تسارع
        reversal_detected = velocity_reversal or (velocity_slowdown and acceleration_reversal)
        
        if reversal_detected:
            new_direction = "DOWN" if current_momentum_dir == "UP" else "UP"
            return True, new_direction
        
        return False, None
    
    def detect_peaks_and_valleys(self, prices):
        """اكتشاف القمم والقيعان"""
        if len(prices) < 5:
            return [], []
        
        peaks = []
        valleys = []
        
        for i in range(2, len(prices) - 2):
            # قمة: السعر الحالي أعلى من الجيران
            if prices[i] > prices[i-1] and prices[i] > prices[i-2] and \
               prices[i] > prices[i+1] and prices[i] > prices[i+2]:
                peaks.append(prices[i])
            
            # قاع: السعر الحالي أقل من الجيران
            if prices[i] < prices[i-1] and prices[i] < prices[i-2] and \
               prices[i] < prices[i+1] and prices[i] < prices[i+2]:
                valleys.append(prices[i])
        
        return peaks, valleys
    
    def analyze_support_resistance(self, prices):
        """تحليل مستويات الدعم والمقاومة"""
        if len(prices) < 10:
            return [], []
        
        peaks, valleys = self.detect_peaks_and_valleys(prices)
        
        # تحديد مستويات الدعم (القيعان المتكررة)
        support_levels = []
        if valleys:
            valley_array = np.array(valleys)
            tolerance = 0.0002
            for v in valleys:
                nearby = [x for x in valleys if abs(x - v) <= tolerance and x != v]
                if len(nearby) >= 1:  # قاع متكرر
                    avg_level = sum([v] + nearby) / (len(nearby) + 1)
                    if avg_level not in support_levels:
                        support_levels.append(avg_level)
        
        # تحديد مستويات المقاومة (القمم المتكررة)
        resistance_levels = []
        if peaks:
            peak_array = np.array(peaks)
            tolerance = 0.0002
            for p in peaks:
                nearby = [x for x in peaks if abs(x - p) <= tolerance and x != p]
                if len(nearby) >= 1:  # قمة متكررة
                    avg_level = sum([p] + nearby) / (len(nearby) + 1)
                    if avg_level not in resistance_levels:
                        resistance_levels.append(avg_level)
        
        return support_levels, resistance_levels
    
    def analyze_bounces_and_breakthroughs(self, prices):
        """تحليل نقاط الارتداد والاختراق"""
        if len(prices) < 15:
            return [], []
        
        bounces = []
        breakthroughs = []
        
        support_levels, resistance_levels = self.analyze_support_resistance(prices)
        
        for i in range(5, len(prices)):
            current_price = prices[i]
            previous_prices = prices[:i]
            
            # التحقق من الارتداد من الدعم
            for support in support_levels:
                if abs(previous_prices[-1] - support) < 0.0001 and current_price > previous_prices[-1]:
                    bounces.append((support, "SUPPORT", i))
            
            # التحقق من الارتداد من المقاومة
            for resistance in resistance_levels:
                if abs(previous_prices[-1] - resistance) < 0.0001 and current_price < previous_prices[-1]:
                    bounces.append((resistance, "RESISTANCE", i))
            
            # التحقق من الاختراق
            for resistance in resistance_levels:
                if previous_prices[-1] < resistance and current_price > resistance:
                    breakthroughs.append((resistance, "RESISTANCE_BREAK", i))
            
            for support in support_levels:
                if previous_prices[-1] > support and current_price < support:
                    breakthroughs.append((support, "SUPPORT_BREAK", i))
        
        return bounces, breakthroughs
    
    def calculate_price_momentum_score(self, prices):
        """حساب درجة الزخم السعري - دالة حصرية"""
        if len(prices) < 10:
            return 0
        
        # حساب الزخم بناءً على التغيرات السعرية
        price_changes = []
        for i in range(1, len(prices)):
            price_changes.append(prices[i] - prices[i-1])
        
        # حساب متوسط التغيرات
        avg_change = np.mean(price_changes)
        std_change = np.std(price_changes) if len(price_changes) > 1 else 0
        
        # حساب درجة الزخم
        if std_change == 0:
            return 0
        
        momentum_score = (avg_change / std_change) * 100
        return momentum_score
    
    def detect_trend_strength(self, prices):
        """اكتشاف قوة الاتجاه - دالة حصرية"""
        if len(prices) < 15:
            return 0, "NEUTRAL"
        
        # حساب المتوسط المتحرك
        ma_short = np.mean(prices[-5:])
        ma_long = np.mean(prices[-15:])
        
        # حساب الفرق بين المتوسطين
        ma_diff = ma_short - ma_long
        
        # حساب قوة الاتجاه
        price_range = np.max(prices) - np.min(prices)
        if price_range == 0:
            return 0, "NEUTRAL"
        
        trend_strength = (abs(ma_diff) / price_range) * 100
        
        # تحديد الاتجاه
        if ma_diff > 0:
            direction = "BULLISH"
        elif ma_diff < 0:
            direction = "BEARISH"
        else:
            direction = "NEUTRAL"
        
        return trend_strength, direction
    
    def calculate_volatility_index(self, prices):
        """حساب مؤشر التقلب - دالة حصرية"""
        if len(prices) < 10:
            return 0
        
        # حساب التغيرات السعرية
        returns = []
        for i in range(1, len(prices)):
            if prices[i-1] != 0:
                returns.append((prices[i] - prices[i-1]) / prices[i-1])
        
        if not returns:
            return 0
        
        # حساب الانحراف المعياري للعوائد
        volatility = np.std(returns) * 100
        return volatility
    
    def detect_price_consolidation(self, prices):
        """اكتشاف تكتل السعر - دالة حصرية"""
        if len(prices) < 20:
            return False, 0
        
        # حساب نطاق السعر
        price_range = np.max(prices) - np.min(prices)
        avg_price = np.mean(prices)
        
        # حساب نسبة النطاق إلى السعر المتوسط
        range_ratio = (price_range / avg_price) * 100
        
        # إذا كان النطاق صغير جداً، فهناك تكتل
        is_consolidating = range_ratio < 0.05
        
        return is_consolidating, range_ratio
    
    def predict_price_direction(self, prices):
        """التنبؤ باتجاه السعر - دالة حصرية"""
        if len(prices) < 15:
            return None, 0
        
        # حساب الزخم
        momentum_score = self.calculate_price_momentum_score(prices)
        
        # حساب قوة الاتجاه
        trend_strength, trend_direction = self.detect_trend_strength(prices)
        
        # حساب التقلب
        volatility = self.calculate_volatility_index(prices)
        
        # التنبؤ بالاتجاه
        prediction_score = 0
        
        if momentum_score > 0:
            prediction_score += momentum_score * 0.4
        else:
            prediction_score += momentum_score * 0.4
        
        if trend_direction == "BULLISH":
            prediction_score += trend_strength * 0.3
        elif trend_direction == "BEARISH":
            prediction_score -= trend_strength * 0.3
        
        # تعديل بناءً على التقلب
        if volatility > 0.5:
            prediction_score *= 0.8  # تقليل الثقة في التقلب العالي
        
        # تحديد الاتجاه المتوقع
        if prediction_score > 10:
            return "UP", abs(prediction_score)
        elif prediction_score < -10:
            return "DOWN", abs(prediction_score)
        else:
            return None, 0
    
    def analyze_market_structure(self, prices):
        """تحليل هيكل السوق - دالة حصرية"""
        if len(prices) < 20:
            return "UNKNOWN", 0
        
        peaks, valleys = self.detect_peaks_and_valleys(prices)
        
        # تحليل نمط القمم والقيعان
        if len(peaks) >= 2 and len(valleys) >= 2:
            # ترتيب القمم والقيعان
            peaks_sorted = sorted(peaks)
            valleys_sorted = sorted(valleys)
            
            # تحديد الاتجاه العام
            if peaks_sorted[-1] > peaks_sorted[-2] and valleys_sorted[-1] > valleys_sorted[-2]:
                return "HIGHER_HIGHS_HIGHER_LOWS", 85  # اتجاه صاعد قوي
            elif peaks_sorted[-1] < peaks_sorted[-2] and valleys_sorted[-1] < valleys_sorted[-2]:
                return "LOWER_HIGHS_LOWER_LOWS", 85  # اتجاه هابط قوي
            elif peaks_sorted[-1] > peaks_sorted[-2] and valleys_sorted[-1] < valleys_sorted[-2]:
                return "EXPANDING_RANGE", 60  # توسع النطاق
            elif peaks_sorted[-1] < peaks_sorted[-2] and valleys_sorted[-1] > valleys_sorted[-2]:
                return "CONTRACTING_RANGE", 60  # تقلص النطاق
        
        return "UNCLEAR", 30
    
    def detect_breakout_potential(self, prices):
        """اكتشاف احتمال الاختراق - دالة حصرية"""
        if len(prices) < 15:
            return False, None, 0
        
        support_levels, resistance_levels = self.analyze_support_resistance(prices)
        current_price = prices[-1]
        
        # التحقق من القرب من مستوى مقاومة
        for resistance in resistance_levels:
            distance = abs(current_price - resistance)
            if distance < 0.0001:
                # حساب قوة الاختراق المحتمل
                momentum_score = self.calculate_price_momentum_score(prices)
                if momentum_score > 5:
                    return True, "RESISTANCE_BREAKOUT", momentum_score
        
        # التحقق من القرب من مستوى دعم
        for support in support_levels:
            distance = abs(current_price - support)
            if distance < 0.0001:
                # حساب قوة الاختراق المحتمل
                momentum_score = self.calculate_price_momentum_score(prices)
                if momentum_score < -5:
                    return True, "SUPPORT_BREAKOUT", abs(momentum_score)
        
        return False, None, 0
    
    def calculate_rsi_like_indicator(self, prices, period=14):
        """حساب مؤشر مشابه لـ RSI - دالة حصرية"""
        if len(prices) < period + 1:
            return 50
        
        gains = []
        losses = []
        
        for i in range(1, len(prices)):
            change = prices[i] - prices[i-1]
            if change > 0:
                gains.append(change)
                losses.append(0)
            else:
                gains.append(0)
                losses.append(abs(change))
        
        if len(gains) < period:
            return 50
        
        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])
        
        if avg_loss == 0:
            return 100
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    def learn_from_signal_performance(self, signal_type, success):
        """التعلم من أداء الإشارات السابقة - دالة حصرية"""
        if signal_type not in self.signal_performance:
            self.signal_performance[signal_type] = {'total': 0, 'success': 0}
        
        self.signal_performance[signal_type]['total'] += 1
        if success:
            self.signal_performance[signal_type]['success'] += 1
        
        # تحديث أوزان المؤشرات بناءً على الأداء
        if self.signal_performance[signal_type]['total'] >= 5:
            success_rate = self.signal_performance[signal_type]['success'] / self.signal_performance[signal_type]['total']
            
            # زيادة الوزن إذا كان الأداء جيداً
            if success_rate > 0.7:
                if signal_type in self.indicator_weights:
                    self.indicator_weights[signal_type] = min(1.2, self.indicator_weights[signal_type] + 0.05)
            # تقليل الوزن إذا كان الأداء ضعيفاً
            elif success_rate < 0.5:
                if signal_type in self.indicator_weights:
                    self.indicator_weights[signal_type] = max(0.5, self.indicator_weights[signal_type] - 0.05)
    
    def calculate_weighted_signal_score(self, breakout_detected, momentum_score, trend_strength, market_structure, rsi_value):
        """حساب درجة الإشارة الموزونة - دالة حصرية"""
        total_score = 0
        max_score = 0
        
        # وزن الاختراق
        if breakout_detected:
            total_score += 100 * self.indicator_weights['breakout']
            max_score += 100 * 1.2
        
        # وزن الزخم
        momentum_weight = abs(momentum_score) / 10
        total_score += momentum_weight * 100 * self.indicator_weights['momentum']
        max_score += 100 * 1.2
        
        # وزن الاتجاه
        total_score += trend_strength * self.indicator_weights['trend']
        max_score += 100 * 1.2
        
        # وزن الهيكل
        if market_structure in ["HIGHER_HIGHS_HIGHER_LOWS", "LOWER_HIGHS_LOWER_LOWS"]:
            total_score += 80 * self.indicator_weights['structure']
            max_score += 100 * 1.2
        
        # وزن RSI
        if rsi_value > 70 or rsi_value < 30:
            total_score += 75 * self.indicator_weights['rsi']
            max_score += 100 * 1.2
        
        # حساب النسبة المئوية الموزونة
        if max_score > 0:
            weighted_score = (total_score / max_score) * 100
        else:
            weighted_score = 50
        
        return weighted_score
    
    def detect_candlestick_patterns(self, prices):
        """اكتشاف أنماط الشموع المعقدة - دالة حصرية"""
        if len(prices) < 5:
            return None, 0
        
        patterns = []
        pattern_strength = 0
        
        # حساب الفروق بين الأسعار
        price_changes = [prices[i] - prices[i-1] for i in range(1, len(prices))]
        
        # نمط المطرقة (Hammer) - شمعة صغيرة مع ذيل طويل
        if len(price_changes) >= 3:
            last_change = price_changes[-1]
            prev_change = price_changes[-2]
            prev_prev_change = price_changes[-3]
            
            # المطرقة الصاعدة
            if abs(prev_change) < 0.0001 and abs(prev_prev_change) < 0.0001 and last_change > 0.0002:
                patterns.append("HAMMER_BULLISH")
                pattern_strength += 30
            
            # المطرقة الهابطة
            if abs(prev_change) < 0.0001 and abs(prev_prev_change) < 0.0001 and last_change < -0.0002:
                patterns.append("HAMMER_BEARISH")
                pattern_strength += 30
        
        # نمط الابتلاع (Engulfing) - شمعة كبيرة تبتلع الشمعة السابقة
        if len(price_changes) >= 2:
            if abs(price_changes[-1]) > abs(price_changes[-2]) * 2:
                if price_changes[-1] > 0 and price_changes[-2] < 0:
                    patterns.append("BULLISH_ENGULFING")
                    pattern_strength += 40
                elif price_changes[-1] < 0 and price_changes[-2] > 0:
                    patterns.append("BEARISH_ENGULFING")
                    pattern_strength += 40
        
        # نمط النجمة الصباحية (Morning Star) - ثلاث شموع تدل على الانعكاس
        if len(price_changes) >= 3:
            if price_changes[-3] < 0 and abs(price_changes[-2]) < 0.0001 and price_changes[-1] > 0:
                patterns.append("MORNING_STAR")
                pattern_strength += 35
        
        # نمط النجمة المسائية (Evening Star) - ثلاث شموع تدل على الانعكاس الهابط
        if len(price_changes) >= 3:
            if price_changes[-3] > 0 and abs(price_changes[-2]) < 0.0001 and price_changes[-1] < 0:
                patterns.append("EVENING_STAR")
                pattern_strength += 35
        
        # نمط الثلاثة البيضاء (Three White Soldiers) - ثلاث شموع صاعدة متتالية
        if len(price_changes) >= 3:
            if all(change > 0.0001 for change in price_changes[-3:]):
                patterns.append("THREE_WHITE_SOLDIERS")
                pattern_strength += 45
        
        # نمط الثلاثة السوداء (Three Black Crows) - ثلاث شموع هابطة متتالية
        if len(price_changes) >= 3:
            if all(change < -0.0001 for change in price_changes[-3:]):
                patterns.append("THREE_BLACK_CROWS")
                pattern_strength += 45
        
        if patterns:
            return patterns[0], pattern_strength
        return None, 0
    
    def analyze_multiple_timeframes(self, prices):
        """تحليل متعدد الأطر الزمنية - دالة حصرية"""
        if len(prices) < 10:
            return None, 0
        
        # تحديث الأطر الزمنية
        self.timeframe_analysis['short'] = prices[-5:] if len(prices) >= 5 else prices
        self.timeframe_analysis['medium'] = prices[-15:] if len(prices) >= 15 else prices
        self.timeframe_analysis['long'] = prices[-30:] if len(prices) >= 30 else prices
        
        # تحليل كل إطار زمني
        short_trend, _ = self.detect_trend_strength(self.timeframe_analysis['short'])
        medium_trend, _ = self.detect_trend_strength(self.timeframe_analysis['medium'])
        long_trend, _ = self.detect_trend_strength(self.timeframe_analysis['long'])
        
        # حساب الاتجاه الموحد
        bullish_count = 0
        bearish_count = 0
        
        if short_trend == "BULLISH":
            bullish_count += 1
        elif short_trend == "BEARISH":
            bearish_count += 1
        
        if medium_trend == "BULLISH":
            bullish_count += 1
        elif medium_trend == "BEARISH":
            bearish_count += 1
        
        if long_trend == "BULLISH":
            bullish_count += 1
        elif long_trend == "BEARISH":
            bearish_count += 1
        
        # تحديد الاتجاه الموحد
        if bullish_count >= 2:
            unified_trend = "BULLISH"
            strength = (bullish_count / 3) * 100
        elif bearish_count >= 2:
            unified_trend = "BEARISH"
            strength = (bearish_count / 3) * 100
        else:
            unified_trend = "NEUTRAL"
            strength = 50
        
        return unified_trend, strength
    
    def detect_triangle_patterns(self, prices):
        """اكتشاف المثلثات الصاعدة والهابطة - دالة حصرية متقدمة"""
        if len(prices) < 15:
            return None, 0
        
        # اكتشاف القمم والقيعان
        peaks = []
        valleys = []
        
        for i in range(2, len(prices) - 2):
            if prices[i] > prices[i-1] and prices[i] > prices[i-2] and prices[i] > prices[i+1] and prices[i] > prices[i+2]:
                peaks.append((i, prices[i]))
            elif prices[i] < prices[i-1] and prices[i] < prices[i-2] and prices[i] < prices[i+1] and prices[i] < prices[i+2]:
                valleys.append((i, prices[i]))
        
        if len(peaks) < 2 or len(valleys) < 2:
            return None, 0
        
        # تحليل المثلث الصاعد
        # القمم تنخفض والقيعان ترتفع
        if len(peaks) >= 2 and len(valleys) >= 2:
            peak_trend = peaks[-1][1] < peaks[-2][1]  # القمم تنخفض
            valley_trend = valleys[-1][1] > valleys[-2][1]  # القيعان ترتفع
            
            if peak_trend and valley_trend:
                # مثلث صاعد
                convergence_rate = (peaks[0][1] - peaks[-1][1]) / (peaks[0][1] - valleys[-1][1])
                return "ASCENDING_TRIANGLE", min(90, convergence_rate * 100)
        
        # تحليل المثلث الهابط
        # القمم ترتفع والقيعان تنخفض
        if len(peaks) >= 2 and len(valleys) >= 2:
            peak_trend = peaks[-1][1] > peaks[-2][1]  # القمم ترتفع
            valley_trend = valleys[-1][1] < valleys[-2][1]  # القيعان تنخفض
            
            if peak_trend and valley_trend:
                # مثلث هابط
                convergence_rate = (valleys[0][1] - valleys[-1][1]) / (peaks[-1][1] - valleys[0][1])
                return "DESCENDING_TRIANGLE", min(90, convergence_rate * 100)
        
        return None, 0
    
    def detect_n_structure(self, prices):
        """اكتشاف هيكل حرف N (قمم وقيعان) - دالة حصرية متقدمة"""
        if len(prices) < 10:
            return None, 0
        
        # اكتشاف القمم والقيعان
        peaks = []
        valleys = []
        
        for i in range(2, len(prices) - 2):
            if prices[i] > prices[i-1] and prices[i] > prices[i-2] and prices[i] > prices[i+1] and prices[i] > prices[i+2]:
                peaks.append((i, prices[i]))
            elif prices[i] < prices[i-1] and prices[i] < prices[i-2] and prices[i] < prices[i+1] and prices[i] < prices[i+2]:
                valleys.append((i, prices[i]))
        
        if len(peaks) < 2 or len(valleys) < 1:
            return None, 0
        
        # تحليل هيكل N صاعد (قمة - قاع - قمة أعلى)
        if len(peaks) >= 2 and len(valleys) >= 1:
            for i in range(len(peaks) - 1):
                for j in range(len(valleys)):
                    if peaks[i][0] < valleys[j][0] < peaks[i+1][0]:
                        # قمة - قاع - قمة
                        if peaks[i+1][1] > peaks[i][1]:
                            # N صاعد
                            strength = (peaks[i+1][1] - peaks[i][1]) / peaks[i][1] * 100
                            return "BULLISH_N", min(85, strength * 10)
                        elif peaks[i+1][1] < peaks[i][1]:
                            # N هابط
                            strength = (peaks[i][1] - peaks[i+1][1]) / peaks[i][1] * 100
                            return "BEARISH_N", min(85, strength * 10)
        
        return None, 0
    
    def detect_trend_change(self, prices):
        """اكتشاف تغير اتجاه السوق - دالة حصرية متقدمة"""
        if len(prices) < 20:
            return None, 0
        
        # تحليل الاتجاه في النصف الأول والنصف الثاني
        first_half = prices[:len(prices)//2]
        second_half = prices[len(prices)//2:]
        
        first_strength, first_trend = self.detect_trend_strength(first_half)
        second_strength, second_trend = self.detect_trend_strength(second_half)
        
        # إذا تغير الاتجاه
        if first_trend != second_trend and first_strength > 50 and second_strength > 50:
            change_strength = (first_strength + second_strength) / 2
            if second_trend == "BULLISH":
                return "TREND_CHANGE_TO_BULLISH", change_strength
            elif second_trend == "BEARISH":
                return "TREND_CHANGE_TO_BEARISH", change_strength
        
        return None, 0
    
    def detect_trendline_breakout(self, prices):
        """اكتشاف اختراق خط الاتجاه - دالة حصرية متقدمة"""
        if len(prices) < 15:
            return None, 0
        
        # حساب خط الاتجاه الصاعد (قاع - قاع)
        valleys = []
        for i in range(2, len(prices) - 2):
            if prices[i] < prices[i-1] and prices[i] < prices[i-2] and prices[i] < prices[i+1] and prices[i] < prices[i+2]:
                valleys.append((i, prices[i]))
        
        if len(valleys) >= 2:
            # حساب خط الاتجاه الصاعد
            x1, y1 = valleys[0]
            x2, y2 = valleys[-1]
            
            # معادلة الخط: y = mx + b
            m = (y2 - y1) / (x2 - x1)
            b = y1 - m * x1
            
            # التحقق من الاختراق الحالي
            current_x = len(prices) - 1
            current_y = prices[-1]
            trendline_y = m * current_x + b
            
            if current_y < trendline_y * 0.99:  # اختراق خط الاتجاه الصاعد
                breakout_strength = (trendline_y - current_y) / trendline_y * 100
                return "BULLISH_TRENDLINE_BREAKOUT", min(85, breakout_strength * 5)
        
        # حساب خط الاتجاه الهابط (قمة - قمة)
        peaks = []
        for i in range(2, len(prices) - 2):
            if prices[i] > prices[i-1] and prices[i] > prices[i-2] and prices[i] > prices[i+1] and prices[i] > prices[i+2]:
                peaks.append((i, prices[i]))
        
        if len(peaks) >= 2:
            # حساب خط الاتجاه الهابط
            x1, y1 = peaks[0]
            x2, y2 = peaks[-1]
            
            # معادلة الخط: y = mx + b
            m = (y2 - y1) / (x2 - x1)
            b = y1 - m * x1
            
            # التحقق من الاختراق الحالي
            current_x = len(prices) - 1
            current_y = prices[-1]
            trendline_y = m * current_x + b
            
            if current_y > trendline_y * 1.01:  # اختراق خط الاتجاه الهابط
                breakout_strength = (current_y - trendline_y) / trendline_y * 100
                return "BEARISH_TRENDLINE_BREAKOUT", min(85, breakout_strength * 5)
        
        return None, 0
    
    def detect_support_resistance_breakout_advanced(self, prices):
        """اكتشاف اختراق دعم المقاومة المتقدم - دالة حصرية"""
        if len(prices) < 20:
            return None, 0
        
        # حساب مستويات الدعم والمقاومة
        support_levels, resistance_levels = self.analyze_support_resistance(prices)
        
        if not support_levels and not resistance_levels:
            return None, 0
        
        current_price = prices[-1]
        
        # التحقق من اختراق المقاومة
        for level in resistance_levels:
            if current_price > level * 1.001:  # اختراق المقاومة
                breakout_strength = (current_price - level) / level * 100
                return "RESISTANCE_BREAKOUT_ADVANCED", min(85, breakout_strength * 10)
        
        # التحقق من اختراق الدعم
        for level in support_levels:
            if current_price < level * 0.999:  # اختراق الدعم
                breakout_strength = (level - current_price) / level * 100
                return "SUPPORT_BREAKOUT_ADVANCED", min(85, breakout_strength * 10)
        
        return None, 0
    
    def predict_price_movement(self, prices):
        """التنبؤ بحركة السعر باستخدام تحليل إحصائي متقدم - دالة حصرية"""
        if len(prices) < 15:
            return None, 0
        
        # تحليل الزخم المتعدد
        short_momentum = prices[-1] - prices[-5] if len(prices) >= 5 else 0
        medium_momentum = prices[-1] - prices[-10] if len(prices) >= 10 else 0
        long_momentum = prices[-1] - prices[-15] if len(prices) >= 15 else 0
        
        # تحليل التقلب
        volatility = np.std(prices[-10:]) if len(prices) >= 10 else 0
        avg_price = np.mean(prices[-10:]) if len(prices) >= 10 else prices[-1]
        
        # حساب الاتجاه المتوقع
        momentum_score = (short_momentum * 0.5 + medium_momentum * 0.3 + long_momentum * 0.2)
        
        # تحديد القوة بناءً على التقلب
        if volatility > 0:
            strength = abs(momentum_score) / volatility * 100
        else:
            strength = 50
        
        # التنبؤ بالاتجاه
        if momentum_score > avg_price * 0.001:
            return "BULLISH_PREDICTION", min(90, strength)
        elif momentum_score < -avg_price * 0.001:
            return "BEARISH_PREDICTION", min(90, strength)
        else:
            return "NEUTRAL_PREDICTION", 50
    
    def detect_market_type(self, pair_name):
        """اكتشاف نوع السوق (OTC أو الحقيقي) - دالة حصرية"""
        if not pair_name:
            return "OTC"
        
        for keyword in self.otc_keywords:
            if keyword in pair_name.upper():
                return "OTC"
        
        return "REAL"
    
    def start_trade(self, direction, pair, duration=60):
        """بدء صفقة جديدة - دالة حصرية"""
        start_time = time.time()
        self.active_trade = {
            'direction': direction,
            'pair': pair,
            'start_time': start_time,
            'duration': duration,
            'entry_price': self.last_valid_price if self.last_valid_price else 0,
            'market_type': self.market_type
        }
        self.trade_start_time = start_time
        self.trade_duration = duration
        self.trade_end_time = start_time + duration  # وقت نهاية دقيق
        
        # إشعار للواجهة
        self.queue.put({
            "state": "TRADE_STARTED",
            "direction": direction,
            "pair": pair,
            "duration": duration,
            "market_type": self.market_type
        })
    
    def end_trade(self, result):
        """إنهاء الصفقة النشطة - دالة حصرية"""
        if not self.active_trade:
            return
        
        trade_record = {
            'direction': self.active_trade['direction'],
            'pair': self.active_trade['pair'],
            'start_time': self.active_trade['start_time'],
            'end_time': time.time(),
            'duration': self.active_trade['duration'],
            'entry_price': self.active_trade['entry_price'],
            'exit_price': self.last_valid_price if self.last_valid_price else 0,
            'result': result,  # 'WIN' أو 'LOSS'
            'market_type': self.active_trade['market_type']
        }
        
        # إضافة للسجل
        self.trade_history.append(trade_record)
        if len(self.trade_history) > self.max_trade_history:
            self.trade_history.pop(0)
        
        # إرسال السجل للواجهة
        self.queue.put({
            "state": "TRADE_ENDED",
            "trade": trade_record,
            "history": self.trade_history
        })
        
        # إعادة تعيين
        self.active_trade = None
        self.trade_start_time = None
    
    def get_trade_statistics(self):
        """حساب إحصائيات الصفقات - دالة حصرية"""
        if not self.trade_history:
            return {
                'total': 0,
                'wins': 0,
                'losses': 0,
                'win_rate': 0,
                'otc_trades': 0,
                'real_trades': 0
            }
        
        total = len(self.trade_history)
        wins = sum(1 for trade in self.trade_history if trade['result'] == 'WIN')
        losses = total - wins
        win_rate = (wins / total * 100) if total > 0 else 0
        otc_trades = sum(1 for trade in self.trade_history if trade['market_type'] == 'OTC')
        real_trades = total - otc_trades
        
        return {
            'total': total,
            'wins': wins,
            'losses': losses,
            'win_rate': win_rate,
            'otc_trades': otc_trades,
            'real_trades': real_trades
        }
    
    def set_market_type(self, market_type):
        """تغيير نوع السوق - دالة حصرية"""
        self.market_type = market_type
        self.queue.put({
            "state": "MARKET_TYPE_CHANGED",
            "market_type": market_type
        })
    
    def start_single_analysis(self):
        """بدء تحليل مرة واحدة"""
        self.mode = "single"
        self.cycle_start_time = time.time()
        self.cycle_active = True
        self.early_signal_sent = False
        self.price_history = []
        self.momentum_direction = None
        self.momentum_start_time = None
        self.momentum_strength = 0
        self.entry_points_sent = []
        self.reversal_detected = False
        self.reversal_signal_sent = False
        self.last_velocity = 0
        self.last_acceleration = 0
        self.support_levels = []
        self.resistance_levels = []
        self.bounce_points = []
        self.breakthrough_points = []
        self.last_signal_direction = None
        self.last_signal_time = 0
        self.confirmation_signal_sent = False
    
    def start_continuous_monitoring(self):
        """بدء المراقبة المستمرة"""
        self.mode = "continuous"
        self.cycle_start_time = time.time()
        self.cycle_active = True
        self.early_signal_sent = False
        self.price_history = []
        self.momentum_direction = None
        self.momentum_start_time = None
        self.momentum_strength = 0
        self.entry_points_sent = []
        self.reversal_detected = False
        self.reversal_signal_sent = False
        self.last_velocity = 0
        self.last_acceleration = 0
        self.support_levels = []
        self.resistance_levels = []
        self.bounce_points = []
        self.breakthrough_points = []
        self.last_signal_direction = None
        self.last_signal_time = 0
        self.confirmation_signal_sent = False
    
    def stop_analysis(self):
        """إيقاف التحليل"""
        self.mode = "idle"
        self.cycle_active = False
        self.early_signal_sent = False
        self.price_buffer = []
        self.last_valid_price = None
        self.momentum_direction = None
        self.momentum_start_time = None
        self.momentum_strength = 0
        self.entry_points_sent = []
        self.reversal_detected = False
        self.reversal_signal_sent = False
        self.last_velocity = 0
        self.last_acceleration = 0
        self.support_levels = []
        self.resistance_levels = []
        self.bounce_points = []
        self.breakthrough_points = []
        self.last_signal_direction = None
        self.last_signal_time = 0
        self.confirmation_signal_sent = False
    
    def filter_price(self, new_price):
        """فلترة خفيفة للأسعار - السماح بالتغيرات الطبيعية"""
        if new_price is None:
            return None
        
        # أول سعر
        if self.last_valid_price is None:
            self.last_valid_price = new_price
            self.price_buffer.append(new_price)
            if len(self.price_buffer) > self.buffer_size:
                self.price_buffer.pop(0)
            return new_price
        
        # السماح بتغيرات أكبر - 5% بدلاً من 1%
        max_change = self.last_valid_price * 0.05
        if abs(new_price - self.last_valid_price) > max_change:
            # تغير كبير جداً - قد يكون خطأ قراءة، لكن نسمح به أحياناً
            # فقط إذا كان التغير منطقي
            if new_price > 0.001 and new_price < 100:
                self.last_valid_price = new_price
                self.price_buffer = [new_price]
                return new_price
            return self.last_valid_price
        
        # إضافة للبفر
        self.price_buffer.append(new_price)
        if len(self.price_buffer) > self.buffer_size:
            self.price_buffer.pop(0)
        
        # استخدام آخر سعر مباشرة للسرعة
        self.last_valid_price = new_price
        return new_price
    
    def run(self):
        coords = self.config["coordinates"]
        while self.is_running:
            now = time.time()
            
            # العداد الجديد: يبدأ من لحظة الضغط على الزر - لا يتوقف أبداً
            if self.cycle_active and self.cycle_start_time:
                elapsed = now - self.cycle_start_time
                countdown = max(0, int(self.analysis_duration - elapsed))
                # عند الوصول للصفر، إرسال إشارة ثابتة بناءً على التحليل الحقيقي
                if countdown == 0:
                    # إرسال إشارة ثابتة عند الصفر - تعتمد على التحليل الحقيقي للسوق
                    signal_reason = ""
                    final_direction = None
                    conf = 70
                    
                    if len(self.price_history) >= 10:
                        # تحليل شامل للسوق
                        trend_strength, trend_direction = self.detect_trend_strength(self.price_history)
                        momentum_score = self.calculate_price_momentum_score(self.price_history)
                        volatility = self.calculate_volatility_index(self.price_history)
                        market_structure, structure_conf = self.analyze_market_structure(self.price_history)
                        breakout_detected, breakout_type, breakout_strength = self.detect_breakout_potential(self.price_history)
                        rsi_value = self.calculate_rsi_like_indicator(self.price_history)
                        
                        # حساب الدرجة الموزونة للإشارة
                        weighted_score = self.calculate_weighted_signal_score(
                            breakout_detected, momentum_score, trend_strength, market_structure, rsi_value
                        )
                        
                        # اكتشاف أنماط الشموع
                        candlestick_pattern, pattern_strength = self.detect_candlestick_patterns(self.price_history)
                        
                        # تحليل متعدد الأطر الزمنية
                        unified_trend, timeframe_strength = self.analyze_multiple_timeframes(self.price_history)
                        
                        # تحليل الأنماط المتقدمة
                        triangle_pattern, triangle_strength = self.detect_triangle_patterns(self.price_history)
                        n_structure, n_strength = self.detect_n_structure(self.price_history)
                        trend_change, change_strength = self.detect_trend_change(self.price_history)
                        trendline_breakout, breakout_line_strength = self.detect_trendline_breakout(self.price_history)
                        sr_breakout_advanced, sr_advanced_strength = self.detect_support_resistance_breakout_advanced(self.price_history)
                        price_prediction, prediction_strength = self.predict_price_movement(self.price_history)
                        
                        # تحديد الاتجاه بناءً على التحليل الشامل مع الوزن الموزون
                        if triangle_pattern:
                            # المثلثات لها أولوية قصوى
                            if triangle_pattern == "ASCENDING_TRIANGLE":
                                final_direction = "BUY"
                                signal_reason = f"مثلث صاعد (قوة: {triangle_strength:.1f})"
                                conf = min(90, 70 + triangle_strength / 2)
                            elif triangle_pattern == "DESCENDING_TRIANGLE":
                                final_direction = "SELL"
                                signal_reason = f"مثلث هابط (قوة: {triangle_strength:.1f})"
                                conf = min(90, 70 + triangle_strength / 2)
                        elif n_structure:
                            # هيكل حرف N له أولوية عالية جداً
                            if n_structure == "BULLISH_N":
                                final_direction = "BUY"
                                signal_reason = f"هيكل N صاعد (قوة: {n_strength:.1f})"
                                conf = min(88, 70 + n_strength / 2)
                            elif n_structure == "BEARISH_N":
                                final_direction = "SELL"
                                signal_reason = f"هيكل N هابط (قوة: {n_strength:.1f})"
                                conf = min(88, 70 + n_strength / 2)
                        elif trend_change:
                            # تغير الاتجاه له أولوية عالية جداً
                            if trend_change == "TREND_CHANGE_TO_BULLISH":
                                final_direction = "BUY"
                                signal_reason = f"تغير الاتجاه إلى صاعد (قوة: {change_strength:.1f})"
                                conf = min(88, 70 + change_strength / 3)
                            elif trend_change == "TREND_CHANGE_TO_BEARISH":
                                final_direction = "SELL"
                                signal_reason = f"تغير الاتجاه إلى هابط (قوة: {change_strength:.1f})"
                                conf = min(88, 70 + change_strength / 3)
                        elif trendline_breakout:
                            # اختراق خط الاتجاه له أولوية عالية
                            if trendline_breakout == "BULLISH_TRENDLINE_BREAKOUT":
                                final_direction = "BUY"
                                signal_reason = f"اختراق خط الاتجاه الصاعد (قوة: {breakout_line_strength:.1f})"
                                conf = min(87, 70 + breakout_line_strength / 2)
                            elif trendline_breakout == "BEARISH_TRENDLINE_BREAKOUT":
                                final_direction = "SELL"
                                signal_reason = f"اختراق خط الاتجاه الهابط (قوة: {breakout_line_strength:.1f})"
                                conf = min(87, 70 + breakout_line_strength / 2)
                        elif sr_breakout_advanced:
                            # اختراق دعم المقاومة المتقدم
                            if sr_breakout_advanced == "RESISTANCE_BREAKOUT_ADVANCED":
                                final_direction = "BUY"
                                signal_reason = f"اختراق مقاومة متقدم (قوة: {sr_advanced_strength:.1f})"
                                conf = min(86, 70 + sr_advanced_strength / 2)
                            elif sr_breakout_advanced == "SUPPORT_BREAKOUT_ADVANCED":
                                final_direction = "SELL"
                                signal_reason = f"اختراق دعم متقدم (قوة: {sr_advanced_strength:.1f})"
                                conf = min(86, 70 + sr_advanced_strength / 2)
                        elif candlestick_pattern:
                            # أنماط الشموع لها أولوية عالية
                            if candlestick_pattern in ["HAMMER_BULLISH", "BULLISH_ENGULFING", "MORNING_STAR", "THREE_WHITE_SOLDIERS"]:
                                final_direction = "BUY"
                                signal_reason = f"نمط شموع صاعد: {candlestick_pattern} (قوة: {pattern_strength})"
                                conf = min(85, 70 + pattern_strength / 2)
                            elif candlestick_pattern in ["HAMMER_BEARISH", "BEARISH_ENGULFING", "EVENING_STAR", "THREE_BLACK_CROWS"]:
                                final_direction = "SELL"
                                signal_reason = f"نمط شموع هابط: {candlestick_pattern} (قوة: {pattern_strength})"
                                conf = min(85, 70 + pattern_strength / 2)
                        elif unified_trend == "BULLISH" and timeframe_strength > 66:
                            # تحليل متعدد الأطر الزمنية - اتجاه صاعد قوي
                            final_direction = "BUY"
                            signal_reason = f"اتجاه صاعد متعدد الأطر الزمنية (قوة: {timeframe_strength:.1f}%)"
                            conf = min(85, 70 + timeframe_strength / 4)
                        elif unified_trend == "BEARISH" and timeframe_strength > 66:
                            # تحليل متعدد الأطر الزمنية - اتجاه هابط قوي
                            final_direction = "SELL"
                            signal_reason = f"اتجاه هابط متعدد الأطر الزمنية (قوة: {timeframe_strength:.1f}%)"
                            conf = min(85, 70 + timeframe_strength / 4)
                        elif price_prediction:
                            # التنبؤ بحركة السعر
                            if price_prediction == "BULLISH_PREDICTION":
                                final_direction = "BUY"
                                signal_reason = f"تنبؤ صاعد (قوة: {prediction_strength:.1f})"
                                conf = min(80, 70 + prediction_strength / 3)
                            elif price_prediction == "BEARISH_PREDICTION":
                                final_direction = "SELL"
                                signal_reason = f"تنبؤ هابط (قوة: {prediction_strength:.1f})"
                                conf = min(80, 70 + prediction_strength / 3)
                        elif breakout_detected:
                            # اختراق هو أقوى إشارة
                            if breakout_type == "RESISTANCE_BREAKOUT":
                                final_direction = "BUY"
                                signal_reason = f"اختراق مقاومة (قوة: {breakout_strength:.1f}, وزن: {self.indicator_weights['breakout']:.2f})"
                                conf = min(85, 70 + breakout_strength * self.indicator_weights['breakout'])
                            elif breakout_type == "SUPPORT_BREAKOUT":
                                final_direction = "SELL"
                                signal_reason = f"اختراق دعم (قوة: {breakout_strength:.1f}, وزن: {self.indicator_weights['breakout']:.2f})"
                                conf = min(85, 70 + breakout_strength * self.indicator_weights['breakout'])
                        elif momentum_score > 5:
                            final_direction = "BUY"
                            signal_reason = f"زخم صاعد قوي ({momentum_score:.1f}, وزن: {self.indicator_weights['momentum']:.2f})"
                            conf = min(80, 70 + momentum_score * self.indicator_weights['momentum'])
                        elif momentum_score < -5:
                            final_direction = "SELL"
                            signal_reason = f"زخم هابط قوي ({abs(momentum_score):.1f}, وزن: {self.indicator_weights['momentum']:.2f})"
                            conf = min(80, 70 + abs(momentum_score) * self.indicator_weights['momentum'])
                        elif trend_direction == "BULLISH" and trend_strength > 60:
                            final_direction = "BUY"
                            signal_reason = f"اتجاه صاعد ({trend_strength:.1f}%, وزن: {self.indicator_weights['trend']:.2f})"
                            conf = min(75, 70 + (trend_strength - 60) / 2 * self.indicator_weights['trend'])
                        elif trend_direction == "BEARISH" and trend_strength > 60:
                            final_direction = "SELL"
                            signal_reason = f"اتجاه هابط ({trend_strength:.1f}%, وزن: {self.indicator_weights['trend']:.2f})"
                            conf = min(75, 70 + (trend_strength - 60) / 2 * self.indicator_weights['trend'])
                        elif market_structure == "HIGHER_HIGHS_HIGHER_LOWS":
                            final_direction = "BUY"
                            signal_reason = f"هيكل صاعد قوي (وزن: {self.indicator_weights['structure']:.2f})"
                            conf = 80 * self.indicator_weights['structure']
                        elif market_structure == "LOWER_HIGHS_LOWER_LOWS":
                            final_direction = "SELL"
                            signal_reason = f"هيكل هابط قوي (وزن: {self.indicator_weights['structure']:.2f})"
                            conf = 80 * self.indicator_weights['structure']
                        elif rsi_value > 70:
                            final_direction = "SELL"
                            signal_reason = f"RSI ذروة شراء ({rsi_value:.1f}, وزن: {self.indicator_weights['rsi']:.2f})"
                            conf = 75 * self.indicator_weights['rsi']
                        elif rsi_value < 30:
                            final_direction = "BUY"
                            signal_reason = f"RSI ذروة بيع ({rsi_value:.1f}, وزن: {self.indicator_weights['rsi']:.2f})"
                            conf = 75 * self.indicator_weights['rsi']
                        else:
                            # تحليل بسيط بناءً على الزخم
                            if momentum_score > 0:
                                final_direction = "BUY"
                                signal_reason = f"زخم إيجابي ({momentum_score:.1f})"
                            else:
                                final_direction = "SELL"
                                signal_reason = f"زخم سلبي ({momentum_score:.1f})"
                        
                        # إضافة الدرجة الموزونة للإشارة
                        signal_reason += f" | درجة موزونة: {weighted_score:.1f}%"
                    else:
                        # إذا لم يكن هناك تاريخ كافٍ، استخدم تحليل بسيط
                        if self.last_valid_price:
                            final_direction = "BUY"
                            signal_reason = "تحليل محدود - افتراضي"
                    
                    # إذا لم يتم تحديد الاتجاه، استخدم افتراضي
                    if not final_direction:
                        final_direction = "BUY"
                        signal_reason = "تحليل افتراضي"
                    
                    # إرسال الإشارة مع السبب
                    self.queue.put({"state": "SIGNAL", "dir": final_direction, "conf": int(conf), "pair": pair or "OTC", "reason": signal_reason})
                    
                    # بدء صفقة جديدة
                    self.start_trade(final_direction, pair or "OTC", self.analysis_duration)
                    
                    # تسجيل الإشارة في التاريخ
                    signal_record = {
                        "direction": final_direction,
                        "reason": signal_reason,
                        "confidence": int(conf),
                        "time": now,
                        "pair": pair or "OTC"
                    }
                    self.signal_history.append(signal_record)
                    if len(self.signal_history) > self.max_signal_history:
                        self.signal_history.pop(0)
                    
                    # إرسال تاريخ الإشارات للواجهة
                    self.queue.put({"state": "SIGNAL_HISTORY", "history": self.signal_history})
                    
                    try:
                        notification.notify(title=f"📊 إشارة {final_direction}", message=f"{signal_reason} - ثقة: {int(conf)}%", timeout=3)
                    except:
                        pass
                    
                    # إعادة العد فوراً - لا توقف أبداً
                    self.cycle_start_time = time.time()
                    self.early_signal_sent = False
                    # لا إعادة تعيين price_history - استمرار التحليل
                    countdown = self.analysis_duration
            else:
                countdown = self.analysis_duration
            
            # قراءة البيانات من الشاشة - تسريع القراءة
            raw_price = read_price(coords["price_region"])
            price = self.filter_price(raw_price)  # فلترة السعر لمنع القفزات
            
            # قراءة الزوج والرصيد بشكل أسرع
            pair_raw = ocr_text_from_region(coords["pair_region"])
            pair = parse_pair_text(pair_raw)
            
            # قراءة الرصيد بشكل متكرر لضمان الدقة
            balance_raw = ocr_text_from_region(coords["balance_region"])
            balance = parse_balance_text(balance_raw)
            
            # إذا فشلت القراءة الأولى، حاول مرة أخرى
            if not balance or balance == 0:
                balance_raw = ocr_text_from_region(coords["balance_region"])
                balance = parse_balance_text(balance_raw)
            
            # تتبع تغيير الزوج
            if pair and pair != self.current_pair:
                self.last_pair = self.current_pair
                self.current_pair = pair
                # إعادة تعيين كل شيء عند تغيير الزوج - إلا العداد
                self.price_history = []
                self.support_levels = []
                self.resistance_levels = []
                self.bounce_points = []
                self.breakthrough_points = []
                self.momentum_direction = None
                self.momentum_start_time = None
                self.momentum_strength = 0
                self.entry_points_sent = []
                self.reversal_detected = False
                self.reversal_signal_sent = False
                self.last_signal_direction = None
                self.last_signal_time = 0
                self.confirmation_signal_sent = False
                # لا إعادة تعيين العداد - يستمر في العد
                # إشعار بتغيير الزوج
                self.queue.put({"state": "PAIR_CHANGED", "pair": pair})
            
            # قراءة نتيجة الصفقة كل 1 ثانية - تسريع القراءة
            if now - self.last_trade_check_time > 1:
                if "trade_result_region" in coords:
                    # التحقق من انتهاء الصفقة النشطة بدقة عالية
                    if self.active_trade and self.trade_end_time and now >= self.trade_end_time:
                        # الصفقة انتهت بدقة - تحديد النتيجة بناءً على السعر
                        entry_price = self.active_trade['entry_price']
                        current_price = self.last_valid_price if self.last_valid_price else 0
                        
                        if entry_price > 0 and current_price > 0:
                            if self.active_trade['direction'] == "BUY":
                                # صفقة شراء - الفوز إذا ارتفع السعر
                                if current_price > entry_price:
                                    self.end_trade("WIN")
                                elif current_price < entry_price:
                                    self.end_trade("LOSS")
                                else:
                                    # السعر نفسه - خسارة
                                    self.end_trade("LOSS")
                            else:  # SELL
                                # صفقة بيع - الفوز إذا انخفض السعر
                                if current_price < entry_price:
                                    self.end_trade("WIN")
                                elif current_price > entry_price:
                                    self.end_trade("LOSS")
                                else:
                                    # السعر نفسه - خسارة
                                    self.end_trade("LOSS")
                        else:
                            # لا يمكن تحديد النتيجة - خسارة افتراضية
                            self.end_trade("LOSS")
                        
                        self.last_trade_check_time = now
                        continue
                    trade_result_raw = ocr_text_from_region(coords["trade_result_region"])
                    trade_result = parse_trade_result(trade_result_raw)
                    if trade_result and trade_result != self.current_trade_result:
                        self.current_trade_result = trade_result
                        self.queue.put({"state": "TRADE_RESULT", "result": trade_result})
                        try:
                            msg = "صفقة رابحة! 🎉" if trade_result == "WIN" else "صفقة خاسرة 😔"
                            notification.notify(title=f"نتيجة الصفقة: {trade_result}", message=msg, timeout=3)
                        except:
                            pass
                self.last_trade_check_time = now

            if price and self.cycle_active:
                # جمع 30 نقطة سعرية للتحليل (زيادة من 20)
                if not self.price_history or price != self.price_history[-1]:
                    self.price_history.append(price)
                    if len(self.price_history) > self.max_history_size:
                        self.price_history.pop(0)
                
                # اكتشاف الاندفاعات السعرية
                momentum_dir, momentum_str = self.detect_momentum_surge(self.price_history)
                
                # تحليل القمم والقيعان
                if len(self.price_history) >= 15:
                    self.support_levels, self.resistance_levels = self.analyze_support_resistance(self.price_history)
                    self.bounce_points, self.breakthrough_points = self.analyze_bounces_and_breakthroughs(self.price_history)
                
                # تحليل متقدم للسوق
                market_analysis = ""
                if len(self.price_history) >= 15:
                    trend_strength, trend_direction = self.detect_trend_strength(self.price_history)
                    volatility = self.calculate_volatility_index(self.price_history)
                    momentum_score = self.calculate_price_momentum_score(self.price_history)
                    is_consolidating, range_ratio = self.detect_price_consolidation(self.price_history)
                    market_structure, structure_conf = self.analyze_market_structure(self.price_history)
                    breakout_detected, breakout_type, breakout_strength = self.detect_breakout_potential(self.price_history)
                    rsi_value = self.calculate_rsi_like_indicator(self.price_history)
                    
                    market_analysis = f"الاتجاه: {trend_direction} ({trend_strength:.1f}%) | التقلب: {volatility:.2f}% | الزخم: {momentum_score:.1f} | RSI: {rsi_value:.1f}"
                    if is_consolidating:
                        market_analysis += f" | تكتل: {range_ratio:.2f}%"
                    if market_structure != "UNKNOWN":
                        market_analysis += f" | الهيكل: {market_structure}"
                    if breakout_detected:
                        market_analysis += f" | اختراق: {breakout_type} ({breakout_strength:.1f})"
                
                # إرسال التحليل للواجهة
                if market_analysis:
                    self.queue.put({"state": "MARKET_ANALYSIS", "analysis": market_analysis})
                
                # اكتشاف التراجع إذا كان هناك اندفاع
                reversal_detected = False
                reversal_direction = None
                if self.momentum_direction and len(self.price_history) >= 10:
                    reversal_detected, reversal_direction = self.detect_reversal(self.price_history, self.momentum_direction)
                
                # تحديث حالة الاندفاع
                if momentum_dir and momentum_dir != self.momentum_direction:
                    # اندفاع جديد
                    self.momentum_direction = momentum_dir
                    self.momentum_start_time = now
                    self.momentum_strength = momentum_str
                    self.entry_points_sent = []
                    self.reversal_detected = False
                    self.reversal_signal_sent = False
                    live_description = f"⚡ اندفاع {momentum_dir} قوي!"
                elif momentum_dir == self.momentum_direction and self.momentum_direction:
                    # استمرار الاندفاع
                    elapsed_momentum = now - self.momentum_start_time
                    if reversal_detected:
                        live_description = f"🔄 تراجع محتمل - اندفاع {self.momentum_direction} يتباطأ"
                    else:
                        live_description = f"⚡ اندفاع {momentum_dir} مستمر ({elapsed_momentum:.1f}s)"
                else:
                    # لا اندفاع
                    self.momentum_direction = None
                    self.momentum_start_time = None
                    live_description = ""
                    if len(self.price_history) >= 2:
                        if price > self.price_history[-2]:
                            live_description = "البوت يراقب حركة صاعدة"
                        elif price < self.price_history[-2]:
                            live_description = "البوت يراقب حركة هابطة"
                        else:
                            live_description = "البوت يراقب استقرار السعر"
                
                # إشارات الدخول المتعددة للاندفاع
                if self.momentum_direction and len(self.price_history) >= 8:
                    elapsed_momentum = now - self.momentum_start_time
                    
                    # إشارة التراجع (عند اكتشاف نهاية الاندفاع وبداية العكس)
                    if reversal_detected and not self.reversal_signal_sent:
                        self.reversal_signal_sent = True
                        direction = "BUY" if reversal_direction == "UP" else "SELL"
                        self.send_signal_with_rules(direction, "REVERSAL", 90, pair, now)
                        live_description = f"🔄 تراجع! اندفاع {self.momentum_direction} انتهى - بداية {reversal_direction}"
                    
                    # إشارة بداية الاندفاع (أول 2 ثانية)
                    if elapsed_momentum < 2 and "START" not in self.entry_points_sent:
                        direction = "BUY" if self.momentum_direction == "UP" else "SELL"
                        self.send_signal_with_rules(direction, "MOMENTUM_START", 85, pair, now)
                        self.entry_points_sent.append("START")
                    
                    # إشارة منتصف الاندفاع (بين 2-5 ثواني)
                    elif 2 <= elapsed_momentum < 5 and "MIDDLE" not in self.entry_points_sent:
                        direction = "BUY" if self.momentum_direction == "UP" else "SELL"
                        self.send_signal_with_rules(direction, "MOMENTUM_MIDDLE", 80, pair, now)
                        self.entry_points_sent.append("MIDDLE")
                    
                    # إشارة نهاية الاندفاع (قبل انتهاء الدورة بـ 3 ثواني)
                    elif elapsed_momentum >= 5 and countdown <= 3 and "END" not in self.entry_points_sent:
                        direction = "BUY" if self.momentum_direction == "UP" else "SELL"
                        self.send_signal_with_rules(direction, "MOMENTUM_END", 75, pair, now)
                        self.entry_points_sent.append("END")
                
                # اكتشاف الجدار السعري
                wall_price, wall_strength = self.detect_price_wall(self.price_history)
                
                # الإشارة المبكرة (جدار + نمط شمعة) - أقل صرامة
                if wall_price and not self.early_signal_sent and len(self.price_history) >= 5:
                    distance_to_wall = abs(price - wall_price)
                    if distance_to_wall < 0.00015:  # قريب من الجدار
                        pattern = self.check_candle_pattern(price, self.price_history[-2])
                        if pattern == "BOUNCE":
                            direction = "BUY" if price < wall_price else "SELL"
                            self.queue.put({"state": "EARLY_SIGNAL", "dir": direction, "conf": 75, "pair": pair or "OTC"})
                            try:
                                notification.notify(title=f"🚀 إشارة مبكرة: {direction}", message=f"جدار سعري + ارتداد على {pair}", timeout=3)
                            except:
                                pass
                            self.early_signal_sent = True
                        elif pattern == "BREAKTHROUGH":
                            direction = "SELL" if price < wall_price else "BUY"
                            self.queue.put({"state": "EARLY_SIGNAL", "dir": direction, "conf": 70, "pair": pair or "OTC"})
                            try:
                                notification.notify(title=f"🚀 إشارة مبكرة: {direction}", message=f"جدار سعري + اختراق على {pair}", timeout=3)
                            except:
                                pass
                            self.early_signal_sent = True
                
                # الإشارة النهائية عند الصفر - أقل صرامة
                if countdown <= 0 and not self._signal_lock and len(self.price_history) >= 5:
                    if wall_price:
                        distance_to_wall = abs(price - wall_price)
                        if distance_to_wall < 0.00015:  # قريب من جدار
                            pattern = self.check_candle_pattern(price, self.price_history[-2])
                            if pattern == "BOUNCE":
                                res = "BUY" if price < wall_price else "SELL"
                                conf = 85
                            elif pattern == "BREAKTHROUGH":
                                res = "SELL" if price < wall_price else "BUY"
                                conf = 80
                            else:
                                # افتراضي بناءً على الموقع
                                res = "BUY" if price < wall_price else "SELL"
                                conf = 75
                        else:
                            # مو قريب من جدار - اتجاه لحظي بسيط
                            if price > self.price_history[-2]:
                                res = "BUY"
                            else:
                                res = "SELL"
                            conf = 70
                    else:
                        # مو قريب من أي جدار - اتجاه لحظي بسيط
                        if price > self.price_history[-2]:
                            res = "BUY"
                        else:
                            res = "SELL"
                        conf = 65
                    
                    self.queue.put({"state": "SIGNAL", "dir": res, "conf": conf, "pair": pair or "OTC"})
                    try:
                        notification.notify(title=f"🎯 {res} SIGNAL ({conf}%)", message=f"Target Found on {pair}", timeout=3)
                    except:
                        pass
                    self._signal_lock = True
                    
                    # في وضع المراقبة المستمرة، نبدأ دورة جديدة
                    if self.mode == "continuous":
                        self.cycle_start_time = time.time()
                        self.early_signal_sent = False
                        self.price_history = []
                    else:
                        # وضع تحليل مرة واحدة - نوقف
                        self.cycle_active = False
                        self.mode = "idle"
                
                # تصفير القفل في بداية الدورة الجديدة
                if countdown == self.analysis_duration:
                    self._signal_lock = False
                    self.early_signal_sent = False

                # تحديث الواجهة اللحظي
                self.queue.put({
                    "state": "LIVE",
                    "price": f"{price:.5f}",
                    "timer": countdown,
                    "pair": pair or "SCANNING...",
                    "balance": balance or 0.0,
                    "status": live_description or f"Points: {len(self.price_history)}/20",
                    "mode": self.mode
                })
            elif not self.cycle_active:
                # وضع الخمول
                self.queue.put({
                    "state": "IDLE",
                    "price": f"{price:.5f}" if price else "0.00000",
                    "timer": self.analysis_duration,
                    "pair": pair or "SCANNING...",
                    "balance": balance or 0.0,
                    "status": "في انتظار بدء التحليل...",
                    "mode": self.mode
                })
            
            # سرعة المعالجة - زيادة السرعة للفترات القصيرة
            if self.analysis_duration <= 30:
                time.sleep(0.02)  # سرعة فائقة للفترات 15/30 ثانية
            else:
                time.sleep(0.05)  # سرعة عالية للفترات 60 ثانية