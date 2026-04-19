import os
import sys
import hashlib
import shutil
import re 
import uuid 

# =================================================================================
# FIX LỖI TCL/TK (Environment Fix)
# =================================================================================
if os.name == 'nt':
    possible_paths = [
        r"C:\Users\Huy\AppData\Local\Programs\Python\Python313",
        os.path.dirname(sys.executable)
    ]
    for base_path in possible_paths:
        tcl_path = os.path.join(base_path, "tcl", "tcl8.6")
        tk_path = os.path.join(base_path, "tcl", "tk8.6")
        if os.path.exists(tcl_path) and os.path.exists(tk_path):
            os.environ['TCL_LIBRARY'] = tcl_path
            os.environ['TK_LIBRARY'] = tk_path
            break
# =================================================================================

import customtkinter as ctk
import threading
import tkinter.messagebox as messagebox
import concurrent.futures
from PIL import Image
from mangadex_api import MangaDexAPI
from hentaifox_api import HentaiFoxAPI # Import module mới
from utils import clean_filename, create_folder, load_image_from_url

# --- CẤU HÌNH GIAO DIỆN ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

COLOR_CARD_BG = ("#EBEBEB", "#212121")
COLOR_HEADER_BG = ("#CCCCCC", "#1A1A1A")
COLOR_ACCENT = "#1f6aa5"
COLOR_DELETE = "#c0392b"
COLOR_KEEP = "#27ae60"
COLOR_CONVERT = "#d35400" 

# --- HELPER FUNCTIONS ---
def get_file_hash(filepath):
    hasher = hashlib.md5()
    try:
        with open(filepath, 'rb') as f:
            buf = f.read(131072) 
            while len(buf) > 0:
                hasher.update(buf)
                buf = f.read(131072)
        return hasher.hexdigest()
    except:
        return None

def is_uuid_filename(filename):
    name, _ = os.path.splitext(filename)
    pattern = r'^([a-f0-9]{32}|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})$'
    return bool(re.match(pattern, name, re.IGNORECASE))

def format_bytes(size):
    power = 2**10
    n = 0
    power_labels = {0 : '', 1: 'K', 2: 'M', 3: 'G', 4: 'T'}
    while size > power:
        size /= power
        n += 1
    return f"{size:.2f} {power_labels[n]}B"

# --- COMPONENT: DUPLICATE ROW (TAB 2) ---
class DuplicateGroupRow(ctk.CTkFrame):
    def __init__(self, master, hash_val, file_paths, on_action_callback, **kwargs):
        super().__init__(master, fg_color=COLOR_CARD_BG, corner_radius=8, border_width=1, border_color=("#AAA", "#333"), **kwargs)
        self.hash_val = hash_val
        self.file_paths = file_paths 
        self.on_action = on_action_callback
        
        self.grid_columnconfigure(1, weight=1)

        self.img_label = ctk.CTkLabel(self, text="", width=60, height=85, fg_color=("#DDD", "#111"), corner_radius=5)
        self.img_label.grid(row=0, column=0, rowspan=2, padx=10, pady=10)
        threading.Thread(target=self._load_thumb, daemon=True).start()

        file_count = len(file_paths)
        try: file_size = os.path.getsize(file_paths[0])
        except: file_size = 0
        total_saved = file_size * (file_count - 1)
        
        info_text = f"Found {file_count} copies"
        detail_text = f"Size: {format_bytes(file_size)} | Wasted: {format_bytes(total_saved)}\n"
        detail_text += "Locations: " + ", ".join([os.path.basename(os.path.dirname(p)) for p in file_paths[:3]])
        if file_count > 3: detail_text += "..."

        self.lbl_info = ctk.CTkLabel(self, text=info_text, font=("Roboto", 14, "bold"), anchor="w", text_color="orange")
        self.lbl_info.grid(row=0, column=1, sticky="sw", padx=(0, 10), pady=(10, 0))

        self.lbl_detail = ctk.CTkLabel(self, text=detail_text, font=("Roboto", 11), text_color="gray", anchor="nw", justify="left")
        self.lbl_detail.grid(row=1, column=1, sticky="nw", padx=(0, 10), pady=(0, 10))

        self.btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.btn_frame.grid(row=0, column=2, rowspan=2, padx=10)

        self.btn_keep_one = ctk.CTkButton(self.btn_frame, text="Keep 1 Only", width=100, fg_color=COLOR_KEEP, hover_color="darkgreen", 
                                          command=lambda: self.on_action("keep_one", self.hash_val))
        self.btn_keep_one.pack(pady=2)

        self.btn_del_all = ctk.CTkButton(self.btn_frame, text="Delete All", width=100, fg_color=COLOR_DELETE, hover_color="darkred",
                                         command=lambda: self.on_action("delete_all", self.hash_val))
        self.btn_del_all.pack(pady=2)

    def _load_thumb(self):
        try:
            if self.file_paths and os.path.exists(self.file_paths[0]):
                pil_img = Image.open(self.file_paths[0])
                pil_img.thumbnail((60, 85))
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                self.after(0, lambda: self.img_label.configure(image=ctk_img))
        except: pass

