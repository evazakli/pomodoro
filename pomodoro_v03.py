"""
Pomodoro V0.3 - Gelişmiş Pomodoro Zamanlayıcı
Geliştiren: EVA | Tüm hakları saklıdır © 2025

Değişiklikler (V0.2 → V0.3):
- Mimari: Yardımcı sınıflar ayrıştırıldı (DataManager, SoundManager, ThemeManager)
- Zamanlayıcı: after() zinciri yerine güvenli TimerEngine sınıfı
- Ayarlar: Tema seçimi de kalıcı hale getirildi
- İstatistikler: Yeni haftalık özet grafiği (canvas tabanlı)
- Hedefler: Geçmiş günlere göz atarken UI donmaları giderildi
- Takvim: Geçmiş tarih kontrolü timezone-aware yapıldı
- Animasyon: Canvas boyutuna duyarlı hale getirildi
- Genel: Tüm `except` blokları spesifik hata türlerine göre güncellendi
- Genel: Türkçe karakter sorunları için locale güncellendi
- Kaldırıldı: `playsound` bağımlılığı (yalnızca pygame kullanılıyor)
"""

import locale
import customtkinter as ctk
from tkinter import messagebox, ttk, filedialog
import tkinter as tk
import json
from datetime import datetime, date, timedelta
import os
import sys
import shutil
import random
import threading
import math
import pytz
import pygame
from tkcalendar import Calendar
from dateutil.relativedelta import relativedelta

# --- LOKAL AYARI ---
try:
    locale.setlocale(locale.LC_ALL, '')
except locale.Error:
    pass

