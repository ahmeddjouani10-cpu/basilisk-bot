import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import os
import numpy as np

class SniperGUI(ctk.CTk):
    def __init__(self, engine_queue, engine_ref):
        super().__init__()
        self.engine = engine_ref
        self.title("BASILISK V3 - THE TANK")
        self.geometry("420x1050")
        self.resizable(False, True)
        
        # Dark theme
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        
        # Colors from design
        self.colors = {
            'bg_app': '#0a0d13',
            'bg_card': '#262b35',
            'bg_card2': '#1e222b',
            'border_soft': '#1a1d24',
            'text_white': '#f2f3f5',
            'text_grey': '#9096a1',
            'yellow_glow': '#ffd400',
            'green_glow': '#39ff14',
            'red_glow': '#e14b4b'
        }
        
        # Image cache for performance
        self._img_cache = {}

        # App background
        self.configure(fg_color=self.colors['bg_app'])
        
        # Tab system
        self.tab_view = ctk.CTkTabview(self, width=400, height=1000)
        self.tab_view.pack(padx=10, pady=10, fill="both", expand=True)
        
        # Tab colors
        self.tab_view.configure(
            fg_color=self.colors['bg_app'], 
            segmented_button_fg_color=self.colors['bg_card2'], 
            segmented_button_selected_color=self.colors['bg_card'], 
            segmented_button_selected_hover_color=self.colors['bg_card'],
            segmented_button_unselected_color=self.colors['bg_card2'],
            segmented_button_unselected_hover_color='#2a2f3a',
            text_color=self.colors['text_white'], 
            text_color_disabled=self.colors['text_grey'],
            border_width=0,
            border_color=self.colors['bg_app']
        )
        
        # 4 tabs
        self.tab_home = self.tab_view.add("\U0001f3e0 \u0627\u0644\u0631\u0626\u064a\u0633\u064a\u0629")
        self.tab_analysis = self.tab_view.add("\U0001f4c8 \u0627\u0644\u062a\u062d\u0644\u064a\u0644")
        self.tab_trades = self.tab_view.add("\U0001f4b0 \u0627\u0644\u0635\u0641\u0642\u0627\u062a")
        self.tab_history = self.tab_view.add("\U0001f4dc \u0627\u0644\u0633\u062c\u0644")
        
        # Build pages
        self.build_home_page()
        self.build_analysis_page()
        self.build_trades_page()
        self.build_history_page()
    
    # ============================================================
    # Image utilities: glow, gradients
    # ============================================================

    def _hex_to_rgb(self, hx):
        hx = hx.lstrip('#')
        return tuple(int(hx[i:i+2], 16) for i in (0, 2, 4))

    def _load_font(self, size, bold=True):
        """Cross-platform font loading"""
        # Try system fonts in order of preference
        candidates = []
        if bold:
            candidates = [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
            ]
            # Windows paths
            windir = os.environ.get("WINDIR", "C:\\Windows")
            candidates += [
                os.path.join(windir, "Fonts", "seguisb.ttf"),
                os.path.join(windir, "Fonts", "segoeuib.ttf"),
                os.path.join(windir, "Fonts", "arialbd.ttf"),
            ]
            # Generic names
            candidates += ["DejaVuSans-Bold.ttf", "arialbd.ttf"]
        else:
            candidates = [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
            ]
            windir = os.environ.get("WINDIR", "C:\\Windows")
            candidates += [
                os.path.join(windir, "Fonts", "segoeui.ttf"),
                os.path.join(windir, "Fonts", "arial.ttf"),
            ]
            candidates += ["DejaVuSans.ttf", "arial.ttf"]
        
        for path in candidates:
            try:
                if os.path.exists(path):
                    return ImageFont.truetype(path, size)
                else:
                    return ImageFont.truetype(path, size)
            except (OSError, IOError):
                continue
        return ImageFont.load_default()

    def _glow_image(self, text, font_size, fg_hex, glow_hex, blur=16, pad=34, bold=True):
        """Render text with real glow (like CSS text-shadow) - cached"""
        key = ("glow_text", text, font_size, fg_hex, glow_hex)
        if key in self._img_cache:
            return self._img_cache[key]
        font = self._load_font(font_size, bold=bold)
        fg = self._hex_to_rgb(fg_hex)
        glow_c = self._hex_to_rgb(glow_hex)
        tmp = Image.new("RGBA", (10, 10))
        d = ImageDraw.Draw(tmp)
        bbox = d.textbbox((0, 0), text, font=font)
        w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        W, H = w + pad * 2, h + pad * 2
        glow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow_layer)
        gd.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=glow_c + (255,))
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(blur))
        final = Image.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 0)), glow_layer)
        final = Image.alpha_composite(final, glow_layer)
        fd = ImageDraw.Draw(final)
        fd.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=fg + (255,))
        self._img_cache[key] = final
        return final

    def _glow_border_image(self, w, h, radius, border_hex, blur=18, border_width=3, pad=40):
        """Neon border glow around a rectangle"""
        color = self._hex_to_rgb(border_hex)
        W, H = w + pad * 2, h + pad * 2
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.rounded_rectangle([pad, pad, pad + w, pad + h], radius=radius, outline=color + (255,), width=border_width)
        glow = glow.filter(ImageFilter.GaussianBlur(blur))
        final = Image.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 0)), glow)
        final = Image.alpha_composite(final, glow)
        fd = ImageDraw.Draw(final)
        fd.rounded_rectangle([pad, pad, pad + w, pad + h], radius=radius, outline=color + (255,), width=border_width)
        return final

    def _gradient_rounded(self, w, h, c1, c2, radius=12):
        """Diagonal gradient with rounded corners"""
        w, h = max(int(w), 4), max(int(h), 4)
        xs = np.linspace(0, 1, w)
        ys = np.linspace(0, 1, h)
        xv, yv = np.meshgrid(xs, ys)
        t = (xv + yv) / 2
        r = (c1[0] + (c2[0] - c1[0]) * t).astype(np.uint8)
        g = (c1[1] + (c2[1] - c1[1]) * t).astype(np.uint8)
        b = (c1[2] + (c2[2] - c1[2]) * t).astype(np.uint8)
        arr = np.dstack([r, g, b, np.full_like(r, 255)])
        grad = Image.fromarray(arr, "RGBA")
        mask = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.paste(grad, (0, 0), mask)
        return out

    def _make_panel_decor(self, w, h):
        """Decorative background for the main timer panel"""
        base = self._gradient_rounded(w, h, (51, 57, 68), (25, 28, 35), radius=16)
        img = base.copy()
        d = ImageDraw.Draw(img)
        import random
        rnd = random.Random(7)
        pts = [(rnd.randint(int(w * 0.5), max(w - 10, int(w * 0.5) + 1)), rnd.randint(10, max(h - 10, 11)))
               for _ in range(9)]
        for i in range(len(pts) - 1):
            d.line([pts[i], pts[i + 1]], fill=(120, 140, 160, 70), width=1)
        for p in pts:
            d.ellipse([p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2], fill=(140, 160, 180, 110))
        font_big = self._load_font(70, bold=False)
        font_small = self._load_font(50, bold=False)
        d.text((w - 95, h - 145), "\u20ac", font=font_big, fill=(90, 105, 125, 90))
        d.text((w - 60, h - 60), "$", font=font_small, fill=(90, 105, 125, 70))
        return img

    def _set_timer_text(self, text, glow_red=False):
        """Update the main timer as a glowing image"""
        color = self.colors['red_glow'] if glow_red else self.colors['yellow_glow']
        img = self._glow_image(text, 100, color, color, blur=18, pad=40, bold=True)
        ck_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
        self.home_timer_lbl.configure(image=ck_img, text="")
        self.home_timer_lbl.image = ck_img

    def _paint_panel_decor(self, event):
        w, h = max(event.width, 10), max(event.height, 10)
        key = ("panel_decor", w, h)
        if key not in self._img_cache:
            img = self._make_panel_decor(w, h)
            self._img_cache[key] = ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))
        self.home_panel_bg_lbl.configure(image=self._img_cache[key])
        self.home_panel_bg_lbl.image = self._img_cache[key]

    def _paint_buy_glow(self, event):
        w, h = max(event.width, 10), max(event.height, 10)
        key = ("buy_glow", w, h)
        if key not in self._img_cache:
            bw, bh = min(w - 4, 380), min(h - 4, 140)
            img = self._glow_border_image(bw, bh, radius=18, border_hex=self.colors['green_glow'],
                                          blur=20, border_width=3)
            self._img_cache[key] = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
        self.home_buy_glow_lbl.configure(image=self._img_cache[key])
        self.home_buy_glow_lbl.image = self._img_cache[key]

    def _paint_wl_gradient(self, event):
        w, h = max(event.width, 10), max(event.height, 10)
        key = ("wl_grad", w, h)
        if key not in self._img_cache:
            img = self._gradient_rounded(w, h, (22, 163, 74), (190, 30, 30), radius=12)
            self._img_cache[key] = ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))
        self.stats_win_bg_lbl.configure(image=self._img_cache[key])
        self.stats_win_bg_lbl.image = self._img_cache[key]
    
    def build_home_page(self):
        """Build home page - matching design exactly"""
        # Scrollable container for home page content
        self.home_scroll = ctk.CTkScrollableFrame(self.tab_home, fg_color=self.colors['bg_app'],
                                                   scrollbar_button_color=self.colors['bg_card2'],
                                                   scrollbar_button_hover_color=self.colors['bg_card'])
        self.home_scroll.pack(fill="both", expand=True)
        
        # ═══════════════════════════════════════════
        # STATS BAR - 4 cards side by side
        # ═══════════════════════════════════════════
        self.stats_bar = ctk.CTkFrame(self.home_scroll, fg_color=self.colors['bg_app'], height=110)
        self.stats_bar.pack(fill="x", padx=8, pady=(10, 8))
        self.stats_bar.pack_propagate(False)
        
        # Card 1: PAIR
        self.stats_pair_frame = ctk.CTkFrame(self.stats_bar, fg_color=self.colors['bg_card'], 
                                             corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.stats_pair_frame.place(relx=0.0, rely=0.0, relwidth=0.245, relheight=1.0)
        
        self.stats_pair_icon = ctk.CTkLabel(self.stats_pair_frame, text="\U0001f4e6 \U0001f1e6\U0001f1fa\U0001f1f3\U0001f1ff", 
                                            font=("Segoe UI Emoji", 13))
        self.stats_pair_icon.pack(pady=(10, 2))
        self.stats_pair_value = ctk.CTkLabel(self.stats_pair_frame, text="---", font=("Arial", 13, "bold"), 
                                             text_color=self.colors['text_white'])
        self.stats_pair_value.pack(pady=2)
        self.stats_pair_lbl = ctk.CTkLabel(self.stats_pair_frame, text="PAIR", font=("Arial", 9), 
                                           text_color=self.colors['text_grey'])
        self.stats_pair_lbl.pack(pady=(0, 5))
        
        # Card 2: MARKET
        self.stats_market_frame = ctk.CTkFrame(self.stats_bar, fg_color=self.colors['bg_card'], 
                                               corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.stats_market_frame.place(relx=0.255, rely=0.0, relwidth=0.235, relheight=1.0)
        
        self.stats_market_icon = ctk.CTkLabel(self.stats_market_frame, text="\U0001f30d", font=("Segoe UI Emoji", 18))
        self.stats_market_icon.pack(pady=(10, 2))
        self.stats_market_value = ctk.CTkLabel(self.stats_market_frame, text="OTC", font=("Arial", 14, "bold"), 
                                               text_color=self.colors['text_white'])
        self.stats_market_value.pack(pady=2)
        self.stats_market_lbl = ctk.CTkLabel(self.stats_market_frame, text="MARKET", font=("Arial", 9), 
                                             text_color=self.colors['text_grey'])
        self.stats_market_lbl.pack(pady=(0, 5))
        
        # Card 3: BALANCE
        self.stats_balance_frame = ctk.CTkFrame(self.stats_bar, fg_color=self.colors['bg_card'], 
                                                corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.stats_balance_frame.place(relx=0.5, rely=0.0, relwidth=0.245, relheight=1.0)
        
        self.stats_balance_icon_row = ctk.CTkFrame(self.stats_balance_frame, fg_color="transparent")
        self.stats_balance_icon_row.pack(pady=(10, 2))
        self.stats_balance_icon1 = ctk.CTkLabel(self.stats_balance_icon_row, text="\U0001f4b5", font=("Segoe UI Emoji", 13))
        self.stats_balance_icon1.pack(side="left", padx=1)
        self.stats_balance_icon2 = ctk.CTkLabel(self.stats_balance_icon_row, text="\U0001f4b8", font=("Segoe UI Emoji", 13))
        self.stats_balance_icon2.pack(side="left", padx=1)
        self.stats_balance_value = ctk.CTkLabel(self.stats_balance_frame, text="$0.0$", font=("Arial", 13, "bold"), 
                                                text_color=self.colors['text_white'])
        self.stats_balance_value.pack(pady=2)
        self.stats_balance_lbl = ctk.CTkLabel(self.stats_balance_frame, text="BALANCE", font=("Arial", 9), 
                                              text_color=self.colors['text_grey'])
        self.stats_balance_lbl.pack(pady=(0, 5))
        
        # Card 4: W/L (gradient green->red background)
        self.stats_win_frame = ctk.CTkFrame(self.stats_bar, fg_color=self.colors['bg_card'],
                                           corner_radius=12, border_width=0)
        self.stats_win_frame.place(relx=0.755, rely=0.0, relwidth=0.245, relheight=1.0)
        self.stats_win_frame.bind("<Configure>", self._paint_wl_gradient)

        self.stats_win_bg_lbl = ctk.CTkLabel(self.stats_win_frame, text="")
        self.stats_win_bg_lbl.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.stats_win_value1 = ctk.CTkLabel(self.stats_win_frame, text="W/L", font=("Arial", 16, "bold"),
                                            text_color=self.colors['text_white'], fg_color="transparent")
        self.stats_win_value1.place(relx=0.5, rely=0.35, anchor="center")
        self.stats_win_value = ctk.CTkLabel(self.stats_win_frame, text="0/0", font=("Arial", 18, "bold"),
                                           text_color=self.colors['text_white'], fg_color="transparent")
        self.stats_win_value.place(relx=0.5, rely=0.68, anchor="center")
        
        # ═══════════════════════════════════════════
        # TIMER PANEL - main panel with decorative bg
        # ═══════════════════════════════════════════
        self.home_timer_frame = ctk.CTkFrame(self.home_scroll, fg_color=self.colors['bg_card'], 
                                             corner_radius=16, border_width=1, border_color=self.colors['border_soft'],
                                             height=250)
        self.home_timer_frame.pack(fill="x", padx=12, pady=(12, 10))
        self.home_timer_frame.pack_propagate(False)
        self.home_timer_frame.bind("<Configure>", self._paint_panel_decor)

        self.home_panel_bg_lbl = ctk.CTkLabel(self.home_timer_frame, text="")
        self.home_panel_bg_lbl.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.home_timer_lbl = ctk.CTkLabel(self.home_timer_frame, text="")
        self.home_timer_lbl.place(relx=0.5, rely=0.5, anchor="center")
        self._set_timer_text("60", glow_red=False)
        
        # ═══════════════════════════════════════════
        # BUY BUTTON - with neon green glow
        # ═══════════════════════════════════════════
        self.home_buy_wrap = ctk.CTkFrame(self.home_scroll, fg_color=self.colors['bg_app'], height=160)
        self.home_buy_wrap.pack(pady=(10, 8), padx=12, fill="x")
        self.home_buy_wrap.pack_propagate(False)
        self.home_buy_wrap.bind("<Configure>", self._paint_buy_glow)

        self.home_buy_glow_lbl = ctk.CTkLabel(self.home_buy_wrap, text="")
        self.home_buy_glow_lbl.place(relx=0.5, rely=0.5, anchor="center")

        self.home_buy_btn = ctk.CTkButton(self.home_buy_wrap, text="BUY", width=370, height=130, 
                                          fg_color="#0f190f", hover_color="#1f3f1f", 
                                          font=("Arial", 56, "bold"), text_color="#79ff6e",
                                          corner_radius=16, border_width=3, border_color=self.colors['green_glow'],
                                          command=self.start_single_analysis)
        self.home_buy_btn.place(relx=0.5, rely=0.5, anchor="center")
        
        # ═══════════════════════════════════════════
        # MARKET TYPE LABEL
        # ═══════════════════════════════════════════
        self.home_market_type_lbl = ctk.CTkLabel(self.home_scroll, text="\u0646\u0648\u0639 \u0627\u0644\u0633\u0648\u0642 : REAL", 
                                               font=("Arial", 14), 
                                               text_color=self.colors['text_grey'])
        self.home_market_type_lbl.pack(pady=(10, 8))
        
        # ═══════════════════════════════════════════
        # CONTROL BUTTONS ROW
        # ═══════════════════════════════════════════
        self.home_control_frame = ctk.CTkFrame(self.home_scroll, fg_color=self.colors['bg_app'])
        self.home_control_frame.pack(fill="x", padx=12, pady=8)
        
        self.home_single_btn = ctk.CTkButton(self.home_control_frame, 
                                             text="\U0001f4ca \u062a\u062d\u0644\u064a\u0644 \u0645\u0631\u0629 \u0648\u0627\u062d\u062f\u0629", 
                                             width=130, height=50, 
                                             fg_color=self.colors['bg_card2'], hover_color="#3a4050", 
                                             font=("Arial", 12, "bold"), text_color=self.colors['text_white'],
                                             corner_radius=12, border_width=1, border_color=self.colors['border_soft'],
                                             command=self.start_single_analysis)
        self.home_single_btn.pack(side="left", padx=4, expand=True, fill="x")
        
        self.home_continuous_btn = ctk.CTkButton(self.home_control_frame, 
                                                 text="\U0001f504 \u0645\u0631\u0627\u0642\u0628\u0629 \u0645\u0633\u062a\u0645\u0631\u0629", 
                                                 width=130, height=50, 
                                                 fg_color=self.colors['bg_card2'], hover_color="#3a4050", 
                                                 font=("Arial", 12, "bold"), text_color=self.colors['text_white'],
                                                 corner_radius=12, border_width=1, border_color=self.colors['border_soft'],
                                                 command=self.start_continuous_monitoring)
        self.home_continuous_btn.pack(side="left", padx=4, expand=True, fill="x")
        
        # Toggle market type button
        self.home_market_type_btn = ctk.CTkButton(self.home_control_frame, text="REAL", width=65, height=50, 
                                                   fg_color=self.colors['bg_card2'], hover_color="#3a4050", 
                                                   font=("Arial", 13, "bold"), text_color=self.colors['text_white'],
                                                   corner_radius=12, border_width=1, border_color=self.colors['border_soft'],
                                                   command=self.toggle_market_type)
        self.home_market_type_btn.pack(side="left", padx=4)
        
        # ═══════════════════════════════════════════
        # STOP BUTTON - red
        # ═══════════════════════════════════════════
        self.home_stop_btn = ctk.CTkButton(self.home_scroll, 
                                          text="\u0625\u064a\u0642\u0627\u0641 \u2726", 
                                          width=380, height=50, 
                                          fg_color="#781919", hover_color="#902020", 
                                          font=("Arial", 18, "bold"), text_color=self.colors['text_white'],
                                          corner_radius=12, border_width=1, border_color=self.colors['red_glow'],
                                          command=self.stop_analysis)
        self.home_stop_btn.pack(pady=10, padx=12, fill="x")
        
        # ═══════════════════════════════════════════
        # DURATION BUTTONS
        # ═══════════════════════════════════════════
        self.home_duration_frame = ctk.CTkFrame(self.home_scroll, fg_color=self.colors['bg_app'])
        self.home_duration_frame.pack(fill="x", padx=12, pady=8)
        
        for d in [15, 30, 60]:
            btn = ctk.CTkButton(self.home_duration_frame, text=f"\u23f1 {d}s", width=110, height=50, 
                               fg_color=self.colors['bg_card2'], hover_color="#3a4050", 
                               font=("Arial", 14, "bold"), text_color=self.colors['text_white'],
                               corner_radius=12, border_width=1, border_color=self.colors['border_soft'],
                               command=lambda v=d: self.change_duration(v))
            btn.pack(side="left", padx=4, expand=True, fill="x")
        
        # ═══════════════════════════════════════════
        # STATUS & PRICE SECTION
        # ═══════════════════════════════════════════
        self.home_status_lbl = ctk.CTkLabel(self.home_scroll, 
                                           text="\u0641\u064a \u0627\u0646\u062a\u0638\u0627\u0631 \u0628\u062f\u0621 \u0627\u0644\u062a\u062d\u0644\u064a\u0644...", 
                                           font=("Arial", 12), 
                                           text_color=self.colors['text_grey'])
        self.home_status_lbl.pack(pady=(10, 4))
        
        # Current price
        self.home_price_lbl = ctk.CTkLabel(self.home_scroll, text="PRICE: 0.00000", font=("Arial", 16, "bold"), 
                                          text_color=self.colors['text_white'])
        self.home_price_lbl.pack(pady=4)
        
        # Trade result
        self.home_trade_result_lbl = ctk.CTkLabel(self.home_scroll, text="", font=("Arial", 15, "bold"), 
                                                 text_color=self.colors['text_white'])
        self.home_trade_result_lbl.pack(pady=4)
        
        # ═══════════════════════════════════════════
        # SIGNAL BOX
        # ═══════════════════════════════════════════
        self.home_signal_frame = ctk.CTkFrame(self.home_scroll, fg_color=self.colors['bg_card'], 
                                             corner_radius=16, border_width=1, border_color=self.colors['border_soft'],
                                             height=100)
        self.home_signal_frame.pack(fill="x", padx=12, pady=10)
        self.home_signal_frame.pack_propagate(False)
        
        self.home_dir_lbl = ctk.CTkLabel(self.home_signal_frame, text="WAITING", font=("Arial", 40, "bold"), 
                                        text_color=self.colors['text_white'])
        self.home_dir_lbl.place(relx=0.5, rely=0.5, anchor="center")
    
    def build_analysis_page(self):
        """Build analysis page"""
        scroll = ctk.CTkScrollableFrame(self.tab_analysis, fg_color=self.colors['bg_app'])
        scroll.pack(fill="both", expand=True)
        
        self.analysis_title = ctk.CTkLabel(scroll, text="\U0001f4ca \u062a\u062d\u0644\u064a\u0644 \u0627\u0644\u0633\u0648\u0642 \u0627\u0644\u0645\u062a\u0642\u062f\u0645", 
                                          font=("Arial", 18, "bold"), 
                                          text_color=self.colors['yellow_glow'])
        self.analysis_title.pack(pady=15)
        
        # Live analysis frame
        self.analysis_live_frame = ctk.CTkFrame(scroll, fg_color=self.colors['bg_card'], 
                                                corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.analysis_live_frame.pack(fill="x", padx=12, pady=8)
        
        self.analysis_live_title = ctk.CTkLabel(self.analysis_live_frame, text="\u0627\u0644\u062a\u062d\u0644\u064a\u0644 \u0627\u0644\u0645\u0628\u0627\u0634\u0631", 
                                               font=("Arial", 13, "bold"), 
                                               text_color=self.colors['yellow_glow'])
        self.analysis_live_title.pack(pady=5)
        
        self.analysis_live_desc = ctk.CTkLabel(self.analysis_live_frame, text="\u062c\u0627\u0631\u064a \u0627\u0644\u062a\u062d\u0644\u064a\u0644...", 
                                              font=("Arial", 12), 
                                              text_color=self.colors['text_white'])
        self.analysis_live_desc.pack(pady=8)
        
        # Patterns frame
        self.analysis_patterns_frame = ctk.CTkFrame(scroll, fg_color=self.colors['bg_card'], 
                                                     corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.analysis_patterns_frame.pack(fill="x", padx=12, pady=8)
        
        self.analysis_patterns_title = ctk.CTkLabel(self.analysis_patterns_frame, text="\u0627\u0644\u0623\u0646\u0645\u0627\u0637 \u0627\u0644\u0645\u062a\u0642\u062f\u0645\u0629", 
                                                   font=("Arial", 13, "bold"), 
                                                   text_color=self.colors['yellow_glow'])
        self.analysis_patterns_title.pack(pady=5)
        
        self.analysis_patterns_text = ctk.CTkTextbox(self.analysis_patterns_frame, height=150, 
                                                     fg_color=self.colors['bg_card2'],
                                                     text_color=self.colors['text_white'],
                                                     font=("Arial", 11))
        self.analysis_patterns_text.pack(pady=8, padx=8, fill="x")
        
        # Stats frame
        self.analysis_stats_frame = ctk.CTkFrame(scroll, fg_color=self.colors['bg_card'], 
                                                corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.analysis_stats_frame.pack(fill="x", padx=12, pady=8)
        
        self.analysis_stats_title = ctk.CTkLabel(self.analysis_stats_frame, text="\u0625\u062d\u0635\u0627\u0626\u064a\u0627\u062a \u0627\u0644\u062a\u062d\u0644\u064a\u0644", 
                                               font=("Arial", 13, "bold"), 
                                               text_color=self.colors['yellow_glow'])
        self.analysis_stats_title.pack(pady=5)
        
        self.analysis_stats_lbl = ctk.CTkLabel(self.analysis_stats_frame, 
                                              text="\u0627\u0644\u0627\u062a\u062c\u0627\u0647: --- | \u0627\u0644\u0632\u062e\u0645: --- | \u0627\u0644\u062a\u0642\u0644\u0628: ---", 
                                              font=("Arial", 12), 
                                              text_color=self.colors['text_white'])
        self.analysis_stats_lbl.pack(pady=8)
    
    def build_trades_page(self):
        """Build trades page"""
        scroll = ctk.CTkScrollableFrame(self.tab_trades, fg_color=self.colors['bg_app'])
        scroll.pack(fill="both", expand=True)
        
        self.trades_title = ctk.CTkLabel(scroll, text="\U0001f4b0 \u0627\u0644\u0635\u0641\u0642\u0627\u062a \u0627\u0644\u0646\u0634\u0637\u0629", 
                                        font=("Arial", 18, "bold"), 
                                        text_color=self.colors['yellow_glow'])
        self.trades_title.pack(pady=15)
        
        # Active trade frame
        self.trades_active_frame = ctk.CTkFrame(scroll, fg_color=self.colors['bg_card'], 
                                                corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.trades_active_frame.pack(fill="x", padx=12, pady=8)
        
        self.trades_active_title = ctk.CTkLabel(self.trades_active_frame, text="\u0627\u0644\u0635\u0641\u0642\u0629 \u0627\u0644\u0646\u0634\u0637\u0629", 
                                               font=("Arial", 13, "bold"), 
                                               text_color=self.colors['yellow_glow'])
        self.trades_active_title.pack(pady=5)
        
        self.trades_active_info = ctk.CTkLabel(self.trades_active_frame, text="\u0644\u0627 \u062a\u0648\u062c\u062f \u0635\u0641\u0642\u0629 \u0646\u0634\u0637\u0629", 
                                              font=("Arial", 12), 
                                              text_color=self.colors['text_white'])
        self.trades_active_info.pack(pady=8)
        
        # Recent trades frame
        self.trades_recent_frame = ctk.CTkFrame(scroll, fg_color=self.colors['bg_card'], 
                                                 corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.trades_recent_frame.pack(fill="x", padx=12, pady=8)
        
        self.trades_recent_title = ctk.CTkLabel(self.trades_recent_frame, text="\u0622\u062e\u0631 10 \u0635\u0641\u0642\u0627\u062a", 
                                               font=("Arial", 13, "bold"), 
                                               text_color=self.colors['yellow_glow'])
        self.trades_recent_title.pack(pady=5)
        
        self.trades_recent_text = ctk.CTkTextbox(self.trades_recent_frame, height=200, 
                                                 fg_color=self.colors['bg_card2'],
                                                 text_color=self.colors['text_white'],
                                                 font=("Arial", 11))
        self.trades_recent_text.pack(pady=8, padx=8, fill="x")
        
        # Trade stats frame
        self.trades_stats_frame = ctk.CTkFrame(scroll, fg_color=self.colors['bg_card'], 
                                               corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.trades_stats_frame.pack(fill="x", padx=12, pady=8)
        
        self.trades_stats_title = ctk.CTkLabel(self.trades_stats_frame, text="\u0625\u062d\u0635\u0627\u0626\u064a\u0627\u062a \u0627\u0644\u0635\u0641\u0642\u0627\u062a", 
                                              font=("Arial", 13, "bold"), 
                                              text_color=self.colors['yellow_glow'])
        self.trades_stats_title.pack(pady=5)
        
        self.trades_stats_lbl = ctk.CTkLabel(self.trades_stats_frame, 
                                           text="\u0627\u0644\u0625\u062c\u0645\u0627\u0644\u064a: 0 | \u0631\u0627\u0628\u062d\u0629: 0 | \u062e\u0627\u0633\u0631\u0629: 0 | \u0646\u0633\u0628\u0629 \u0627\u0644\u0641\u0648\u0632: 0%", 
                                           font=("Arial", 12), 
                                           text_color=self.colors['text_white'])
        self.trades_stats_lbl.pack(pady=8)
    
    def build_history_page(self):
        """Build history page"""
        scroll = ctk.CTkScrollableFrame(self.tab_history, fg_color=self.colors['bg_app'])
        scroll.pack(fill="both", expand=True)
        
        self.history_title = ctk.CTkLabel(scroll, text="\U0001f4dc \u0633\u062c\u0644 \u0627\u0644\u0625\u0634\u0627\u0631\u0627\u062a", 
                                         font=("Arial", 18, "bold"), 
                                         text_color=self.colors['yellow_glow'])
        self.history_title.pack(pady=15)
        
        # Signals history frame
        self.history_signals_frame = ctk.CTkFrame(scroll, fg_color=self.colors['bg_card'], 
                                                  corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.history_signals_frame.pack(fill="x", padx=12, pady=8)
        
        self.history_signals_title = ctk.CTkLabel(self.history_signals_frame, text="\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0625\u0634\u0627\u0631\u0627\u062a", 
                                                 font=("Arial", 13, "bold"), 
                                                 text_color=self.colors['yellow_glow'])
        self.history_signals_title.pack(pady=5)
        
        self.history_signals_text = ctk.CTkTextbox(self.history_signals_frame, height=200, 
                                                   fg_color=self.colors['bg_card2'],
                                                   text_color=self.colors['text_white'],
                                                   font=("Arial", 11))
        self.history_signals_text.pack(pady=8, padx=8, fill="x")
        
        # Full trade history frame
        self.history_trades_frame = ctk.CTkFrame(scroll, fg_color=self.colors['bg_card'], 
                                                  corner_radius=12, border_width=1, border_color=self.colors['border_soft'])
        self.history_trades_frame.pack(fill="x", padx=12, pady=8)
        
        self.history_trades_title = ctk.CTkLabel(self.history_trades_frame, text="\u0633\u062c\u0644 \u0627\u0644\u0635\u0641\u0642\u0627\u062a \u0627\u0644\u0643\u0627\u0645\u0644", 
                                                 font=("Arial", 13, "bold"), 
                                                 text_color=self.colors['yellow_glow'])
        self.history_trades_title.pack(pady=5)
        
        self.history_trades_text = ctk.CTkTextbox(self.history_trades_frame, height=200, 
                                                  fg_color=self.colors['bg_card2'],
                                                  text_color=self.colors['text_white'],
                                                  font=("Arial", 11))
        self.history_trades_text.pack(pady=8, padx=8, fill="x")

    def change_duration(self, d):
        self.engine.analysis_duration = d
        self._set_timer_text(str(d), glow_red=False)
        self.home_status_lbl.configure(text=f"\u062a\u0645 \u0627\u0644\u062a\u063a\u064a\u064a\u0631 \u0625\u0644\u0649 {d}s")

    def start_single_analysis(self):
        self.engine.start_single_analysis()
        self.home_status_lbl.configure(text="\u0628\u062f\u0621 \u062a\u062d\u0644\u064a\u0644 \u0645\u0631\u0629 \u0648\u0627\u062d\u062f\u0629...")
        self.home_dir_lbl.configure(text="ANALYZING", text_color="#00D4FF")

    def start_continuous_monitoring(self):
        self.engine.start_continuous_monitoring()
        self.home_status_lbl.configure(text="\u0628\u062f\u0621 \u0627\u0644\u0645\u0631\u0627\u0642\u0628\u0629 \u0627\u0644\u0645\u0633\u062a\u0645\u0631\u0629...")
        self.home_dir_lbl.configure(text="MONITORING", text_color="#FF6B6B")

    def stop_analysis(self):
        self.engine.stop_analysis()
        self.home_status_lbl.configure(text="\u062a\u0645 \u0627\u0644\u0625\u064a\u0642\u0627\u0641")
        self.home_dir_lbl.configure(text="WAITING", text_color="#555")
        self._set_timer_text(str(self.engine.analysis_duration), glow_red=False)
    
    def toggle_market_type(self):
        """Toggle between OTC and REAL market"""
        current_type = self.engine.market_type
        new_type = "REAL" if current_type == "OTC" else "OTC"
        self.engine.set_market_type(new_type)
        self.home_market_type_btn.configure(text=new_type)
        self.home_market_type_lbl.configure(text=f"\u0646\u0648\u0639 \u0627\u0644\u0633\u0648\u0642 : {new_type}")
        self.home_status_lbl.configure(text=f"\u062a\u0645 \u0627\u0644\u062a\u063a\u064a\u064a\u0631 \u0625\u0644\u0649 {new_type}")

    def update_ui(self, data):
        st = data.get("state")
        if st == "LIVE":
            self._set_timer_text(str(data['timer']), glow_red=(data['timer'] <= 5))
            self.stats_pair_value.configure(text=data['pair'])
            self.stats_balance_value.configure(text=f"{data['balance']:,.2f}$")
            self.home_price_lbl.configure(text=f"PRICE: {data['price']}")
            self.home_status_lbl.configure(text=data['status'])
            self.analysis_live_desc.configure(text=data.get('status', ''))
            
        elif st == "SIGNAL":
            direction = data['dir']
            if direction == "BUY":
                self.home_signal_frame.configure(fg_color=self.colors['bg_card'], border_color=self.colors['green_glow'], border_width=3)
                self.home_dir_lbl.configure(text="BUY", text_color=self.colors['green_glow'])
            else:
                self.home_signal_frame.configure(fg_color=self.colors['bg_card'], border_color=self.colors['red_glow'], border_width=3)
                self.home_dir_lbl.configure(text="SELL", text_color=self.colors['red_glow'])
            
            reason = data.get('reason', '\u0625\u0634\u0627\u0631\u0629 \u0646\u0647\u0627\u0626\u064a\u0629')
            conf = data.get('conf', 70)
            self.home_status_lbl.configure(text=f"\u0625\u0634\u0627\u0631\u0629: {direction} - {reason} - \u062b\u0642\u0629: {conf}%")
            
            self.analysis_patterns_text.delete("1.0", "end")
            self.analysis_patterns_text.insert("end", f"\u0627\u0644\u0625\u0634\u0627\u0631\u0629: {direction}\n")
            self.analysis_patterns_text.insert("end", f"\u0627\u0644\u0633\u0628\u0628: {reason}\n")
            self.analysis_patterns_text.insert("end", f"\u0627\u0644\u062b\u0642\u0629: {conf}%\n")
            
        elif st == "EARLY_SIGNAL":
            direction = data['dir']
            if direction == "BUY":
                self.home_signal_frame.configure(fg_color=self.colors['bg_card'], border_color=self.colors['green_glow'], border_width=3)
                self.home_dir_lbl.configure(text="EARLY BUY", text_color=self.colors['green_glow'])
            else:
                self.home_signal_frame.configure(fg_color=self.colors['bg_card'], border_color=self.colors['red_glow'], border_width=3)
                self.home_dir_lbl.configure(text="EARLY SELL", text_color=self.colors['red_glow'])
            self.home_status_lbl.configure(text=f"\u0625\u0634\u0627\u0631\u0629 \u0645\u0628\u0643\u0631\u0629: {direction}")
            
        elif st == "IDLE":
            self._set_timer_text(str(data['timer']), glow_red=False)
            self.stats_pair_value.configure(text=data['pair'])
            self.stats_balance_value.configure(text=f"{data['balance']:,.2f}$")
            self.home_price_lbl.configure(text=f"PRICE: {data['price']}")
            self.home_status_lbl.configure(text=data['status'])
            self.home_signal_frame.configure(fg_color=self.colors['bg_card'], border_color=self.colors['border_soft'], border_width=1)
            self.home_dir_lbl.configure(text="WAITING", text_color=self.colors['text_white'])
            
        elif st == "TRADE_RESULT":
            result = data['result']
            if result == "WIN":
                self.home_trade_result_lbl.configure(text="\U0001f389 \u0635\u0641\u0642\u0629 \u0631\u0627\u0628\u062d\u0629!", text_color=self.colors['green_glow'])
            else:
                self.home_trade_result_lbl.configure(text="\U0001f614 \u0635\u0641\u0642\u0629 \u062e\u0627\u0633\u0631\u0629", text_color=self.colors['red_glow'])
        
        elif st == "MARKET_ANALYSIS":
            self.analysis_live_desc.configure(text=data['analysis'])
        
        elif st == "PAIR_CHANGED":
            self.home_status_lbl.configure(text=f"\u062a\u063a\u064a\u064a\u0631 \u0627\u0644\u0632\u0648\u062c: {data['pair']}")
            self.analysis_live_desc.configure(text="\u062c\u0627\u0631\u064a \u0625\u0639\u0627\u062f\u0629 \u0627\u0644\u062a\u062d\u0644\u064a\u0644...")
        
        elif st == "TIMER_RESET":
            reason = data.get('reason', '')
            if reason == "SIGNAL_REVERSAL":
                self.home_status_lbl.configure(text="\u0639\u0648\u062f\u0629 \u0627\u0644\u0639\u062f\u0627\u062f - \u0625\u0634\u0627\u0631\u0629 \u0639\u0643\u0633\u064a\u0629")
                self.analysis_live_desc.configure(text="\u0631\u0635\u062f \u0625\u0634\u0627\u0631\u0629 \u0639\u0643\u0633 \u0627\u0644\u0627\u062a\u062c\u0627\u0647 - \u0628\u062f\u0621 \u062a\u062d\u0644\u064a\u0644 \u062c\u062f\u064a\u062f")
        
        elif st == "SIGNAL_HISTORY":
            history = data.get('history', [])
            self.history_signals_text.delete("1.0", "end")
            for i, signal in enumerate(reversed(history[-10:]), 1):
                direction = signal['direction']
                reason = signal['reason']
                conf = signal['confidence']
                text = f"{i}. {direction.upper()} - {reason} - \u062b\u0642\u0629: {conf}%\n"
                self.history_signals_text.insert("end", text)
        
        elif st == "TRADE_STARTED":
            direction = data['direction']
            pair = data['pair']
            duration = data['duration']
            market_type = data['market_type']
            self.home_status_lbl.configure(text=f"\u0635\u0641\u0642\u0629 \u062c\u062f\u064a\u062f\u0629: {direction} - {pair} - {duration}s - {market_type}")
            self.trades_active_info.configure(text=f"\u0627\u0644\u0627\u062a\u062c\u0627\u0647: {direction} | \u0627\u0644\u0632\u0648\u062c: {pair} | \u0627\u0644\u0645\u062f\u0629: {duration}s | \u0627\u0644\u0646\u0648\u0639: {market_type}")
            
        elif st == "TRADE_ENDED":
            trade = data['trade']
            history = data['history']
            result = trade['result']
            direction = trade['direction']
            pair = trade['pair']
            
            if result == "WIN":
                self.home_trade_result_lbl.configure(text=f"\U0001f389 \u0635\u0641\u0642\u0629 \u0631\u0627\u0628\u062d\u0629! {direction} - {pair}", text_color=self.colors['green_glow'])
            else:
                self.home_trade_result_lbl.configure(text=f"\U0001f614 \u0635\u0641\u0642\u0629 \u062e\u0627\u0633\u0631\u0629 {direction} - {pair}", text_color=self.colors['red_glow'])
            
            # Update trades page
            self.trades_recent_text.delete("1.0", "end")
            for i, t in enumerate(reversed(history[-10:]), 1):
                r = t['result']
                d = t['direction']
                p = t['pair']
                mt = t['market_type']
                color = "\U0001f7e2" if r == "WIN" else "\U0001f534"
                text = f"{i}. {color} {d} - {p} - {mt}\n"
                self.trades_recent_text.insert("end", text)
            
            # Update history page
            self.history_trades_text.delete("1.0", "end")
            for i, t in enumerate(reversed(history[-20:]), 1):
                r = t['result']
                d = t['direction']
                p = t['pair']
                mt = t['market_type']
                color = "\U0001f7e2" if r == "WIN" else "\U0001f534"
                text = f"{i}. {color} {d} - {p} - {mt}\n"
                self.history_trades_text.insert("end", text)
            
            # Update stats
            stats = self.engine.get_trade_statistics()
            self.trades_stats_lbl.configure(text=f"\u0627\u0644\u0625\u062c\u0645\u0627\u0644\u064a: {stats['total']} | \u0631\u0627\u0628\u062d\u0629: {stats['wins']} | \u062e\u0627\u0633\u0631\u0629: {stats['losses']} | \u0646\u0633\u0628\u0629 \u0627\u0644\u0641\u0648\u0632: {stats['win_rate']:.1f}%")
            
            # Update W/L bar
            self.stats_win_value.configure(text=f"{stats['wins']}/{stats['losses']}")
            
            # Update active trade
            self.trades_active_info.configure(text="\u0644\u0627 \u062a\u0648\u062c\u062f \u0635\u0641\u0642\u0629 \u0646\u0634\u0637\u0629")
        
        elif st == "MARKET_TYPE_CHANGED":
            market_type = data['market_type']
            self.stats_market_value.configure(text=market_type)
            self.home_market_type_btn.configure(text=market_type)
            self.home_market_type_lbl.configure(text=f"\u0646\u0648\u0639 \u0627\u0644\u0633\u0648\u0642 : {market_type}")
            self.home_status_lbl.configure(text=f"\u0646\u0648\u0639 \u0627\u0644\u0633\u0648\u0642: {market_type}")