# --- COMPONENT: NON-UUID ROW (TAB 3) ---
class NonUuidRow(ctk.CTkFrame):
    def __init__(self, master, folder_path, files, on_action_callback, **kwargs):
        super().__init__(master, fg_color=COLOR_CARD_BG, corner_radius=8, border_width=1, border_color=("#AAA", "#333"), **kwargs)
        self.folder_path = folder_path
        self.files = files
        self.on_action = on_action_callback
        
        self.grid_columnconfigure(1, weight=1)

        self.img_label = ctk.CTkLabel(self, text="", width=60, height=85, fg_color=("#DDD", "#111"), corner_radius=5)
        self.img_label.grid(row=0, column=0, rowspan=2, padx=10, pady=10)
        threading.Thread(target=self._load_thumb, daemon=True).start()

        manga_name = os.path.basename(os.path.dirname(folder_path))
        chap_name = os.path.basename(folder_path)
        
        self.lbl_info = ctk.CTkLabel(self, text=f"{manga_name} \n> {chap_name}", font=("Roboto", 13, "bold"), anchor="w", justify="left")
        self.lbl_info.grid(row=0, column=1, sticky="sw", padx=(0, 10), pady=(10, 0))

        detail_txt = f"Non-UUID Files: {len(files)}\nExamples: {', '.join([os.path.basename(f) for f in files[:3]])}..."
        self.lbl_detail = ctk.CTkLabel(self, text=detail_txt, font=("Roboto", 11), text_color="gray", anchor="nw", justify="left")
        self.lbl_detail.grid(row=1, column=1, sticky="nw", padx=(0, 10), pady=(0, 10))

        self.btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.btn_frame.grid(row=0, column=2, rowspan=2, padx=10)

        self.btn_chap = ctk.CTkButton(self.btn_frame, text="Convert Chapter", width=120, fg_color=COLOR_CONVERT, 
                                      command=lambda: self.on_action("convert_chapter", self.folder_path))
        self.btn_chap.pack(pady=2)

        self.btn_manga = ctk.CTkButton(self.btn_frame, text="Convert Manga", width=120, fg_color="#7f8c8d", hover_color="#555",
                                       command=lambda: self.on_action("convert_manga", self.folder_path))
        self.btn_manga.pack(pady=2)

    def _load_thumb(self):
        try:
            if self.files and os.path.exists(self.files[0]):
                pil_img = Image.open(self.files[0])
                pil_img.thumbnail((60, 85))
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                self.after(0, lambda: self.img_label.configure(image=ctk_img))
        except: pass


# --- COMPONENT: MANGA SEARCH ROW (TAB 1) ---
class MangaRow(ctk.CTkFrame):
    def __init__(self, master, manga_data, on_click_callback, search_query="", **kwargs):
        super().__init__(master, fg_color=COLOR_CARD_BG, corner_radius=8, border_width=1, border_color=("#AAA", "#333"), **kwargs)
        self.manga_data = manga_data
        self.on_click = on_click_callback
        self.grid_columnconfigure(1, weight=1) 

        self.img_label = ctk.CTkLabel(self, text="", width=60, height=85, fg_color=("#DDD", "#111"), corner_radius=5)
        self.img_label.grid(row=0, column=0, rowspan=2, padx=10, pady=10)

        title_text = f"{manga_data['title']}"
        if search_query and search_query.lower() not in title_text.lower():
            matched_alt = None
            for alt in manga_data.get('alt_titles', []):
                if search_query.lower() in alt.lower():
                    matched_alt = alt
                    break
            if matched_alt:
                if len(matched_alt) > 50: matched_alt = matched_alt[:47] + "..."
                title_text += f"\n(AKA: {matched_alt})"

        self.title_lbl = ctk.CTkLabel(self, text=title_text, font=("Roboto", 15, "bold"), anchor="w", wraplength=400, justify="left")
        self.title_lbl.grid(row=0, column=1, sticky="sw", padx=(0, 10), pady=(10, 0))

        meta_text = f"👤 {manga_data['author']}\n🎨 {manga_data['artist']}"
        self.meta_lbl = ctk.CTkLabel(self, text=meta_text, font=("Roboto", 12), text_color=("gray40", "gray70"), anchor="nw", justify="left")
        self.meta_lbl.grid(row=1, column=1, sticky="nw", padx=(0, 10), pady=(2, 10))

        year_txt = str(manga_data['year']) if manga_data['year'] else "N/A"
        ctk.CTkLabel(self, text=year_txt, width=80, font=("Roboto", 13)).grid(row=0, column=2, rowspan=2, padx=5)

        rating_val = manga_data['rating']
        r_text = f"★ {rating_val:.1f}" if rating_val else "N/A"
        r_color = "#FFD700" if rating_val and rating_val >= 8 else ("#FF8C00" if rating_val and rating_val >= 6 else "gray")
        ctk.CTkLabel(self, text=r_text, width=80, font=("Roboto", 13, "bold"), text_color=r_color).grid(row=0, column=3, rowspan=2, padx=5)

        follows_txt = f"❤ {manga_data['follows']:,}" if manga_data['follows'] else "0"
        ctk.CTkLabel(self, text=follows_txt, width=100, font=("Roboto", 13)).grid(row=0, column=4, rowspan=2, padx=5)

        self.btn_select = ctk.CTkButton(self, text="Select", width=80, height=30, command=self._on_select)
        self.btn_select.grid(row=0, column=5, rowspan=2, padx=15)

        if manga_data['cover_url']:
            threading.Thread(target=self._load_cover, daemon=True).start()

    def _load_cover(self):
        pil_img = load_image_from_url(self.manga_data['cover_url'], size=(60, 85))
        if pil_img:
            ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(60, 85))
            try:
                self.after(0, lambda: self.img_label.configure(image=ctk_img, text=""))
            except: pass

    def _on_select(self):
        self.on_click(self.manga_data)