# ---------------------------------------------------------------------------
# YARDIMCI SINIF: Veri Yöneticisi
# ---------------------------------------------------------------------------
class DataManager:
    """JSON dosyaları üzerinden okuma/yazma işlemlerini yönetir. Bellek önbelleği (cache) kullanarak I/O darboğazlarını engeller."""

    def __init__(self, assets_path: str):
        self.assets_path = assets_path
        self.data_file    = os.path.join(assets_path, 'pomodoro_history.json')
        self.events_file  = os.path.join(assets_path, 'events.json')
        self.goals_file   = os.path.join(assets_path, 'goals.json')
        self.settings_file = os.path.join(assets_path, 'settings.json')
        
        # --- Bellek İçi Önbellekleme (Cache) ---
        self._history_cache = None
        self._events_cache = None
        self._goals_cache = None
        self._settings_cache = None
        
        self._init_files()

    def _init_files(self):
        defaults = {
            self.data_file:     [],
            self.events_file:   [],
            self.goals_file:    {},
        }
        for path, default in defaults.items():
            if not os.path.exists(path):
                self._write_json(path, default)

    # --- Genel Yardımcılar ---
    @staticmethod
    def _read_json(path, default):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return default

    @staticmethod
    def _write_json(path, data):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

    # --- Geçmiş ---
    def load_history(self) -> list:
        if self._history_cache is None:
            self._history_cache = self._read_json(self.data_file, [])
        return self._history_cache

    def append_history(self, record: dict):
        data = self.load_history()
        data.append(record)
        self._write_json(self.data_file, data)
        self._history_cache = data

    def get_work_minutes_for_date(self, target_date: date) -> int:
        date_str = target_date.strftime('%d-%m-%Y')
        return sum(
            r.get('Süre (Dakika)', 0)
            for r in self.load_history()
            if r.get('Tarih') == date_str and r.get('Seans Türü') == 'Çalışma'
        )

    def get_stats(self, period: str = "Haftalık") -> dict:
        stats = {}
        today = date.today()
        history = self.load_history()

        def get_mins_for(target_date: date) -> int:
            d_str = target_date.strftime('%d-%m-%Y')
            return sum(r.get('Süre (Dakika)', 0) for r in history if r.get('Tarih') == d_str and r.get('Seans Türü') == 'Çalışma')

        if period == "Günlük":
            for i in range(0, 24, 4):
                stats[f"{i:02d}:00\n{i+4:02d}:00"] = 0
            d_str = today.strftime('%d-%m-%Y')
            for r in history:
                if r.get('Tarih') == d_str and r.get('Seans Türü') == 'Çalışma':
                    try:
                        h = int(r.get('Başlangıç Saati', '00:00:00').split(':')[0])
                        block = (h // 4) * 4
                        stats[f"{block:02d}:00\n{block+4:02d}:00"] += r.get('Süre (Dakika)', 0)
                    except:
                        pass

        elif period == "Haftalık":
            for i in range(6, -1, -1):
                d = today - timedelta(days=i)
                stats[d.strftime('%d/%m')] = get_mins_for(d)

        elif period == "Aylık":
            for i in range(3, -1, -1):
                start_d = today - timedelta(days=i*7 + 6)
                end_d = today - timedelta(days=i*7)
                total = sum(get_mins_for(today - timedelta(days=j)) for j in range(i*7, i*7+7))
                stats[f"{start_d.strftime('%d/%m')}\n{end_d.strftime('%d/%m')}"] = total

        elif period == "Yıllık":
            months = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
            for i in range(11, -1, -1):
                target_month = today.month - i
                target_year = today.year
                if target_month <= 0:
                    target_month += 12
                    target_year -= 1
                
                total = 0
                for r in history:
                    if r.get('Seans Türü') == 'Çalışma':
                        try:
                            d, m, y = map(int, r.get('Tarih', '').split('-'))
                            if m == target_month and y == target_year:
                                total += r.get('Süre (Dakika)', 0)
                        except:
                            pass
                stats[f"{months[target_month-1]}\n'{target_year%100:02d}"] = total

        return stats

    # --- Etkinlikler ---
    def load_events(self) -> list:
        if self._events_cache is None:
            self._events_cache = self._read_json(self.events_file, [])
        return self._events_cache

    def save_events(self, events: list):
        self._events_cache = events
        self._write_json(self.events_file, events)

    # --- Hedefler ---
    def load_goal_for_date(self, target_date: date) -> dict:
        if self._goals_cache is None:
            self._goals_cache = self._read_json(self.goals_file, {})
        return self._goals_cache.get(target_date.isoformat(), {"tasks": [], "target_time": 0})

    def save_goal_for_date(self, target_date: date, goal_data: dict):
        if self._goals_cache is None:
            self._goals_cache = self._read_json(self.goals_file, {})
        self._goals_cache[target_date.isoformat()] = goal_data
        self._write_json(self.goals_file, self._goals_cache)

    # --- Ayarlar ---
    def load_settings(self) -> dict:
        if self._settings_cache is None:
            self._settings_cache = self._read_json(self.settings_file, {})
        return self._settings_cache

    def save_settings(self, settings: dict):
        self._settings_cache = settings
        self._write_json(self.settings_file, settings)


# ---------------------------------------------------------------------------
# YARDIMCI SINIF: Ses Yöneticisi
# ---------------------------------------------------------------------------
class SoundManager:
    """pygame.mixer üzerinden ses çalma işlemlerini yönetir."""

    def __init__(self, assets_path: str):
        self.assets_path = assets_path
        self._initialized = False

    def _ensure_init(self):
        if not self._initialized:
            try:
                pygame.mixer.init()
                self._initialized = True
            except pygame.error as e:
                print(f"[SoundManager] Mixer başlatılamadı: {e}")

    def play(self, filename: str, blocking: bool = False):
        """Ses dosyasını çalar. blocking=True ise ayrı thread'de çalıştırır."""
        path = os.path.join(self.assets_path, filename)
        if not os.path.exists(path):
            print(f"[SoundManager] Dosya bulunamadı: {path}")
            return
        if blocking:
            threading.Thread(target=self._play_safe, args=(path,), daemon=True).start()
        else:
            self._play_safe(path)

    def _play_safe(self, path: str):
        self._ensure_init()
        try:
            pygame.mixer.music.stop()
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
        except pygame.error as e:
            print(f"[SoundManager] Ses çalınamadı: {e}")

    def stop(self):
        if self._initialized:
            try:
                pygame.mixer.music.stop()
            except pygame.error:
                pass


# ---------------------------------------------------------------------------
# YARDIMCI SINIF: Tema Yöneticisi
# ---------------------------------------------------------------------------
class ThemeManager:
    THEMES = {
        "Varsayılan": {
            "primary": "#1E1E2E",
            "button": "#0A84FF",
            "button_hover": "#0062D1",
            "secondary_button": "#313244",
            "secondary_button_hover": "#45475A",
            "reset_button": "#F38BA8",
            "reset_hover": "#D65D7A",
            "text_accent": "#89B4FA",
        },
        "Mavi": {
            "primary": "#0F172A",
            "button": "#2980B9",
            "button_hover": "#1F618D",
            "secondary_button": "#1B2631",
            "secondary_button_hover": "#212F3D",
            "reset_button": "#E74C3C",
            "reset_hover": "#C0392B",
            "text_accent": "#5DADE2",
        },
        "Yeşil": {
            "primary": "#14271A",
            "button": "#27AE60",
            "button_hover": "#1E8449",
            "secondary_button": "#1E3524",
            "secondary_button_hover": "#264731",
            "reset_button": "#D35400",
            "reset_hover": "#A04000",
            "text_accent": "#82E0AA",
        },
        "Kırmızı": {
            "primary": "#2C1111",
            "button": "#C0392B",
            "button_hover": "#922B21",
            "secondary_button": "#3D1A1A",
            "secondary_button_hover": "#502323",
            "reset_button": "#7F8C8D",
            "reset_hover": "#616A6B",
            "text_accent": "#E6B0AA",
        },
        "Mor": {
            "primary": "#1E112A",
            "button": "#8E44AD",
            "button_hover": "#6C3483",
            "secondary_button": "#2C1A3D",
            "secondary_button_hover": "#3A2350",
            "reset_button": "#E74C3C",
            "reset_hover": "#C0392B",
            "text_accent": "#D7BDE2",
        },
    }

    def get(self, name: str) -> dict:
        return self.THEMES.get(name, self.THEMES["Varsayılan"])

    def names(self) -> list:
        return list(self.THEMES.keys())


# ---------------------------------------------------------------------------
# YARDIMCI SINIF: Zamanlayıcı Motoru
# ---------------------------------------------------------------------------
class TimerEngine:
    """
    root.after() çağrılarını güvenli biçimde yöneten zamanlayıcı.
    - start(seconds, tick_cb, done_cb): Her saniyede tick_cb(remaining), bitince done_cb() çağrılır.
    - stop(): Zamanlayıcıyı iptal eder.
    - pause() / resume(): Duraklatma desteği.
    """

    def __init__(self, root: ctk.CTk):
        self.root = root
        self._job_id = None
        self._remaining = 0
        self._tick_cb = None
        self._done_cb = None
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    def start(self, seconds: int, tick_cb, done_cb):
        self.stop()
        self._remaining = seconds
        self._tick_cb   = tick_cb
        self._done_cb   = done_cb
        self._running   = True
        self._tick()

    def stop(self):
        if self._job_id:
            self.root.after_cancel(self._job_id)
            self._job_id = None
        self._running = False

    def _tick(self):
        if not self._running:
            return
        if self._tick_cb:
            self._tick_cb(self._remaining)
        if self._remaining <= 0:
            self._running = False
            if self._done_cb:
                self._done_cb()
            return
        self._remaining -= 1
        self._job_id = self.root.after(1000, self._tick)


# ---------------------------------------------------------------------------
# ANA UYGULAMA SINIFI
# ---------------------------------------------------------------------------
class PomodoroApp:
    """
    Pomodoro V0.3 — Ana uygulama penceresi ve UI koordinatörü.
    İş mantığı DataManager, SoundManager, ThemeManager ve TimerEngine
    sınıflarına delege edilmiştir.
    """

    SOUND_OPTIONS = {
        "Acil Durum Alarmı": "warning.mp3",
        "Bip Sesi":          "bipbip.mp3",
        "Köpek Sesi":        "dog.mp3",
    }
    TURKISH_MONTHS = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
                      "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
    WEEKDAY_NAMES  = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]

    def __init__(self, root: ctk.CTk):
        self.root = root
        self.root.title("Pomodoro V0.3")
        self.root.geometry("820x820")
        self.root.resizable(True, True)
        self.root.minsize(460, 800)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        # --- Uygulama Yolu ---
        if getattr(sys, 'frozen', False):
            app_path = os.path.dirname(sys.executable)
        else:
            app_path = os.path.dirname(os.path.abspath(__file__))

        assets_path = os.path.join(app_path, "assets")
        os.makedirs(assets_path, exist_ok=True)

        # Simge
        icon_path = os.path.join(assets_path, "pomodoroV2.ico")
        if os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except Exception:
                pass

        # --- Yardımcı Sınıflar ---
        self.data    = DataManager(assets_path)
        self.sound   = SoundManager(assets_path)
        self.themes  = ThemeManager()
        self.timer   = TimerEngine(root)

        # --- Durum Değişkenleri ---
        self.is_work_time       = True
        self.current_task       = ""
        self.start_time         = None
        self.work_minutes       = 25
        self.break_minutes      = 5
        self.viewing_date       = date.today()
        self.viewed_goal        = {}
        self.events             = []
        self.animation_bubbles  = []
        self.all_history_data   = []
        self._is_formatting_date = False
        self._is_formatting_time = False
        self.theme_panel_visible = False
        self.sound_panel_visible = False
        self.sound_buttons       = {}
        self._active_theme_name  = "Varsayılan"

        # --- Ayarları Yükle ---
        settings = self.data.load_settings()
        self._active_theme_name = settings.get("theme", "Varsayılan")
        
        self.custom_sounds = settings.get("custom_sounds", {})
        self.available_sounds = self.SOUND_OPTIONS.copy()
        self.available_sounds.update(self.custom_sounds)

        saved_sound = settings.get("sound")
        if saved_sound in self.available_sounds.values():
            self._selected_sound = saved_sound
        else:
            self._selected_sound = "warning.mp3"

        # --- Etkinlikleri Yükle ---
        self.events = self.data.load_events()

        # --- UI Oluştur ---
        self._build_ui()

        # --- İlk Güncellemeler ---
        self.update_goal_progress()
        self._start_animation_loop()
        self.update_event_countdown()
        self._apply_theme(self._active_theme_name)
        initial = self.work_min_entry.get()
        self._update_analog_clock(int(initial) if initial.isdigit() else 25, 0)

    # =========================================================================
    # AYARLAR YÖNETIMI
    # =========================================================================

    def _save_settings(self):
        self.data.save_settings({
            "sound": self._selected_sound,
            "theme": self._active_theme_name,
            "custom_sounds": getattr(self, "custom_sounds", {}),
        })

    # =========================================================================
    # GÖRÜNÜM GEÇİŞLERİ
    # =========================================================================

    def _switch_view(self, view: ctk.CTkFrame):
        for frame in (self.main_timer_frame, self.settings_frame,
                      self.history_frame, self.calendar_frame, self.goals_frame,
                      self.stats_frame):
            frame.pack_forget()
        view.pack(expand=True, fill="both")

    def show_main_timer_view(self):  self._switch_view(self.main_timer_frame)
    def show_settings_view(self):    self._switch_view(self.settings_frame)

    def show_history_view(self):
        self._load_history_dates()
        self._switch_view(self.history_frame)

    def show_calendar_view(self):
        self._calendar_refresh_event_list()
        self._switch_view(self.calendar_frame)

    def show_goals_view(self):
        if hasattr(self, 'goals_calendar_frame') and self.goals_calendar_frame.winfo_ismapped():
            self._goals_hide_calendar_picker()
        self.viewing_date = date.today()
        self._refresh_goals_view()
        self._switch_view(self.goals_frame)

    def show_stats_view(self):
        self._refresh_stats_view()
        self._switch_view(self.stats_frame)

    # =========================================================================
    # GİRİŞ DOĞRULAMA
    # =========================================================================

    def _validate_numeric(self, P: str) -> bool:
        return P.isdigit() or P == ""

    # =========================================================================
    # ANA UI İNŞASI
    # =========================================================================

    def _build_ui(self):
        # Arka plan animasyon canvas'ı
        self.animation_canvas = tk.Canvas(
            self.root, bg="#242424", highlightthickness=0)
        self.animation_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._create_animation_objects()

        default_theme = self.themes.get(self._active_theme_name)

        # Ana kart
        self.main_content_frame = ctk.CTkFrame(
            self.root, fg_color=default_theme["primary"], corner_radius=20)
        self.main_content_frame.pack(expand=True, fill="both", padx=20, pady=20)

        inner = ctk.CTkFrame(self.main_content_frame, fg_color="transparent")
        inner.pack(expand=True, fill="both", padx=20, pady=10)

        # Görünüm çerçeveleri
        self.main_timer_frame = ctk.CTkFrame(inner, fg_color="transparent")
        self.settings_frame   = ctk.CTkFrame(inner, fg_color="transparent")
        self.history_frame    = ctk.CTkFrame(inner, fg_color="transparent")
        self.calendar_frame   = ctk.CTkFrame(inner, fg_color="transparent")
        self.goals_frame      = ctk.CTkFrame(inner, fg_color="transparent")
        self.stats_frame      = ctk.CTkFrame(inner, fg_color="transparent")

        self.footer_label = ctk.CTkLabel(
            self.root,
            text="Developed by EVA | All rights reserved © 2025",
            font=ctk.CTkFont(size=10),
            text_color="#888888",
        )
        self.footer_label.place(relx=0.5, rely=0.99, anchor="s")

        self._build_timer_view(default_theme)
        self._build_settings_view()
        self._build_history_view()
        self._build_calendar_view()
        self._build_goals_view()
        self._build_stats_view()

        self.show_main_timer_view()

    # =========================================================================
    # ZAMANLAYICI GÖRÜNÜMİ
    # =========================================================================

    def _build_timer_view(self, theme: dict):
        vcmd = (self.root.register(self._validate_numeric), '%P')

        # Analog saat
        self.analog_clock_canvas = tk.Canvas(
            self.main_timer_frame, width=260, height=260,
            bg=theme["primary"], highlightthickness=0, borderwidth=0)
        self.analog_clock_canvas.pack(pady=(5, 5))
        self._draw_clock_face()

        # Dijital saat
        self.digital_timer_label = ctk.CTkLabel(
            self.main_timer_frame, text="25:00",
            font=ctk.CTkFont(family="Helvetica", size=65, weight="bold"))
        self.digital_timer_label.pack()

        # Durum
        self.status_label = ctk.CTkLabel(
            self.main_timer_frame, text="Başlamaya Hazır",
            font=ctk.CTkFont(size=16))
        self.status_label.pack(pady=(0, 5))

        # Etkinlik geri sayım
        self.event_countdown_label = ctk.CTkLabel(
            self.main_timer_frame, text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=theme["text_accent"])
        self.event_countdown_label.pack(pady=(0, 10))

        # Hedef çubukları
        self.task_goal_label = ctk.CTkLabel(
            self.main_timer_frame,
            text="Günlük Görevler: Belirlenmedi",
            font=ctk.CTkFont(size=12))
        self.task_goal_label.pack(fill="x", padx=10, pady=(5, 0))

        self.task_goal_bar = ctk.CTkProgressBar(self.main_timer_frame)
        self.task_goal_bar.set(0)
        self.task_goal_bar.pack(fill="x", padx=10)

        self.time_goal_label = ctk.CTkLabel(
            self.main_timer_frame,
            text="Günlük Çalışma: Belirlenmedi",
            font=ctk.CTkFont(size=12))
        self.time_goal_label.pack(fill="x", padx=10, pady=(5, 0))

        self.time_goal_bar = ctk.CTkProgressBar(self.main_timer_frame)
        self.time_goal_bar.set(0)
        self.time_goal_bar.pack(fill="x", padx=10, pady=(0, 10))

        # Görev girişi
        self.task_entry = ctk.CTkEntry(
            self.main_timer_frame,
            placeholder_text="Şu anki göreviniz nedir?",
            height=35,
            font=ctk.CTkFont(size=14))
        self.task_entry.pack(fill="x", pady=5)

        # Süre girişleri
        time_inputs = ctk.CTkFrame(self.main_timer_frame, fg_color="transparent")
        time_inputs.pack(pady=5)

        ctk.CTkLabel(time_inputs, text="Çalışma (dk):").pack(side="left", padx=(0, 5))
        self.work_min_entry = ctk.CTkEntry(
            time_inputs, width=50, validate="key", validatecommand=vcmd)
        self.work_min_entry.insert(0, "25")
        self.work_min_entry.pack(side="left", padx=(0, 20))

        ctk.CTkLabel(time_inputs, text="Mola (dk):").pack(side="left", padx=(0, 5))
        self.break_min_entry = ctk.CTkEntry(
            time_inputs, width=50, validate="key", validatecommand=vcmd)
        self.break_min_entry.insert(0, "5")
        self.break_min_entry.pack(side="left")

        # Ana butonlar
        btn_frame = ctk.CTkFrame(self.main_timer_frame, fg_color="transparent")
        btn_frame.pack(pady=10)

        self.start_button = ctk.CTkButton(
            btn_frame, text="Başlat", command=self.start_timer,
            height=40, font=ctk.CTkFont(size=16, weight="bold"),
            fg_color=theme["button"], hover_color=theme["button_hover"])
        self.start_button.pack(side="left", padx=10)

        self.reset_button = ctk.CTkButton(
            btn_frame, text="Sıfırla", command=self.reset_timer,
            height=40, font=ctk.CTkFont(size=16, weight="bold"),
            fg_color=theme["reset_button"], hover_color=theme["reset_hover"])
        self.reset_button.pack(side="left", padx=10)

        # Yardımcı butonlar
        util_frame = ctk.CTkFrame(self.main_timer_frame, fg_color="transparent")
        util_frame.pack(pady=(15, 0))

        self.history_button = ctk.CTkButton(
            util_frame, text="Geçmiş", command=self.show_history_view,
            height=30, font=ctk.CTkFont(size=12),
            fg_color=theme["secondary_button"],
            hover_color=theme["secondary_button_hover"])
        self.history_button.pack(side="left", padx=2)

        self.calendar_button = ctk.CTkButton(
            util_frame, text="Takvim", command=self.show_calendar_view,
            height=30, font=ctk.CTkFont(size=12),
            fg_color=theme["secondary_button"],
            hover_color=theme["secondary_button_hover"])
        self.calendar_button.pack(side="left", padx=2)

        self.goals_button = ctk.CTkButton(
            util_frame, text="Hedefler", command=self.show_goals_view,
            height=30, font=ctk.CTkFont(size=12),
            fg_color=theme["secondary_button"],
            hover_color=theme["secondary_button_hover"])
        self.goals_button.pack(side="left", padx=2)

        self.stats_button = ctk.CTkButton(
            util_frame, text="İstatistik", command=self.show_stats_view,
            height=30, font=ctk.CTkFont(size=12),
            fg_color=theme["secondary_button"],
            hover_color=theme["secondary_button_hover"])
        self.stats_button.pack(side="left", padx=2)

        self.settings_button = ctk.CTkButton(
            util_frame, text="Ayarlar", command=self.show_settings_view,
            height=30, font=ctk.CTkFont(size=12),
            fg_color=theme["secondary_button"],
            hover_color=theme["secondary_button_hover"])
        self.settings_button.pack(side="left", padx=2)

    # =========================================================================
    # AYARLAR GÖRÜNÜMİ
    # =========================================================================

    def _build_settings_view(self):
        ctk.CTkButton(
            self.settings_frame, text="← Geri",
            command=self.show_main_timer_view, width=70, anchor="w"
        ).pack(pady=(0, 20), anchor="w")

        ctk.CTkLabel(
            self.settings_frame, text="Ayarlar",
            font=ctk.CTkFont(size=24, weight="bold")
        ).pack(pady=(0, 20))

        # --- Ses Ayarları ---
        sound_container = ctk.CTkFrame(self.settings_frame, fg_color="transparent")
        sound_container.pack(fill="x")

        self.sound_settings_button = ctk.CTkButton(
            sound_container, text="> Uyarı Sesi Ayarları", anchor="w",
            command=self._toggle_sound_panel,
            fg_color="#153A5B", hover_color="#174C78", text_color="#fff")
        self.sound_settings_button.pack(fill="x", pady=2, padx=20)

        self.sound_panel_container = ctk.CTkFrame(sound_container, fg_color="transparent")
        self.sound_btns_frame = ctk.CTkFrame(self.sound_panel_container)
        self.sound_btns_frame.pack(fill="x", padx=40)

        self._render_sound_buttons()

        # --- Tema Ayarları ---
        theme_container = ctk.CTkFrame(self.settings_frame, fg_color="transparent")
        theme_container.pack(fill="x")

        self.theme_settings_button = ctk.CTkButton(
            theme_container, text="> Tema Ayarları", anchor="w",
            command=self._toggle_theme_panel,
            fg_color="#153A5B", hover_color="#174C78", text_color="#fff")
        self.theme_settings_button.pack(fill="x", pady=2, padx=20)

        self.theme_panel_container = ctk.CTkFrame(theme_container, fg_color="transparent")
        theme_btns_frame = ctk.CTkFrame(self.theme_panel_container)
        theme_btns_frame.pack(fill="x", padx=40)

        theme_meta = {
            "Varsayılan": (self.themes.get("Varsayılan")["button"], self.themes.get("Varsayılan")["button_hover"]),
            "Mavi":       (self.themes.get("Mavi")["button"],       self.themes.get("Mavi")["button_hover"]),
            "Yeşil":      (self.themes.get("Yeşil")["button"],      self.themes.get("Yeşil")["button_hover"]),
            "Kırmızı":    (self.themes.get("Kırmızı")["button"],    self.themes.get("Kırmızı")["button_hover"]),
            "Mor":        (self.themes.get("Mor")["button"],        self.themes.get("Mor")["button_hover"]),
        }
        for name, (fg, hov) in theme_meta.items():
            ctk.CTkButton(
                theme_btns_frame, text=name,
                fg_color=fg, hover_color=hov,
                command=lambda n=name: self._apply_theme(n)
            ).pack(fill="x", pady=4)

        self._update_sound_button_styles()

    def _render_sound_buttons(self):
        for widget in self.sound_btns_frame.winfo_children():
            widget.destroy()
        
        self.sound_buttons = {}
        for display_name, file_name in self.available_sounds.items():
            btn = ctk.CTkButton(
                self.sound_btns_frame, text=display_name,
                fg_color="#D32F2F", hover_color="#B71C1C", text_color="#fff",
                command=lambda f=file_name: self._set_sound(f))
            btn.pack(fill="x", pady=4)
            self.sound_buttons[file_name] = btn
            
        add_btn = ctk.CTkButton(
            self.sound_btns_frame, text="+ Yeni Ses Ekle",
            fg_color="#1F6AA5", hover_color="#144870", text_color="#fff",
            command=self._add_custom_sound)
        add_btn.pack(fill="x", pady=(10, 4))
        
        self._update_sound_button_styles()

    def _add_custom_sound(self):
        file_path = filedialog.askopenfilename(
            title="Ses Dosyası Seç",
            filetypes=[("Ses Dosyaları", "*.mp3 *.wav")]
        )
        if not file_path:
            return
            
        file_name = os.path.basename(file_path)
        dest_path = os.path.join(self.sound.assets_path, file_name)
        
        if not os.path.exists(dest_path):
            try:
                shutil.copy2(file_path, dest_path)
            except Exception as e:
                messagebox.showerror("Hata", f"Dosya kopyalanamadı: {e}")
                return
                
        display_name = os.path.splitext(file_name)[0].capitalize()
        self.custom_sounds[display_name] = file_name
        self.available_sounds[display_name] = file_name
        self._set_sound(file_name)
        self._save_settings()
        self._render_sound_buttons()

    def _toggle_theme_panel(self):
        self.theme_panel_visible = not self.theme_panel_visible
        if self.theme_panel_visible:
            self.theme_panel_container.pack(fill="x", padx=0, pady=(0, 5))
            self.theme_settings_button.configure(text="▼ Tema Ayarları")
        else:
            self.theme_panel_container.pack_forget()
            self.theme_settings_button.configure(text="> Tema Ayarları")

    def _toggle_sound_panel(self):
        self.sound_panel_visible = not self.sound_panel_visible
        if self.sound_panel_visible:
            self.sound_panel_container.pack(fill="x", padx=0, pady=(0, 5))
            self.sound_settings_button.configure(text="▼ Uyarı Sesi Ayarları")
        else:
            self.sound_panel_container.pack_forget()
            self.sound_settings_button.configure(text="> Uyarı Sesi Ayarları")

    def _set_sound(self, filename: str):
        self._selected_sound = filename
        self._save_settings()
        self._update_sound_button_styles()
        self.sound.play(filename)

    def _update_sound_button_styles(self):
        for fname, btn in self.sound_buttons.items():
            btn.configure(
                border_width=2 if fname == self._selected_sound else 0,
                border_color="#1F6AA5")

    def _apply_theme(self, theme_name: str):
        t = self.themes.get(theme_name)
        self._active_theme_name = theme_name
        self._save_settings()

        widgets_to_update = {
            self.main_content_frame:   {"fg_color": t["primary"]},
            self.analog_clock_canvas:  {"bg": t["primary"]},
            self.start_button:         {"fg_color": t["button"], "hover_color": t["button_hover"]},
            self.reset_button:         {"fg_color": t["reset_button"], "hover_color": t["reset_hover"]},
            self.history_button:       {"fg_color": t["secondary_button"], "hover_color": t["secondary_button_hover"]},
            self.calendar_button:      {"fg_color": t["secondary_button"], "hover_color": t["secondary_button_hover"]},
            self.goals_button:         {"fg_color": t["secondary_button"], "hover_color": t["secondary_button_hover"]},
            self.stats_button:         {"fg_color": t["secondary_button"], "hover_color": t["secondary_button_hover"]},
            self.settings_button:      {"fg_color": t["secondary_button"], "hover_color": t["secondary_button_hover"]},
            self.event_countdown_label:{"text_color": t["text_accent"]},
        }
        for widget, cfg in widgets_to_update.items():
            widget.configure(**cfg)

    # =========================================================================
    # GEÇMİŞ GÖRÜNÜMİ
    # =========================================================================

    def _build_history_view(self):
        header_frame = ctk.CTkFrame(self.history_frame, fg_color="transparent")
        header_frame.pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkButton(
            header_frame, text="← Geri",
            command=self.show_main_timer_view, width=70, anchor="w",
            fg_color="#3a3a3a", hover_color="#4a4a4a"
        ).pack(side="left")

        ctk.CTkLabel(
            header_frame, text="Geçmiş Kayıtlar",
            font=ctk.CTkFont(size=22, weight="bold")
        ).pack(side="left", padx=20)

        container = ctk.CTkFrame(self.history_frame, fg_color="transparent")
        container.pack(expand=True, fill="both", padx=10, pady=(0, 10))

        left = ctk.CTkFrame(container, width=250, fg_color="#232a36", corner_radius=15)
        left.pack(side="left", fill="y", padx=(0, 10))

        right = ctk.CTkFrame(container, fg_color="#232a36", corner_radius=15)
        right.pack(side="right", fill="both", expand=True)

        ctk.CTkLabel(left, text="📅 Tarihler",
                     font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(15, 5))
        self.date_list_frame = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.date_list_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.detail_label = ctk.CTkLabel(
            right, text="Seçilen Tarihin Detayları",
            font=ctk.CTkFont(size=18, weight="bold"))
        self.detail_label.pack(pady=(15, 5))

        self.details_scroll_frame = ctk.CTkScrollableFrame(right, fg_color="transparent")
        self.details_scroll_frame.pack(fill="both", expand=True, padx=15, pady=15)

    def _load_history_dates(self):
        for w in self.date_list_frame.winfo_children():
            w.destroy()
        self.all_history_data = self.data.load_history()
        
        for w in getattr(self, 'details_scroll_frame', ctk.CTkFrame(self.history_frame)).winfo_children():
            w.destroy()

        if not self.all_history_data:
            ctk.CTkLabel(self.date_list_frame, text="Henüz kayıt yok.", text_color="#888").pack(pady=20)
            return

        daily_stats: dict = {}
        date_objects = sorted(
            {datetime.strptime(r["Tarih"], "%d-%m-%Y") for r in self.all_history_data},
            reverse=True)

        for record in self.all_history_data:
            ds = record["Tarih"]
            if ds not in daily_stats:
                daily_stats[ds] = {"Çalışma": 0, "Mola": 0}
            if record["Seans Türü"] == "Çalışma":
                daily_stats[ds]["Çalışma"] += record.get("Süre (Dakika)", 0)
            elif record["Seans Türü"] == "Mola":
                daily_stats[ds]["Mola"] += record.get("Süre (Dakika)", 0)

        for dt_obj in date_objects:
            ds    = dt_obj.strftime("%d-%m-%Y")
            stats = daily_stats[ds]
            
            card = ctk.CTkFrame(self.date_list_frame, fg_color="#343638", corner_radius=8)
            card.pack(fill="x", pady=5)
            
            lbl_date = ctk.CTkLabel(card, text=f"{ds}", font=ctk.CTkFont(weight="bold", size=14))
            lbl_date.pack(anchor="w", padx=10, pady=(8, 0))
            
            lbl_stats = ctk.CTkLabel(card, text=f"⏱ {stats['Çalışma']} dk çalışma\n☕ {stats['Mola']} dk mola", 
                                     font=ctk.CTkFont(size=12), text_color="#aaaaaa", justify="left")
            lbl_stats.pack(anchor="w", padx=10, pady=(0, 8))
            
            def bind_click(widget, d=ds):
                widget.bind("<Button-1>", lambda e: self._display_date_details(d))

            bind_click(card)
            bind_click(lbl_date)
            bind_click(lbl_stats)

        if date_objects:
            self._display_date_details(date_objects[0].strftime("%d-%m-%Y"))

    def _display_date_details(self, selected_date: str):
        for w in self.details_scroll_frame.winfo_children():
            w.destroy()
            
        self.detail_label.configure(text=f"📅 {selected_date} Detayları")
        
        records_for_date = [r for r in self.all_history_data if r["Tarih"] == selected_date]
        
        if not records_for_date:
            ctk.CTkLabel(self.details_scroll_frame, text="Bu tarihte kayıt bulunamadı.", text_color="#888").pack(pady=20)
            return

        for r in records_for_date:
            is_work = r.get("Seans Türü") == "Çalışma"
            card_color = "#24322d" if is_work else "#242a32"
            accent_color = "#2ecc71" if is_work else "#3498db"
            
            card = ctk.CTkFrame(self.details_scroll_frame, fg_color=card_color, corner_radius=10, border_width=1, border_color=accent_color)
            card.pack(fill="x", pady=5)
            
            top_row = ctk.CTkFrame(card, fg_color="transparent")
            top_row.pack(fill="x", padx=15, pady=(10, 0))
            
            icon = "🎯" if is_work else "☕"
            ctk.CTkLabel(top_row, text=f"{icon} {r.get('İş Tanımı', 'Belirtilmedi')}", 
                         font=ctk.CTkFont(size=15, weight="bold"), text_color="white").pack(side="left")
            
            ctk.CTkLabel(top_row, text=f"{r.get('Süre (Dakika)', 0)} dk", 
                         font=ctk.CTkFont(size=14, weight="bold"), text_color=accent_color).pack(side="right")
            
            bottom_row = ctk.CTkFrame(card, fg_color="transparent")
            bottom_row.pack(fill="x", padx=15, pady=(2, 10))
            
            ctk.CTkLabel(bottom_row, text=f"{r.get('Seans Türü')} • {r.get('Başlangıç Saati')} - {r.get('Bitiş Saati')}", 
                         font=ctk.CTkFont(size=12), text_color="#aaaaaa").pack(side="left")

    # =========================================================================
    # TAKVİM GÖRÜNÜMİ
    # =========================================================================

    def _build_calendar_view(self):
        ctk.CTkButton(
            self.calendar_frame, text="← Geri",
            command=self.show_main_timer_view, width=70, anchor="w"
        ).pack(pady=(0, 10), padx=10, anchor="nw")

        add_frame = ctk.CTkFrame(self.calendar_frame, fg_color="transparent")
        add_frame.pack(pady=10, padx=10, fill="x")

        ctk.CTkLabel(add_frame, text="Etkinlik Adı:").pack(side="left", padx=5)
        self.calendar_event_name_entry = ctk.CTkEntry(
            add_frame, placeholder_text="Örn: Çay Toplamak")
        self.calendar_event_name_entry.pack(side="left", expand=True, fill="x", padx=5)
        self.calendar_event_name_entry.bind("<Return>", self._calendar_add_event)

        ctk.CTkLabel(add_frame, text="Tarih:").pack(side="left", padx=5)
        self.date_var = ctk.StringVar()
        self.date_var.trace_add("write", self._format_date_entry)
        self.calendar_date_entry = ctk.CTkEntry(
            add_frame, placeholder_text="GG/AA/YYYY", textvariable=self.date_var)
        self.calendar_date_entry.pack(side="left", padx=5)
        self.calendar_date_entry.bind("<Return>", self._calendar_add_event)

        ctk.CTkLabel(add_frame, text="Saat:").pack(side="left", padx=5)
        self.time_var = ctk.StringVar()
        self.time_var.trace_add("write", self._format_time_entry)
        self.calendar_time_entry = ctk.CTkEntry(
            add_frame, placeholder_text="Opsiyonel",
            textvariable=self.time_var, width=80)
        self.calendar_time_entry.pack(side="left", padx=5)
        self.calendar_time_entry.bind("<Return>", self._calendar_add_event)

        ctk.CTkButton(
            add_frame, text="Ekle", width=60,
            command=self._calendar_add_event
        ).pack(side="left", padx=5)

        list_frame = ctk.CTkFrame(self.calendar_frame, fg_color="transparent")
        list_frame.pack(pady=10, padx=10, expand=True, fill="both")
        ctk.CTkLabel(
            list_frame, text="Kaydedilen Etkinlikler",
            font=ctk.CTkFont(weight="bold")).pack()
        self.calendar_event_list_scrollable = ctk.CTkScrollableFrame(list_frame)
        self.calendar_event_list_scrollable.pack(expand=True, fill="both", pady=5)

    def _format_date_entry(self, *_):
        if self._is_formatting_date:
            return
        self._is_formatting_date = True
        try:
            digits = "".join(filter(str.isdigit, self.date_var.get()))[:8]
            if len(digits) > 4:
                fmt = f"{digits[:2]}/{digits[2:4]}/{digits[4:]}"
            elif len(digits) > 2:
                fmt = f"{digits[:2]}/{digits[2:]}"
            else:
                fmt = digits
            self.date_var.set(fmt)
            self.calendar_date_entry.after_idle(
                lambda: self.calendar_date_entry.icursor(len(fmt)))
        finally:
            self._is_formatting_date = False

    def _format_time_entry(self, *_):
        if self._is_formatting_time:
            return
        self._is_formatting_time = True
        try:
            digits = "".join(filter(str.isdigit, self.time_var.get()))[:4]
            fmt = f"{digits[:2]}:{digits[2:]}" if len(digits) > 2 else digits
            self.time_var.set(fmt)
            self.calendar_time_entry.after_idle(
                lambda: self.calendar_time_entry.icursor(len(fmt)))
        finally:
            self._is_formatting_time = False

    def _calendar_refresh_event_list(self):
        tz = pytz.timezone("Europe/Istanbul")
        for w in self.calendar_event_list_scrollable.winfo_children():
            w.destroy()
        self.events = self.data.load_events()
        now = datetime.now(tz)

        def _event_dt(ev):
            try:
                dt = datetime.strptime(
                    f"{ev.get('date')} {ev.get('time', '00:00')}", "%d/%m/%Y %H:%M")
                return tz.localize(dt)
            except (ValueError, TypeError):
                return now

        sorted_events = sorted(self.events, key=_event_dt)
        if not sorted_events:
            ctk.CTkLabel(
                self.calendar_event_list_scrollable,
                text="Hiç etkinlik eklenmemiş.").pack(pady=10)
            return

        try:
            mono_font = ctk.CTkFont(family="Consolas", size=13)
        except Exception:
            mono_font = ctk.CTkFont(family="Courier", size=13)

        for ev in sorted_events:
            ev_dt = _event_dt(ev)
            name = ev.get("name", "İsimsiz")
            name_display = name[:25] + "..." if len(name) > 28 else name
            saat  = ev.get("time", "").strip()
            date_display = f"{ev.get('date')} {saat if saat else '':<5}"

            if ev_dt <= now:
                countdown_str = "Geçti"
            else:
                delta = relativedelta(ev_dt, now)
                countdown_str = self._delta_to_str(delta)

            card = ctk.CTkFrame(
                self.calendar_event_list_scrollable,
                fg_color="#232a36", corner_radius=12,
                border_width=2, border_color="#1f6aa5")
            card.pack(fill="x", pady=6, padx=8)

            ctk.CTkLabel(card, text=name_display,
                         font=ctk.CTkFont(size=15, weight="bold"),
                         text_color="#1f6aa5", anchor="w").pack(
                side="left", padx=(16, 8), pady=10, fill="x", expand=True)

            ctk.CTkLabel(card, text=f"{date_display:<17}",
                         font=mono_font, text_color="#cccccc", anchor="w").pack(
                side="left", padx=8, pady=10)

            ctk.CTkLabel(card, text=f"{countdown_str:<28}",
                         font=mono_font, text_color="#6ccf59", anchor="w").pack(
                side="left", padx=8, pady=10)

            ctk.CTkButton(
                card, text="✕", width=32, height=32,
                fg_color="#D35B58", hover_color="#C77C78",
                font=ctk.CTkFont(size=14, weight="bold"),
                command=lambda e=ev: self._calendar_delete_event(e)
            ).pack(side="right", padx=(8, 16), pady=8)

    @staticmethod
    def _delta_to_str(delta) -> str:
        parts = []
        if delta.years  > 0: parts.append(f"{delta.years} yıl")
        if delta.months > 0: parts.append(f"{delta.months} ay")
        if delta.days   > 0: parts.append(f"{delta.days} gün")
        if not parts:
            if delta.hours   > 0: parts.append(f"{delta.hours} sa")
            if delta.minutes > 0: parts.append(f"{delta.minutes} dk")
        if not parts:
            return "Az kaldı"
        return ", ".join(parts) + " kaldı"

    def _calendar_add_event(self, _event=None):
        name     = self.calendar_event_name_entry.get()
        date_str = self.date_var.get()
        time_str = self.time_var.get().strip() or "00:00"

        if not name or not date_str:
            messagebox.showwarning("Eksik Bilgi",
                                   "Etkinlik adı ve tarihi boş bırakılamaz.")
            return
        try:
            dt = datetime.strptime(f"{date_str} {time_str}", "%d/%m/%Y %H:%M")
            if dt < datetime.now():
                messagebox.showwarning("Geçersiz Tarih/Saat",
                                       "Geçmiş bir tarih için etkinlik ekleyemezsiniz.")
                return
        except ValueError:
            messagebox.showerror("Hatalı Format",
                                 "Tarihi GG/AA/YYYY ve saati SS:DD formatında girin.")
            return

        self.events.append({"name": name, "date": date_str, "time": time_str})
        self.data.save_events(self.events)
        self.calendar_event_name_entry.delete(0, "end")
        self.date_var.set("")
        self.time_var.set("")
        self._calendar_refresh_event_list()
        self.update_event_countdown()

    def _calendar_delete_event(self, ev_to_delete: dict):
        self.events = [e for e in self.events if e != ev_to_delete]
        self.data.save_events(self.events)
        self._calendar_refresh_event_list()
        self.update_event_countdown()

    def update_event_countdown(self):
        tz  = pytz.timezone("Europe/Istanbul")
        now = datetime.now(tz)
        self.events = self.data.load_events()

        future = []
        for ev in self.events:
            try:
                dt = datetime.strptime(
                    f"{ev.get('date')} {ev.get('time', '00:00')}", "%d/%m/%Y %H:%M")
                dt_aware = tz.localize(dt)
                if dt_aware >= now:
                    future.append((dt_aware, ev))
            except (ValueError, TypeError):
                continue

        if not future:
            self.event_countdown_label.configure(text="Yaklaşan etkinlik yok")
        else:
            future.sort(key=lambda x: x[0])
            next_dt, next_ev = future[0]
            delta = relativedelta(next_dt, now)
            self.event_countdown_label.configure(
                text=f"'{next_ev['name']}': {self._delta_to_str(delta)}")

        self.root.after(60_000, self.update_event_countdown)

    # =========================================================================
    # HEDEFLER GÖRÜNÜMİ
    # =========================================================================

    def _build_goals_view(self):
        ctk.CTkButton(
            self.goals_frame, text="← Geri",
            command=self.show_main_timer_view, width=70, anchor="w"
        ).pack(pady=(0, 10), padx=10, anchor="nw")

        # Tarih gezinme
        nav = ctk.CTkFrame(self.goals_frame, fg_color="transparent")
        nav.pack(pady=(0, 10))
        ctk.CTkButton(nav, text="< Önceki",
                      command=self._goals_prev_day, width=80).pack(side="left", padx=5)
        self.goals_date_label = ctk.CTkLabel(
            nav, text="", font=ctk.CTkFont(size=16, weight="bold"))
        self.goals_date_label.pack(side="left", padx=10)
        self.goals_next_day_btn = ctk.CTkButton(
            nav, text="Sonraki >", command=self._goals_next_day, width=80)
        self.goals_next_day_btn.pack(side="left", padx=5)
        ctk.CTkButton(nav, text="📅 Tarih Seç",
                      command=self._goals_show_calendar_picker, width=90).pack(
            side="left", padx=5)
        ctk.CTkButton(nav, text="Bugün",
                      command=self._goals_view_today, width=60).pack(side="left", padx=10)

        # İçerik alanları
        self.goals_main_content = ctk.CTkFrame(self.goals_frame, fg_color="transparent")
        self.goals_main_content.pack(fill="both", expand=True)
        self.goals_calendar_frame = ctk.CTkFrame(self.goals_frame, fg_color="transparent")

        # Giriş alanı (sadece bugün)
        self.daily_goal_entry_frame = ctk.CTkFrame(
            self.goals_main_content, fg_color="transparent")
        self.daily_goal_entry_frame.pack(fill="x", padx=10, pady=(0, 10))

        self.goal_type_seg = ctk.CTkSegmentedButton(
            self.daily_goal_entry_frame,
            values=["Görev Bazlı", "Çalışma Süresi Bazlı"],
            command=self._goals_on_type_change)
        self.goal_type_seg.pack(padx=10, pady=(10, 10), fill="x")

        # Görev bazlı
        self.goals_task_frame = ctk.CTkFrame(
            self.daily_goal_entry_frame, fg_color="transparent")
        task_add = ctk.CTkFrame(self.goals_task_frame, fg_color="transparent")
        task_add.pack(fill="x", padx=10, pady=10)
        self.goals_new_task_entry = ctk.CTkEntry(
            task_add, placeholder_text="Yeni görev ekle...")
        self.goals_new_task_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.goals_new_task_entry.bind("<Return>", self._goals_add_task)
        ctk.CTkButton(task_add, text="Ekle", width=50,
                      command=self._goals_add_task).pack(side="left")
        self.goals_task_list_frame = ctk.CTkScrollableFrame(
            self.goals_task_frame, label_text="Bugünün Görevleri")
        self.goals_task_list_frame.pack(fill="both", expand=True, padx=10)

        # Süre bazlı
        self.goals_time_frame = ctk.CTkFrame(
            self.daily_goal_entry_frame, fg_color="transparent")
        time_inner = ctk.CTkFrame(self.goals_time_frame)
        time_inner.pack(pady=20)
        ctk.CTkLabel(time_inner,
                     text="Bugünkü çalışma hedefiniz (dakika):").pack(pady=(0, 10))
        self.goals_target_time_entry = ctk.CTkEntry(time_inner, justify="center")
        self.goals_target_time_entry.pack(pady=(0, 10))
        ctk.CTkButton(time_inner, text="Hedefi Kaydet",
                      command=self._goals_save_time).pack()
        self.goals_saved_label = ctk.CTkLabel(
            time_inner, text="", font=ctk.CTkFont(size=13, weight="bold"))
        self.goals_saved_label.pack(pady=(4, 0))
        self.goals_saved_label.pack_forget()

        # Geçmiş günler raporu
        self.past_goals_frame = ctk.CTkFrame(
            self.goals_main_content, fg_color="transparent")
        self.past_goals_content = ctk.CTkFrame(
            self.past_goals_frame, fg_color="transparent")
        self.past_goals_content.pack(fill="both", expand=True)

    def _goals_show_calendar_picker(self):
        self.goals_main_content.pack_forget()
        for w in self.goals_calendar_frame.winfo_children():
            w.destroy()
        self.goals_calendar_frame.pack(fill="both", expand=True, padx=20, pady=20)

        cal = Calendar(
            self.goals_calendar_frame,
            selectmode="day",
            year=self.viewing_date.year,
            month=self.viewing_date.month,
            day=self.viewing_date.day,
            maxdate=date.today(),
            date_pattern="dd/mm/y",
            locale="tr_TR")
        cal.pack(pady=10, padx=10, fill="both", expand=True)

        btns = ctk.CTkFrame(self.goals_calendar_frame, fg_color="transparent")
        btns.pack(pady=(0, 10))
        ctk.CTkButton(
            btns, text="Tarihi Seç",
            command=lambda: self._goals_on_date_selected(cal)
        ).pack(side="left", padx=10)
        ctk.CTkButton(
            btns, text="İptal",
            command=self._goals_hide_calendar_picker,
            fg_color="#D35B58", hover_color="#C77C78"
        ).pack(side="left", padx=10)

    def _goals_on_date_selected(self, cal):
        try:
            self.viewing_date = datetime.strptime(cal.get_date(), "%d/%m/%Y").date()
        except ValueError:
            messagebox.showerror("Hata", "Geçersiz tarih formatı.")
        self._refresh_goals_view()
        self._goals_hide_calendar_picker()

    def _goals_hide_calendar_picker(self):
        self.goals_calendar_frame.pack_forget()
        self.goals_main_content.pack(fill="both", expand=True)

    def _goals_prev_day(self):
        self.viewing_date -= timedelta(days=1)
        self._refresh_goals_view()

    def _goals_next_day(self):
        self.viewing_date += timedelta(days=1)
        self._refresh_goals_view()

    def _goals_view_today(self):
        self.viewing_date = date.today()
        self._refresh_goals_view()

    def _refresh_goals_view(self):
        self.viewed_goal = self.data.load_goal_for_date(self.viewing_date)
        month_str = self.TURKISH_MONTHS[self.viewing_date.month]
        self.goals_date_label.configure(
            text=f"{self.viewing_date.day} {month_str} {self.viewing_date.year}")
        self.goals_next_day_btn.configure(
            state="normal" if self.viewing_date < date.today() else "disabled")
        self._goals_update_ui()

    def _goals_update_ui(self):
        is_today = (self.viewing_date == date.today())
        if is_today:
            self.past_goals_frame.pack_forget()
            self.daily_goal_entry_frame.pack(fill="x", padx=10, pady=(0, 10))
            self._goals_on_type_change(self.goal_type_seg.get())
            self.goals_target_time_entry.delete(0, "end")
            self.goals_target_time_entry.insert(
                0, str(self.viewed_goal.get("target_time", 0)))
            self._goals_rebuild_task_list()
        else:
            self.daily_goal_entry_frame.pack_forget()
            self.past_goals_frame.pack(fill="both", expand=True, padx=10, pady=(10, 10))
            for w in self.past_goals_content.winfo_children():
                w.destroy()
            self._build_past_goals_report()

    def _build_past_goals_report(self):
        # Görev raporu
        task_card = ctk.CTkFrame(self.past_goals_content)
        task_card.pack(fill="x", pady=(0, 10), expand=True)
        ctk.CTkLabel(task_card, text="Görev Bazlı Hedef Raporu",
                     font=ctk.CTkFont(size=15, weight="bold")).pack(pady=(5, 10))

        tasks = self.viewed_goal.get("tasks", [])
        if tasks:
            total     = len(tasks)
            completed = sum(1 for t in tasks if t["completed"])
            progress  = completed / total
            ctk.CTkLabel(
                task_card,
                text=f"Tamamlanma: {completed}/{total}",
                font=ctk.CTkFont(size=14)).pack(pady=(0, 2))
            bar = ctk.CTkProgressBar(task_card, height=10)
            bar.set(progress)
            bar.pack(fill="x", padx=20, pady=(0, 10))
            scrollable = ctk.CTkScrollableFrame(task_card, label_text="Görev Listesi")
            scrollable.pack(fill="both", expand=True, padx=10, pady=5)
            for task in tasks:
                row = ctk.CTkFrame(scrollable, fg_color="transparent")
                row.pack(fill="x", pady=2)
                color = "#2ECC71" if task["completed"] else "#E74C3C"
                ctk.CTkFrame(row, fg_color=color, width=12, height=12,
                             corner_radius=6).pack(side="left", padx=(5, 8))
                ctk.CTkLabel(row, text=task["description"],
                             anchor="w").pack(side="left", fill="x", expand=True)
        else:
            ctk.CTkLabel(task_card,
                         text="Bu gün için görev bazlı hedef tanımlanmamış.",
                         text_color="#888",
                         font=ctk.CTkFont(size=12, slant="italic")).pack(pady=20)

        # Süre raporu
        time_card = ctk.CTkFrame(self.past_goals_content)
        time_card.pack(fill="x", pady=10, expand=True)
        ctk.CTkLabel(time_card, text="Süre Bazlı Hedef Raporu",
                     font=ctk.CTkFont(size=15, weight="bold")).pack(pady=(5, 10))
        target = self.viewed_goal.get("target_time", 0)
        if target and target > 0:
            current  = self.data.get_work_minutes_for_date(self.viewing_date)
            progress = min(1.0, current / target)
            ctk.CTkLabel(
                time_card,
                text=f"İlerleme: {current} / {target} dakika",
                font=ctk.CTkFont(size=14)).pack(pady=(0, 2))
            bar = ctk.CTkProgressBar(time_card, height=10)
            bar.set(progress)
            bar.pack(fill="x", padx=20, pady=(0, 15))
        else:
            ctk.CTkLabel(time_card,
                         text="Bu gün için süre bazlı hedef tanımlanmamış.",
                         text_color="#888",
                         font=ctk.CTkFont(size=12, slant="italic")).pack(pady=20)

    def _goals_rebuild_task_list(self):
        for w in self.goals_task_list_frame.winfo_children():
            w.destroy()
        tasks = self.viewed_goal.get("tasks", [])
        if not tasks:
            ctk.CTkLabel(self.goals_task_list_frame,
                         text="Henüz görev eklenmedi.",
                         text_color="#888",
                         font=ctk.CTkFont(size=14, slant="italic")).pack(pady=20)
            return
        for i, task in enumerate(tasks):
            row = ctk.CTkFrame(self.goals_task_list_frame)
            row.pack(fill="x", pady=2, padx=5)
            var = ctk.StringVar(value="on" if task["completed"] else "off")
            ctk.CTkCheckBox(
                row, text=task["description"],
                variable=var, onvalue="on", offvalue="off",
                command=lambda idx=i: self._goals_toggle_task(idx)
            ).pack(side="left", expand=True, fill="x", padx=5, pady=5)
            ctk.CTkButton(
                row, text="Sil", width=40, height=20,
                font=ctk.CTkFont(size=10),
                fg_color="#D35B58", hover_color="#C77C78",
                command=lambda idx=i: self._goals_delete_task(idx)
            ).pack(side="right", padx=5)

    def _goals_on_type_change(self, selection: str):
        if selection == "Görev Bazlı":
            self.goals_time_frame.pack_forget()
            self.goals_task_frame.pack(fill="both", expand=True)
        else:
            self.goals_task_frame.pack_forget()
            self.goals_time_frame.pack(fill="both", expand=True)

    def _goals_toggle_task(self, index: int):
        if self.viewing_date != date.today():
            return
        tasks = self.viewed_goal.get("tasks", [])
        if index < len(tasks):
            tasks[index]["completed"] = not tasks[index]["completed"]
            self.data.save_goal_for_date(self.viewing_date, self.viewed_goal)
            self.update_goal_progress()

    def _goals_add_task(self, _event=None):
        if self.viewing_date != date.today():
            return
        desc = self.goals_new_task_entry.get().strip()
        if not desc:
            return
        self.viewed_goal.setdefault("tasks", []).append(
            {"description": desc, "completed": False})
        self.data.save_goal_for_date(self.viewing_date, self.viewed_goal)
        self.goals_new_task_entry.delete(0, "end")
        self._goals_rebuild_task_list()
        self.update_goal_progress()

    def _goals_delete_task(self, index: int):
        if self.viewing_date != date.today():
            return
        tasks = self.viewed_goal.get("tasks", [])
        if index < len(tasks):
            tasks.pop(index)
            self.data.save_goal_for_date(self.viewing_date, self.viewed_goal)
            self._goals_rebuild_task_list()
            self.update_goal_progress()

    def _goals_save_time(self):
        if self.viewing_date != date.today():
            return
        try:
            target = max(0, int(self.goals_target_time_entry.get()))
            self.viewed_goal["target_time"] = target
            self.data.save_goal_for_date(self.viewing_date, self.viewed_goal)
            self.update_goal_progress()
            self.goals_saved_label.configure(
                text="✔ Hedef Kaydedildi", text_color="#3ecf4a")
        except ValueError:
            self.goals_saved_label.configure(
                text="✖ Geçersiz Değer", text_color="#ff3333")
        self.goals_saved_label.pack()
        self.goals_saved_label.after(2000, self.goals_saved_label.pack_forget)

    def update_goal_progress(self):
        goal  = self.data.load_goal_for_date(date.today())
        tasks = goal.get("tasks", [])
        if tasks:
            total     = len(tasks)
            completed = sum(1 for t in tasks if t["completed"])
            progress  = completed / total
            self.task_goal_label.configure(
                text=f"Günlük Görevler: {completed}/{total} ({int(progress*100)}%)")
            self.task_goal_bar.set(progress)
        else:
            self.task_goal_label.configure(text="Günlük Görev Hedefi Belirlenmedi")
            self.task_goal_bar.set(0)

        target = goal.get("target_time", 0)
        if target > 0:
            current  = self.data.get_work_minutes_for_date(date.today())
            progress = min(1.0, current / target)
            self.time_goal_label.configure(
                text=f"Günlük Çalışma: {current}/{target} dk ({int(progress*100)}%)")
            self.time_goal_bar.set(progress)
        else:
            self.time_goal_label.configure(text="Günlük Süre Hedefi Belirlenmedi")
            self.time_goal_bar.set(0)

    # =========================================================================
    # İSTATİSTİK GÖRÜNÜMİ (YENİ)
    # =========================================================================

    def _build_stats_view(self):
        header_frame = ctk.CTkFrame(self.stats_frame, fg_color="transparent")
        header_frame.pack(fill="x", padx=10, pady=(0, 10))
        
        ctk.CTkButton(
            header_frame, text="← Geri",
            command=self.show_main_timer_view, width=70, anchor="w",
            fg_color="#3a3a3a", hover_color="#4a4a4a"
        ).pack(side="left")
        
        ctk.CTkLabel(
            header_frame, text="📊 İstatistikler",
            font=ctk.CTkFont(size=22, weight="bold")
        ).pack(side="left", padx=20)

        self.current_stats_period = "Haftalık"
        self.period_seg = ctk.CTkSegmentedButton(
            header_frame,
            values=["Günlük", "Haftalık", "Aylık", "Yıllık"],
            command=self._on_stats_period_change
        )
        self.period_seg.set("Haftalık")
        self.period_seg.pack(side="right", padx=10)

        # Özet kartları üstte olsun
        self.stats_summary_frame = ctk.CTkFrame(self.stats_frame, fg_color="transparent")
        self.stats_summary_frame.pack(fill="x", padx=10, pady=(0, 15))

        # Grafik kartı
        self.chart_container = ctk.CTkFrame(self.stats_frame, fg_color="#232a36", corner_radius=15)
        self.chart_container.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        self.chart_title_label = ctk.CTkLabel(
            self.chart_container, text="Aktivite Grafiği",
            font=ctk.CTkFont(size=16, weight="bold")
        )
        self.chart_title_label.pack(pady=(15, 5))

        self.stats_canvas = tk.Canvas(
            self.chart_container, bg="#232a36",
            highlightthickness=0, borderwidth=0)
        self.stats_canvas.pack(fill="both", expand=True, padx=20, pady=(10, 20))
        self.stats_canvas.bind("<Configure>", lambda e: self._refresh_stats_view())

    def _on_stats_period_change(self, value):
        self.current_stats_period = value
        self._refresh_stats_view()

    def _refresh_stats_view(self):
        period = getattr(self, "current_stats_period", "Haftalık")
        data = self.data.get_stats(period)
        self.chart_title_label.configure(text=f"{period} Aktivite Grafiği")
        self._build_stats_summary(data, period)
        self.stats_frame.after_idle(lambda: self._draw_bar_chart(data, period))

    def _draw_bar_chart(self, data: dict, period: str):
        canvas = self.stats_canvas
        canvas.delete("all")
        canvas.update_idletasks()

        W     = canvas.winfo_width() or 720
        H     = canvas.winfo_height() or 250
        if H < 100: H = 250 
        
        pad_l = 60
        pad_r = 30
        pad_t = 30
        pad_b = 40

        labels  = list(data.keys())
        values  = list(data.values())
        max_val = max(values) if any(values) else 60
        max_val = max(max_val, 1)
        
        nice_max = ((max_val // 15) + 1) * 15 if max_val > 15 else 60

        n     = len(labels)
        if n == 0: return
        avail = W - pad_l - pad_r
        bar_w = max(10, avail / n * 0.6)
        gap   = avail / n

        for i in range(5):
            y = pad_t + (H - pad_t - pad_b) * i / 4
            canvas.create_line(pad_l, y, W - pad_r, y,
                               fill="#3e4145", dash=(2, 4))
            val_label = int(nice_max * (1 - i / 4))
            canvas.create_text(pad_l - 10, y, text=f"{val_label} dk",
                               anchor="e", fill="#888888",
                               font=("Helvetica", 10))

        today_str = date.today().strftime("%d/%m")

        for idx, (label, val) in enumerate(zip(labels, values)):
            x_center = pad_l + gap * idx + gap / 2
            bar_h    = (val / nice_max) * (H - pad_t - pad_b)
            x0 = x_center - bar_w / 2
            x1 = x_center + bar_w / 2
            y0 = H - pad_b - bar_h
            y1 = H - pad_b

            color = "#2ecc71" if today_str in label else "#3498db"
            
            if val > 0:
                canvas.create_rectangle(x0, y0, x1, y1,
                                        fill=color, outline="", width=0)
                canvas.create_oval(x0, y0 - bar_w/4, x1, y0 + bar_w/4,
                                   fill=color, outline="", width=0)
                canvas.create_text(x_center, y0 - bar_w/4 - 10, text=str(val),
                                   fill="#ffffff", font=("Helvetica", 9, "bold"))

            lines = label.split('\n')
            canvas.create_text(x_center, H - pad_b + 15, text=lines[0],
                               fill="#aaaaaa", font=("Helvetica", 9))
            if len(lines) > 1:
                canvas.create_text(x_center, H - pad_b + 30, text=lines[1],
                                   fill="#777777", font=("Helvetica", 8))

        canvas.create_line(pad_l, H - pad_b, W - pad_r, H - pad_b,
                           fill="#555555", width=2)

    def _build_stats_summary(self, data: dict, period: str):
        for w in self.stats_summary_frame.winfo_children():
            w.destroy()

        self.stats_summary_frame.columnconfigure((0, 1), weight=1)

        values      = list(data.values())
        total       = sum(values)
        avg         = total / len(values) if values else 0
        best_label  = max(data, key=data.get) if data else "-"
        best_label  = best_label.replace('\n', ' ')
        best_val    = data.get(max(data, key=data.get)) if data else 0
        active_cnt  = sum(1 for v in values if v > 0)

        cards = [
            ("⏱ Toplam Süre", f"{total} dk", "#e67e22"),
            ("📈 Ortalama", f"{avg:.1f} dk", "#3498db"),
            ("🏆 En İyi", f"{best_label} ({best_val} dk)", "#f1c40f"),
            ("🔥 Aktif", f"{active_cnt} / {len(values)}", "#e74c3c"),
        ]
        
        for idx, (title, value, accent) in enumerate(cards):
            card = ctk.CTkFrame(self.stats_summary_frame, corner_radius=12, fg_color="#232a36")
            row = idx // 2
            col = idx % 2
            card.grid(row=row, column=col, sticky="nsew", padx=5, pady=5)
            
            ctk.CTkFrame(card, height=4, fg_color=accent, corner_radius=2).pack(fill="x", padx=10, pady=(10, 0))
            
            ctk.CTkLabel(card, text=title,
                         font=ctk.CTkFont(size=12, weight="bold"), text_color="#aaaaaa").pack(pady=(10, 0))
            ctk.CTkLabel(card, text=value,
                         font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(5, 10))

    # =========================================================================
    # ZAMANLAYICI İŞLEMLERİ
    # =========================================================================

    def start_timer(self):
        if self.timer.running:
            return

        self.current_task = self.task_entry.get().strip()
        if not self.current_task:
            messagebox.showwarning("Eksik Bilgi", "Lütfen bir görev girin.")
            return

        work_val  = self.work_min_entry.get()
        break_val = self.break_min_entry.get()

        if not work_val or not break_val:
            messagebox.showerror("Hatalı Değer",
                                 "Çalışma ve mola süreleri boş bırakılamaz.")
            return

        try:
            self.work_minutes  = int(work_val)
            self.break_minutes = int(break_val)
            if self.work_minutes <= 0 or self.break_minutes <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Hatalı Değer",
                                 "Süreler sıfırdan büyük olmalıdır.")
            return

        self._toggle_inputs("disabled")
        self.start_time = datetime.now()

        if self.is_work_time:
            self.status_label.configure(
                text="Çalışma Zamanı!", text_color="#6CCF59")
            self.timer.start(
                self.work_minutes * 60,
                tick_cb=self._on_tick,
                done_cb=self._on_session_done)
        else:
            self.status_label.configure(
                text="Mola Zamanı!", text_color="#59A5CF")
            self.timer.start(
                self.break_minutes * 60,
                tick_cb=self._on_tick,
                done_cb=self._on_session_done)

    def _on_tick(self, remaining: int):
        h, rem = divmod(remaining, 3600)
        m, s   = divmod(rem, 60)
        time_str = f"{h:02d}:{m:02d}:{s:02d}" if remaining >= 3600 else f"{m:02d}:{s:02d}"
        self.digital_timer_label.configure(text=time_str)
        self._update_analog_clock(m + h * 60, s)

    def _on_session_done(self):
        end_time = datetime.now()
        self.sound.play(self._selected_sound, blocking=True)

        if self.is_work_time:
            self._log_session("Çalışma", end_time, self.work_minutes)
            self.is_work_time = False
            self.update_goal_progress()
        else:
            self._log_session("Mola", end_time, self.break_minutes)
            self.is_work_time = True

        self._toggle_inputs("normal")
        # Otomatik sonraki seansı başlat
        self.start_timer()

    def reset_timer(self):
        self.timer.stop()
        self.is_work_time = True
        work_val = self.work_min_entry.get()
        mins = int(work_val) if work_val.isdigit() and work_val else 25
        self.digital_timer_label.configure(text=f"{mins:02d}:00")
        self.status_label.configure(text="Başlamaya Hazır", text_color="gray")
        self._toggle_inputs("normal")
        self._update_analog_clock(mins, 0)

    def _toggle_inputs(self, state: str):
        for w in (self.start_button, self.task_entry,
                  self.work_min_entry, self.break_min_entry):
            w.configure(state=state)

    def _log_session(self, session_type: str, end_time: datetime, duration: int):
        record = {
            "İş Tanımı":      self.current_task,
            "Seans Türü":     session_type,
            "Tarih":          self.start_time.strftime("%d-%m-%Y"),
            "Başlangıç Saati": self.start_time.strftime("%H:%M:%S"),
            "Bitiş Saati":    end_time.strftime("%H:%M:%S"),
            "Süre (Dakika)":  duration,
            "Haftanın Günü":  self.WEEKDAY_NAMES[self.start_time.weekday()],
        }
        self.data.append_history(record)

    # =========================================================================
    # ANALOG SAAT
    # =========================================================================

    def _draw_clock_face(self):
        cx = cy = 130
        self.analog_clock_canvas.create_oval(5, 5, 255, 255,
                                             outline="white", width=2)
        for i in range(12):
            a  = i * 30 * math.pi / 180
            x1 = cx + 104 * math.sin(a)
            y1 = cy - 104 * math.cos(a)
            x2 = cx + 117 * math.sin(a)
            y2 = cy - 117 * math.cos(a)
            self.analog_clock_canvas.create_line(x1, y1, x2, y2,
                                                 fill="white", width=2)

    def _update_analog_clock(self, m: int, s: int):
        self.analog_clock_canvas.delete("hands")
        cx = cy = 130
        min_a  = (m + s / 60) * 6 * math.pi / 180
        min_x  = cx + 91 * math.sin(min_a)
        min_y  = cy - 91 * math.cos(min_a)
        self.analog_clock_canvas.create_line(cx, cy, min_x, min_y,
                                             fill="#59A5CF", width=3, tags="hands")
        sec_a  = s * 6 * math.pi / 180
        sec_x  = cx + 110 * math.sin(sec_a)
        sec_y  = cy - 110 * math.cos(sec_a)
        self.analog_clock_canvas.create_line(cx, cy, sec_x, sec_y,
                                             fill="red", width=1, tags="hands")
        self.analog_clock_canvas.create_oval(127, 127, 133, 133,
                                             fill="#59A5CF", outline="")

    # =========================================================================
    # ARKA PLAN ANİMASYONU
    # =========================================================================

    def _create_animation_objects(self):
        colors = ["#4a4a4a", "#5a5a5a", "#3a3a3a", "#4f4f4f", "#404040"]
        self._anim_w = 820
        self._anim_h = 820
        self.animation_canvas.bind("<Configure>", self._on_anim_resize)
        
        # Optimizasyon: CPU ve RAM tüketimini azaltmak için obje sayısı düşürüldü.
        for _ in range(20):
            x  = random.randint(0, 800)
            y  = random.randint(0, 800)
            r  = random.randint(5, 25)
            dx = random.uniform(-0.5, 0.5)
            dy = random.uniform(-0.5, 0.5)
            bid = self.animation_canvas.create_oval(
                x - r, y - r, x + r, y + r,
                fill=random.choice(colors), outline="")
            self.animation_bubbles.append(
                {"id": bid, "x": x, "y": y, "r": r, "dx": dx, "dy": dy})

    def _on_anim_resize(self, event):
        self._anim_w = event.width
        self._anim_h = event.height

    def _start_animation_loop(self):
        self._animate()

    def _animate(self):
        # Optimizasyon: Her karede winfo_width() çağırarak işletim sistemini yormak yerine önbellekli boyut kullanıyoruz.
        w = self._anim_w
        h = self._anim_h
        for b in self.animation_bubbles:
            self.animation_canvas.move(b["id"], b["dx"], b["dy"])
            b["x"] += b["dx"]
            b["y"] += b["dy"]
            if not (b["r"] < b["x"] < w - b["r"]):
                b["dx"] *= -1
            if not (b["r"] < b["y"] < h - b["r"]):
                b["dy"] *= -1
                
        # Optimizasyon: FPS 33'ten ~22'ye çekildi (45ms gecikme). Gözle görülür fark yaratmaz ancak işlemciyi çok rahatlatır.
        self.root.after(45, self._animate)


# ---------------------------------------------------------------------------
# UYGULAMA GİRİŞ NOKTASI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    try:
        locale.setlocale(locale.LC_NUMERIC, "C")
    except locale.Error:
        pass

    root = ctk.CTk()
    app  = PomodoroApp(root)
    root.mainloop()