# --- MAIN APPLICATION ---
class MangaApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Manga Downloader Pro (Multi-Source)")
        self.geometry("1200x850") 
        
        self.api = MangaDexAPI()
        self.hf_api = HentaiFoxAPI()
        
        self.current_source = "MangaDex" # Default Mode
        self.current_manga = None # MangaDex
        self.hf_current_gallery = None # HentaiFox
        
        self.search_results = []
        self.is_downloading = False
        
        # Data
        self.duplicate_groups = {} 
        self.non_uuid_groups = {}

        self._setup_ui()

    def _setup_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ================= LEFT SIDEBAR =================
        self.sidebar = ctk.CTkFrame(self, width=300, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(13, weight=1) 

        # 1. Header
        ctk.CTkLabel(self.sidebar, text="MANGA\nDOWNLOADER", font=("Impact", 24), text_color=COLOR_ACCENT).grid(row=0, column=0, padx=20, pady=(20, 10))

        # 1.5 Source Switcher [NEW]
        self.source_switch = ctk.CTkSegmentedButton(self.sidebar, values=["MangaDex", "HentaiFox"], command=self.on_source_change)
        self.source_switch.grid(row=1, column=0, padx=20, pady=(0, 15), sticky="ew")
        self.source_switch.set("MangaDex")

        # 2. Search
        self.entry_search = ctk.CTkEntry(self.sidebar, placeholder_text="Manga Name or UUID...", height=35)
        self.entry_search.grid(row=2, column=0, padx=20, pady=(0, 10), sticky="ew")
        self.entry_search.bind("<Return>", lambda e: self.start_search())

        self.btn_search = ctk.CTkButton(self.sidebar, text="🔍 SEARCH", height=40, font=("Roboto", 13, "bold"), command=self.start_search)
        self.btn_search.grid(row=3, column=0, padx=20, pady=(0, 20), sticky="ew")

        # 3. Selected Info
        self.info_frame = ctk.CTkFrame(self.sidebar, fg_color=("#E0E0E0", "#2b2b2b"))
        self.info_frame.grid(row=4, column=0, padx=20, pady=10, sticky="ew")
        self.info_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self.info_frame, text="SELECTED MANGA", font=("Roboto", 10, "bold"), text_color="gray").pack(pady=(5,0))
        self.lbl_selected = ctk.CTkLabel(self.info_frame, text="None", font=("Roboto", 14, "bold"), wraplength=250)
        self.lbl_selected.pack(pady=5, padx=10)

        # 4. MangaDex Specific Options
        self.opt_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.opt_frame.grid(row=5, column=0, sticky="ew", padx=20)
        self.opt_frame.grid_columnconfigure(0, weight=1)
        self.opt_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(self.opt_frame, text="Language:", font=("Roboto", 12)).grid(row=0, column=0, sticky="w")
        self.opt_lang = ctk.CTkOptionMenu(self.opt_frame, values=["-"], command=self.update_chapters_ui, width=120)
        self.opt_lang.grid(row=0, column=1, sticky="e")

        self.lbl_chap_count = ctk.CTkLabel(self.sidebar, text="Available Chapters: 0", font=("Roboto", 12))
        self.lbl_chap_count.grid(row=6, column=0, padx=20, pady=(5, 10))

        # UUID Toggle
        self.switch_uuid = ctk.CTkSwitch(self.sidebar, text="Use UUID Filenames", font=("Roboto", 12))
        self.switch_uuid.grid(row=7, column=0, padx=20, pady=(0, 10), sticky="ew")

        # 5. Download Button
        self.btn_download = ctk.CTkButton(self.sidebar, text="DOWNLOAD ALL", height=45, fg_color="green", hover_color="darkgreen", font=("Roboto", 14, "bold"), state="disabled", command=self.start_download)
        self.btn_download.grid(row=8, column=0, padx=20, pady=(10, 20), sticky="ew")

        # 6. Live Preview
        self.status_frame = ctk.CTkFrame(self.sidebar, fg_color=("#E0E0E0", "#1e1e1e"), corner_radius=10)
        self.status_frame.grid(row=9, column=0, padx=20, pady=10, sticky="ew")
        self.status_frame.grid_columnconfigure(0, weight=1) 
        
        ctk.CTkLabel(self.status_frame, text="LIVE PREVIEW / COVER", font=("Roboto", 10, "bold"), text_color="gray").pack(pady=(5,0))
        self.lbl_preview = ctk.CTkLabel(self.status_frame, text="", width=150, height=210, fg_color="black", corner_radius=5)
        self.lbl_preview.pack(pady=10, padx=10)

        self.lbl_status_detail = ctk.CTkLabel(self.status_frame, text="Waiting...", font=("Consolas", 11), text_color=COLOR_ACCENT, wraplength=240)
        self.lbl_status_detail.pack(pady=(0, 10))

        # 7. Logs & Progress
        self.textbox_log = ctk.CTkTextbox(self.sidebar, height=100, font=("Consolas", 10))
        self.textbox_log.grid(row=12, column=0, padx=10, pady=(0, 5), sticky="nsew")
        
        self.progress_bar = ctk.CTkProgressBar(self.sidebar, height=12)
        self.progress_bar.grid(row=13, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.progress_bar.set(0)

        # ================= RIGHT CONTENT =================
        self.tab_view = ctk.CTkTabview(self)
        self.tab_view.grid(row=0, column=1, sticky="nsew", padx=20, pady=10)
        
        self.tab_search = self.tab_view.add("Search & Download")
        self.tab_cleaner = self.tab_view.add("Duplicate Cleaner")
        self.tab_uuid = self.tab_view.add("UUID Converter") 

        self._setup_search_ui()
        self._setup_cleaner_ui()
        self._setup_uuid_ui()

        self.log("System Ready.")

    def on_source_change(self, choice):
        """Thay đổi UI tuỳ thuộc vào Source được chọn"""
        self.current_source = choice
        self.lbl_selected.configure(text="None")
        self.btn_download.configure(state="disabled")
        
        # Clear search results
        for w in self.scroll_results.winfo_children(): 
            w.destroy()

        if choice == "HentaiFox":
            self.entry_search.configure(placeholder_text="Enter Gallery Code (VD: 161370)...")
            self.btn_search.configure(text="🔍 LOAD GALLERY INFO")
            self.opt_frame.grid_remove() # Ẩn MangaDex Options
            self.lbl_chap_count.grid_remove()
            self.log("Switched to HentaiFox mode.")
        else:
            self.entry_search.configure(placeholder_text="Manga Name or UUID...")
            self.btn_search.configure(text="🔍 SEARCH")
            self.opt_frame.grid() # Hiện MangaDex Options
            self.lbl_chap_count.grid()
            self.log("Switched to MangaDex mode.")

    # ... (Các hàm setup Cleaner và UUID UI giữ nguyên)
    def _setup_search_ui(self):
        self.tab_search.grid_rowconfigure(2, weight=1)
        self.tab_search.grid_columnconfigure(0, weight=1)
        
        top_bar = ctk.CTkFrame(self.tab_search, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(top_bar, text="Search Results / Gallery Info", font=("Roboto", 20, "bold")).pack(side="left")
        
        # Cho phép ẩn Sort menu khi ở Mode HentaiFox (vì không có Search List)
        self.sort_frame = ctk.CTkFrame(top_bar, fg_color="transparent")
        self.sort_frame.pack(side="right")
        self.opt_sort = ctk.CTkOptionMenu(self.sort_frame, width=150, values=["Relevance", "Rating", "Follows", "Year"], command=self.sort_results)
        self.opt_sort.pack(side="right")
        ctk.CTkLabel(self.sort_frame, text="Sort by: ", font=("Roboto", 12)).pack(side="right", padx=5)

        self.scroll_results = ctk.CTkScrollableFrame(self.tab_search, label_text="", fg_color="transparent")
        self.scroll_results.grid(row=2, column=0, sticky="nsew")
        self.scroll_results.grid_columnconfigure(0, weight=1)

    def _setup_cleaner_ui(self):
        self.tab_cleaner.grid_columnconfigure(0, weight=1)
        self.tab_cleaner.grid_rowconfigure(2, weight=1)
        
        ctrl_frame = ctk.CTkFrame(self.tab_cleaner, fg_color="transparent")
        ctrl_frame.grid(row=0, column=0, sticky="ew", pady=10)
        ctk.CTkLabel(ctrl_frame, text="Duplicate Image Detector", font=("Roboto", 20, "bold")).pack(side="left")
        self.btn_scan = ctk.CTkButton(ctrl_frame, text="SCAN 'output'", font=("Roboto", 12, "bold"), width=150, height=40, command=self.start_scan_duplicates)
        self.btn_scan.pack(side="right", padx=10)

        action_frame = ctk.CTkFrame(self.tab_cleaner, fg_color=COLOR_CARD_BG)
        action_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(action_frame, text="Global Actions:", font=("Roboto", 12, "bold")).pack(side="left", padx=20, pady=10)
        ctk.CTkButton(action_frame, text="Keep 1 All", fg_color=COLOR_KEEP, command=lambda: self.apply_all_duplicates("keep_one")).pack(side="left", padx=10)
        ctk.CTkButton(action_frame, text="Delete All Dupes", fg_color=COLOR_DELETE, command=lambda: self.apply_all_duplicates("delete_all")).pack(side="left", padx=10)
        
        self.lbl_scan_status = ctk.CTkLabel(action_frame, text="Ready.", text_color="gray")
        self.lbl_scan_status.pack(side="right", padx=20)

        self.scroll_cleaner = ctk.CTkScrollableFrame(self.tab_cleaner, label_text="Duplicate Groups", fg_color="transparent")
        self.scroll_cleaner.grid(row=2, column=0, sticky="nsew")
        self.scroll_cleaner.grid_columnconfigure(0, weight=1)

    def _setup_uuid_ui(self):
        self.tab_uuid.grid_columnconfigure(0, weight=1)
        self.tab_uuid.grid_rowconfigure(2, weight=1)

        ctrl_frame = ctk.CTkFrame(self.tab_uuid, fg_color="transparent")
        ctrl_frame.grid(row=0, column=0, sticky="ew", pady=10)
        
        ctk.CTkLabel(ctrl_frame, text="Filename Standardizer (UUID)", font=("Roboto", 20, "bold")).pack(side="left")
        self.btn_scan_uuid = ctk.CTkButton(ctrl_frame, text="SCAN NON-UUID FILES", font=("Roboto", 12, "bold"), width=200, height=40, fg_color=COLOR_CONVERT, hover_color="#e67e22", command=self.start_scan_uuid)
        self.btn_scan_uuid.pack(side="right", padx=10)

        action_frame = ctk.CTkFrame(self.tab_uuid, fg_color=COLOR_CARD_BG)
        action_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        
        ctk.CTkLabel(action_frame, text="Global Actions:", font=("Roboto", 12, "bold")).pack(side="left", padx=20, pady=10)
        self.btn_convert_all = ctk.CTkButton(action_frame, text="CONVERT EVERYTHING TO UUID", fg_color=COLOR_CONVERT, hover_color="#e67e22", width=250, command=lambda: self.handle_uuid_action("convert_all", None))
        self.btn_convert_all.pack(side="left", padx=10)
        self.btn_convert_all.configure(state="disabled")
        
        self.lbl_uuid_status = ctk.CTkLabel(action_frame, text="Ready to scan.", text_color="gray")
        self.lbl_uuid_status.pack(side="right", padx=20)

        self.scroll_uuid = ctk.CTkScrollableFrame(self.tab_uuid, label_text="Folders with Non-UUID Files", fg_color="transparent")
        self.scroll_uuid.grid(row=2, column=0, sticky="nsew")
        self.scroll_uuid.grid_columnconfigure(0, weight=1)

    # --- TAB 3: UUID LOGIC --- (Giữ nguyên)
    def start_scan_uuid(self):
        output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
        if not os.path.exists(output_dir): return messagebox.showwarning("Warning", "Output folder not found!")
        self.btn_scan_uuid.configure(state="disabled", text="SCANNING...")
        self.btn_convert_all.configure(state="disabled")
        self.lbl_uuid_status.configure(text="Scanning filenames...")
        for widget in self.scroll_uuid.winfo_children(): widget.destroy()
        threading.Thread(target=self._scan_uuid_thread, args=(output_dir,), daemon=True).start()

    def _scan_uuid_thread(self, root_dir):
        temp_groups = {}
        total_files_checked = 0
        for dirpath, _, filenames in os.walk(root_dir):
            non_uuid_files = []
            for f in filenames:
                if f.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp')):
                    total_files_checked += 1
                    if not is_uuid_filename(f):
                        non_uuid_files.append(os.path.join(dirpath, f))
            if non_uuid_files: temp_groups[dirpath] = non_uuid_files
        self.non_uuid_groups = temp_groups
        self.after(0, lambda: self._render_uuid_results(total_files_checked))

    def _render_uuid_results(self, scanned_count):
        count_files = sum(len(v) for v in self.non_uuid_groups.values())
        self.lbl_uuid_status.configure(text=f"Found {count_files} non-standard files.")
        self.btn_scan_uuid.configure(state="normal", text="SCAN NON-UUID FILES")
        if count_files > 0: self.btn_convert_all.configure(state="normal")
        else: return ctk.CTkLabel(self.scroll_uuid, text="All files are already UUIDs! Good job!", font=("Roboto", 16)).pack(pady=50)
        for folder, files in self.non_uuid_groups.items():
            NonUuidRow(self.scroll_uuid, folder, files, self.handle_uuid_action).pack(fill="x", pady=5, padx=5)

    def handle_uuid_action(self, action, target):
        files_to_convert = []
        if action == "convert_chapter" and target in self.non_uuid_groups:
            files_to_convert.extend(self.non_uuid_groups[target])
        elif action == "convert_manga":
            manga_dir = os.path.dirname(target)
            for folder, files in self.non_uuid_groups.items():
                if folder.startswith(manga_dir): files_to_convert.extend(files)
        elif action == "convert_all":
            if not messagebox.askyesno("Confirm", "Convert ALL filenames to UUID?"): return
            for files in self.non_uuid_groups.values(): files_to_convert.extend(files)

        if files_to_convert: threading.Thread(target=self._convert_files_to_uuid, args=(files_to_convert,), daemon=True).start()

    def _convert_files_to_uuid(self, file_list):
        count = 0
        total = len(file_list)
        self.after(0, lambda: self.btn_convert_all.configure(state="disabled", text="CONVERTING..."))
        for old_path in file_list:
            if os.path.exists(old_path):
                try:
                    dirname = os.path.dirname(old_path)
                    ext = os.path.splitext(old_path)[1]
                    new_name = f"{uuid.uuid4().hex}{ext}"
                    os.rename(old_path, os.path.join(dirname, new_name))
                    count += 1
                    if count % 10 == 0: self.after(0, lambda c=count, t=total: self.lbl_uuid_status.configure(text=f"Converted: {c}/{t}"))
                except: pass
        self.after(0, lambda: self.lbl_uuid_status.configure(text="Conversion Finished."))
        self.after(0, lambda: self.btn_convert_all.configure(state="normal", text="CONVERT EVERYTHING TO UUID"))
        self.after(0, lambda: messagebox.showinfo("Done", f"Converted {count} files successfully!"))
        self.after(0, self.start_scan_uuid)

    # --- TAB 2: CLEANER LOGIC --- (Giữ nguyên)
    def start_scan_duplicates(self):
        output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
        if not os.path.exists(output_dir): return
        self.btn_scan.configure(state="disabled", text="SCANNING...")
        self.lbl_scan_status.configure(text="Scanning... Please wait.")
        for widget in self.scroll_cleaner.winfo_children(): widget.destroy()
        threading.Thread(target=self._scan_process, args=(output_dir,), daemon=True).start()

    def _scan_process(self, root_dir):
        image_hashes = {} 
        all_files = []
        for dirpath, _, filenames in os.walk(root_dir):
            for f in filenames:
                if f.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp')): all_files.append(os.path.join(dirpath, f))
        
        total_files = len(all_files)
        processed = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            future_to_path = {executor.submit(get_file_hash, p): p for p in all_files}
            for future in concurrent.futures.as_completed(future_to_path):
                fpath = future_to_path[future]
                try:
                    h = future.result()
                    if h:
                        if h in image_hashes: image_hashes[h].append(fpath)
                        else: image_hashes[h] = [fpath]
                except: pass
                processed += 1
                if processed % 50 == 0 or processed == total_files:
                    self.after(0, lambda v=(processed / total_files): self.progress_bar.set(v))
        self.duplicate_groups = {k: v for k, v in image_hashes.items() if len(v) > 1}
        self.after(0, self._render_duplicates)

    def _render_duplicates(self):
        count_groups = len(self.duplicate_groups)
        self.lbl_scan_status.configure(text=f"Found {count_groups} duplicate groups.")
        self.progress_bar.set(1.0)
        self.btn_scan.configure(state="normal", text="SCAN 'output'")
        if count_groups == 0: return ctk.CTkLabel(self.scroll_cleaner, text="No duplicates found!", font=("Roboto", 16)).pack(pady=50)
        for h_val, paths in self.duplicate_groups.items():
            DuplicateGroupRow(self.scroll_cleaner, h_val, paths, self.handle_duplicate_action).pack(fill="x", pady=5, padx=5)

    def handle_duplicate_action(self, action, hash_val):
        if hash_val not in self.duplicate_groups: return
        paths = self.duplicate_groups[hash_val]
        files_to_delete = paths[1:] if action == "keep_one" else paths
        for p in files_to_delete:
            try: os.remove(p)
            except: pass
        del self.duplicate_groups[hash_val]
        for widget in self.scroll_cleaner.winfo_children():
            if isinstance(widget, DuplicateGroupRow) and widget.hash_val == hash_val: widget.destroy(); break

    def apply_all_duplicates(self, action):
        if not self.duplicate_groups: return
        if not messagebox.askyesno("Confirm", "Action Confirm?"): return
        for h in list(self.duplicate_groups.keys()): self.handle_duplicate_action(action, h)
        messagebox.showinfo("Done", "Clean up completed!")
        self.start_scan_duplicates()

    # --- SEARCH & DOWNLOAD LOGIC ---
    def log(self, msg):
        self.textbox_log.insert("end", ">> " + str(msg) + "\n")
        self.textbox_log.see("end")

    def set_status_detail(self, text):
        self.lbl_status_detail.configure(text=text)

    def update_preview_image(self, image_source):
        try:
            if isinstance(image_source, str):
                if os.path.isfile(image_source): pil_img = Image.open(image_source)
                else: pil_img = load_image_from_url(image_source, size=None)
            else: pil_img = image_source 
            if pil_img:
                pil_img.thumbnail((150, 210), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                self.lbl_preview.configure(image=ctk_img, text="")
        except: pass

    def start_search(self):
        query = self.entry_search.get().strip()
        if not query: return
        self.tab_view.set("Search & Download")
        for w in self.scroll_results.winfo_children(): w.destroy()
        self.btn_search.configure(state="disabled")
        
        if self.current_source == "HentaiFox":
            self.log(f"Fetching Gallery Info: {query}...")
            threading.Thread(target=self._load_hf_gallery, args=(query,), daemon=True).start()
        else:
            self.log(f"Searching MangaDex: {query}...")
            threading.Thread(target=self._search_thread, args=(query,), daemon=True).start()

    # --- HENTAIFOX LOGIC ---
    def _load_hf_gallery(self, code):
        try:
            gallery = self.hf_api.get_gallery_info(code)
            if gallery:
                self.hf_current_gallery = gallery
                
                # Hiển thị kết quả vào scroll_results để preview
                ctk.CTkLabel(self.scroll_results, text=f"📁 HentaiFox Gallery: {gallery['title']}", font=("Roboto", 16, "bold")).pack(pady=(20, 5))
                ctk.CTkLabel(self.scroll_results, text=f"Total Pages: {gallery['total_pages']}", font=("Roboto", 14)).pack(pady=5)
                ctk.CTkLabel(self.scroll_results, text="Click 'DOWNLOAD ALL' on sidebar to start.", text_color=COLOR_KEEP).pack(pady=5)

                self.after(0, lambda: self.lbl_selected.configure(text=f"[HF] {gallery['title']}"))
                self.after(0, lambda: self.log(f"Found HF: {gallery['title']} ({gallery['total_pages']} pages)"))
                self.after(0, lambda: self.btn_download.configure(state="normal"))
                
                if gallery['cover_url']:
                    threading.Thread(target=lambda: self.after(0, lambda: self.update_preview_image(gallery['cover_url'])), daemon=True).start()
            else:
                self.after(0, lambda: self.log("Error: Gallery not found (404) or API blocked."))
                self.after(0, lambda: messagebox.showerror("Lỗi", "Không tìm thấy bộ truyện hoặc trang web trả về 404!"))
        finally:
            self.after(0, lambda: self.btn_search.configure(state="normal"))

    # --- MANGADEX LOGIC ---
    def _search_thread(self, query):
        try:
            results = self.api.search_manga_advanced(query)
            self.search_results = results 
            self.after(0, lambda: self.render_results(results, query))
            self.after(0, lambda: self.log(f"Found {len(results)} manga."))
        except Exception as e:
            self.after(0, lambda: self.log(f"Error: {e}"))
        finally:
             self.after(0, lambda: self.btn_search.configure(state="normal"))

    def render_results(self, manga_list, query=""):
        for w in self.scroll_results.winfo_children(): w.destroy()
        if not manga_list:
            ctk.CTkLabel(self.scroll_results, text="No results found.", font=("Roboto", 16)).pack(pady=50)
            return
        for m in manga_list:
            MangaRow(self.scroll_results, m, self.on_manga_selected, search_query=query).pack(fill="x", pady=4, padx=5)

    def sort_results(self, choice):
        if not self.search_results or self.current_source == "HentaiFox": return
        sorted_list = self.search_results.copy()
        if choice == "Rating": sorted_list.sort(key=lambda x: x['rating'], reverse=True)
        elif choice == "Follows": sorted_list.sort(key=lambda x: x['follows'], reverse=True)
        elif choice == "Year": sorted_list.sort(key=lambda x: str(x['year']) if x['year'] else "0", reverse=True)
        self.render_results(sorted_list, self.entry_search.get().strip())

    def on_manga_selected(self, manga_data):
        self.current_manga = manga_data
        self.lbl_selected.configure(text=f"{manga_data['title']}")
        self.log(f"Selected: {manga_data['title']}")
        self.lbl_status_detail.configure(text="Cover Art")
        if manga_data['cover_url']:
            threading.Thread(target=lambda: self.after(0, lambda: self.update_preview_image(manga_data['cover_url'])), daemon=True).start()
        self.opt_lang.set("-")
        self.opt_lang.configure(values=[])
        self.btn_download.configure(state="disabled")
        threading.Thread(target=self._load_languages, daemon=True).start()

    def _load_languages(self):
        langs = self.api.get_available_languages(self.current_manga['id'])
        prio = ['vi', 'en']
        langs = sorted(list(langs), key=lambda x: (x not in prio, x))
        def update():
            if langs:
                self.opt_lang.configure(values=langs)
                self.opt_lang.set(langs[0])
                self.update_chapters_ui()
            else:
                self.opt_lang.configure(values=["None"])
                self.opt_lang.set("None")
                self.lbl_chap_count.configure(text="No chapters found")
        self.after(0, update)

    def update_chapters_ui(self, choice=None):
        if not self.current_manga: return
        lang = self.opt_lang.get()
        if lang in ["-", "None"]: return
        threading.Thread(target=self._count_chapters, args=(lang,), daemon=True).start()

    def _count_chapters(self, lang):
        self.chapters = self.api.get_aggregate_chapters(self.current_manga['id'], lang)
        count = len(self.chapters)
        def update():
            self.lbl_chap_count.configure(text=f"Available Chapters: {count}")
            self.btn_download.configure(state="normal" if count > 0 else "disabled")
            if count > 0: self.log(f"Found {count} chapters in '{lang}'.")
        self.after(0, update)

    def start_download(self):
        self.is_downloading = True
        self.btn_download.configure(state="disabled", text="DOWNLOADING...", fg_color="gray")
        self.entry_search.configure(state="disabled")
        
        if self.current_source == "HentaiFox":
            threading.Thread(target=self._download_hf_process, daemon=True).start()
        else:
            threading.Thread(target=self._download_md_process, daemon=True).start()

    def _download_hf_process(self):
        """Tiến trình tải nội dung từ HentaiFox"""
        gal = self.hf_current_gallery
        manga_name = clean_filename(f"[HF] {gal['title']}")
        save_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", manga_name)
        create_folder(save_dir)
        
        total_pages = gal['total_pages']
        self.after(0, lambda: self.log(f"Starting HF download: {manga_name} ({total_pages} pages)"))
        
        def download_page_task(p):
            img_url = self.hf_api.get_image_url_for_page(gal['id'], p)
            if not img_url: return None # Trả về None nếu trang web là 404
            
            ext = img_url.split('.')[-1]
            if self.switch_uuid.get() == 1: file_name = f"{uuid.uuid4().hex}.{ext}"
            else: file_name = f"{p:03d}.{ext}"
                
            full_path = os.path.join(save_dir, file_name)
            if os.path.exists(full_path): return (p, full_path, True)
            
            success = self.hf_api.download_image(img_url, full_path)
            return (p, full_path, success)

        max_workers = 3
        hit_404 = False

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Gửi tải toàn bộ pages dựa trên giá trị đã parse được ở page 1
            future_to_page = {executor.submit(download_page_task, i): i for i in range(1, total_pages + 1)}
            
            completed = 0
            for future in concurrent.futures.as_completed(future_to_page):
                p = future_to_page[future]
                try:
                    res = future.result()
                    if res is None:
                        self.after(0, lambda p_num=p: self.log(f"Page {p_num}: 404 Not Found. Reached the end!"))
                        hit_404 = True
                    else:
                        p_num, fpath, success = res
                        if success:
                            self.after(0, lambda t=f"Page {p_num}/{total_pages}": self.set_status_detail(t))
                            self.after(0, lambda fp=fpath: self.update_preview_image(fp))
                except Exception as e:
                    self.after(0, lambda err=e: self.log(f"Err on page {p}: {err}"))
                
                completed += 1
                progress = min(1.0, completed / total_pages) if total_pages > 0 else 0
                self.after(0, lambda v=progress: self.progress_bar.set(v))

        self.is_downloading = False
        self.after(0, lambda: self.progress_bar.set(1.0))
        self.after(0, lambda: self.set_status_detail("HF Download Completed!"))
        self.after(0, lambda: self.log("All HF tasks finished."))
        self.after(0, lambda: self.btn_download.configure(state="normal", text="DOWNLOAD ALL", fg_color="green"))
        self.after(0, lambda: self.entry_search.configure(state="normal"))
        self.after(0, lambda: messagebox.showinfo("Success", f"Downloaded HF: {manga_name} successfully!"))

    def _download_md_process(self):
        """Tiến trình tải MangaDex cũ (đã được rename)"""
        if not self.current_manga or not hasattr(self, 'chapters'): return
        
        manga_name = clean_filename(self.current_manga['title'])
        save_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", manga_name)
        create_folder(save_dir)
        total_chapters = len(self.chapters)
        self.after(0, lambda: self.log(f"Starting MD download: {manga_name}"))
        
        max_workers = 3 
        for i, chap in enumerate(self.chapters):
            chap_num = chap['chapter']
            chap_dir_name = f"Chapter {chap_num}"
            chap_path = os.path.join(save_dir, chap_dir_name)
            progress_val = i / total_chapters
            self.after(0, lambda v=progress_val: self.progress_bar.set(v))
            
            if os.path.exists(chap_path) and os.listdir(chap_path):
                self.after(0, lambda c=chap_num: self.log(f"Skipping Chap {c} (Existed)"))
                continue
            
            create_folder(chap_path)
            self.after(0, lambda c=chap_num: self.log(f"Fetching URLs Chap {c}..."))
            img_urls = self.api.get_chapter_images(chap['id'])
            total_imgs = len(img_urls)
            if total_imgs == 0:
                self.after(0, lambda c=chap_num: self.log(f"Warning: No images in Chap {c}"))
                continue
                
            self.after(0, lambda c=chap_num, t=total_imgs: self.set_status_detail(f"Downloading Ch.{c} ({t} images)..."))
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_url = {}
                for idx, url in enumerate(img_urls):
                    ext = url.split('.')[-1]
                    if self.switch_uuid.get() == 1: file_name = f"{uuid.uuid4().hex}.{ext}"
                    else: file_name = f"{idx+1:03d}.{ext}"
                    full_path = os.path.join(chap_path, file_name)
                    future = executor.submit(self.api.download_image, url, full_path)
                    future_to_url[future] = (file_name, chap_num, idx+1, total_imgs, full_path)
                    
                for future in concurrent.futures.as_completed(future_to_url):
                    fname, c_num, idx, t_imgs, fpath = future_to_url[future]
                    try:
                        success = future.result()
                        if success:
                            self.after(0, lambda t=f"Ch.{c_num} | Img {idx}/{t_imgs}": self.set_status_detail(t))
                            self.after(0, lambda p=fpath: self.update_preview_image(p))
                    except Exception as exc:
                        self.after(0, lambda e=str(exc): self.log(f"Err: {e}"))
            self.after(0, lambda c=chap_num: self.log(f"Done Chap {c}"))
            
        self.is_downloading = False
        self.after(0, lambda: self.progress_bar.set(1.0))
        self.after(0, lambda: self.set_status_detail("Download Completed!"))
        self.after(0, lambda: self.log("All tasks finished."))
        self.after(0, lambda: self.btn_download.configure(state="normal", text="DOWNLOAD ALL", fg_color="green"))
        self.after(0, lambda: self.entry_search.configure(state="normal"))
        self.after(0, lambda: messagebox.showinfo("Success", f"Downloaded {manga_name} successfully!"))

if __name__ == "__main__":
    app = MangaApp()
    app.mainloop()