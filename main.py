import os
import sys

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
import uuid
from PIL import Image
from mangadex_api import MangaDexAPI
from utils import clean_filename, create_folder, load_image_from_url

# --- CẤU HÌNH GIAO DIỆN ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

COLOR_CARD_BG = ("#EBEBEB", "#212121")
COLOR_HEADER_BG = ("#CCCCCC", "#1A1A1A")
COLOR_ACCENT = "#1f6aa5"

class MangaRow(ctk.CTkFrame):
    """Giao diện thẻ hiển thị một bộ truyện trong danh sách kết quả."""
    # [MOI] Them tham so search_query de check alt title
    def __init__(self, master, manga_data, on_click_callback, search_query="", **kwargs):
        super().__init__(master, fg_color=COLOR_CARD_BG, corner_radius=8, border_width=1, border_color=("#AAA", "#333"), **kwargs)
        self.manga_data = manga_data
        self.on_click = on_click_callback
        
        self.grid_columnconfigure(1, weight=1) 

        # 1. Ảnh bìa
        self.img_label = ctk.CTkLabel(self, text="", width=60, height=85, fg_color=("#DDD", "#111"), corner_radius=5)
        self.img_label.grid(row=0, column=0, rowspan=2, padx=10, pady=10)

        # 2. Thông tin chính
        title_text = f"{manga_data['title']}"
        
        # [MOI] Logic hien thi Alt Title
        # Neu tu khoa tim kiem khong nam trong Title chinh, tim trong Alt Title
        if search_query and search_query.lower() not in title_text.lower():
            matched_alt = None
            for alt in manga_data.get('alt_titles', []):
                if search_query.lower() in alt.lower():
                    matched_alt = alt
                    break
            
            if matched_alt:
                # Cat ngan neu qua dai
                if len(matched_alt) > 50: matched_alt = matched_alt[:47] + "..."
                title_text += f"\n(AKA: {matched_alt})"

        self.title_lbl = ctk.CTkLabel(self, text=title_text, font=("Roboto", 15, "bold"), anchor="w", wraplength=400, justify="left")
        self.title_lbl.grid(row=0, column=1, sticky="sw", padx=(0, 10), pady=(10, 0))

        meta_text = f"👤 {manga_data['author']}\n🎨 {manga_data['artist']}"
        self.meta_lbl = ctk.CTkLabel(self, text=meta_text, font=("Roboto", 12), text_color=("gray40", "gray70"), anchor="nw", justify="left")
        self.meta_lbl.grid(row=1, column=1, sticky="nw", padx=(0, 10), pady=(2, 10))

        # 3. Stats columns
        year_txt = str(manga_data['year']) if manga_data['year'] else "N/A"
        ctk.CTkLabel(self, text=year_txt, width=80, font=("Roboto", 13)).grid(row=0, column=2, rowspan=2, padx=5)

        rating_val = manga_data['rating']
        r_text = f"★ {rating_val:.1f}" if rating_val else "N/A"
        r_color = "#FFD700" if rating_val and rating_val >= 8 else ("#FF8C00" if rating_val and rating_val >= 6 else "gray")
        ctk.CTkLabel(self, text=r_text, width=80, font=("Roboto", 13, "bold"), text_color=r_color).grid(row=0, column=3, rowspan=2, padx=5)

        follows_txt = f"❤ {manga_data['follows']:,}" if manga_data['follows'] else "0"
        ctk.CTkLabel(self, text=follows_txt, width=100, font=("Roboto", 13)).grid(row=0, column=4, rowspan=2, padx=5)

        # 4. Button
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


class MangaApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("MangaDex Downloader Pro")
        self.geometry("1200x850") # Tăng chiều cao một chút
        
        self.api = MangaDexAPI()
        self.current_manga = None
        self.search_results = []
        self.is_downloading = False

        self._setup_ui()

    def _setup_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ================= LEFT SIDEBAR =================
        self.sidebar = ctk.CTkFrame(self, width=300, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(11, weight=1) # [UPDATE] Đẩy log xuống row 12 nên tăng weight ở đây hoặc giữ 10

        # 1. Header
        ctk.CTkLabel(self.sidebar, text="MANGADEX\nDOWNLOADER", font=("Impact", 24), text_color=COLOR_ACCENT).grid(row=0, column=0, padx=20, pady=(30, 20))

        # 2. Search
        self.entry_search = ctk.CTkEntry(self.sidebar, placeholder_text="Manga Name or UUID...", height=35)
        self.entry_search.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="ew")
        self.entry_search.bind("<Return>", lambda e: self.start_search())

        self.btn_search = ctk.CTkButton(self.sidebar, text="🔍 SEARCH", height=40, font=("Roboto", 13, "bold"), command=self.start_search)
        self.btn_search.grid(row=2, column=0, padx=20, pady=(0, 20), sticky="ew")

        # 3. Selected Info
        self.info_frame = ctk.CTkFrame(self.sidebar, fg_color=("#E0E0E0", "#2b2b2b"))
        self.info_frame.grid(row=3, column=0, padx=20, pady=10, sticky="ew")
        self.info_frame.grid_columnconfigure(0, weight=1) # Fix canh giua
        ctk.CTkLabel(self.info_frame, text="SELECTED MANGA", font=("Roboto", 10, "bold"), text_color="gray").pack(pady=(5,0))
        self.lbl_selected = ctk.CTkLabel(self.info_frame, text="None", font=("Roboto", 14, "bold"), wraplength=250)
        self.lbl_selected.pack(pady=5, padx=10)

        # 4. Options
        opt_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        opt_frame.grid(row=4, column=0, sticky="ew", padx=20)
        opt_frame.grid_columnconfigure(0, weight=1)
        opt_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(opt_frame, text="Language:", font=("Roboto", 12)).grid(row=0, column=0, sticky="w")
        self.opt_lang = ctk.CTkOptionMenu(opt_frame, values=["-"], command=self.update_chapters_ui, width=120)
        self.opt_lang.grid(row=0, column=1, sticky="e")

        self.lbl_chap_count = ctk.CTkLabel(self.sidebar, text="Available Chapters: 0", font=("Roboto", 12))
        self.lbl_chap_count.grid(row=5, column=0, padx=20, pady=(5, 10))

        # [MỚI] Nút Toggle UUID
        self.switch_uuid = ctk.CTkSwitch(self.sidebar, text="Use UUID Filenames", font=("Roboto", 12))
        self.switch_uuid.grid(row=6, column=0, padx=20, pady=(0, 10), sticky="ew")

        # 5. Download Button ([UPDATE] Đổi row từ 6 -> 7)
        self.btn_download = ctk.CTkButton(self.sidebar, text="DOWNLOAD ALL", height=45, fg_color="green", hover_color="darkgreen", font=("Roboto", 14, "bold"), state="disabled", command=self.start_download)
        self.btn_download.grid(row=7, column=0, padx=20, pady=(10, 20), sticky="ew")

        # 6. Live Preview / Status Area ([UPDATE] Đổi row từ 7 -> 8)
        self.status_frame = ctk.CTkFrame(self.sidebar, fg_color=("#E0E0E0", "#1e1e1e"), corner_radius=10)
        self.status_frame.grid(row=8, column=0, padx=20, pady=10, sticky="ew")
        self.status_frame.grid_columnconfigure(0, weight=1) # Fix canh giua
        
        ctk.CTkLabel(self.status_frame, text="LIVE PREVIEW / COVER", font=("Roboto", 10, "bold"), text_color="gray").pack(pady=(5,0))
        
        # Image Container
        self.lbl_preview = ctk.CTkLabel(self.status_frame, text="", width=150, height=210, fg_color="black", corner_radius=5)
        self.lbl_preview.pack(pady=10, padx=10)

        # Detailed Status Text
        self.lbl_status_detail = ctk.CTkLabel(self.status_frame, text="Waiting...", font=("Consolas", 11), text_color=COLOR_ACCENT, wraplength=240)
        self.lbl_status_detail.pack(pady=(0, 10))

        # 7. Logs & Progress ([UPDATE] Đổi row từ 11 -> 12, 12 -> 13)
        self.textbox_log = ctk.CTkTextbox(self.sidebar, height=100, font=("Consolas", 10))
        self.textbox_log.grid(row=12, column=0, padx=10, pady=(0, 5), sticky="nsew")
        
        self.progress_bar = ctk.CTkProgressBar(self.sidebar, height=12)
        self.progress_bar.grid(row=13, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.progress_bar.set(0)

        # ================= RIGHT CONTENT =================
        self.right_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.right_frame.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        self.right_frame.grid_rowconfigure(2, weight=1)
        self.right_frame.grid_columnconfigure(0, weight=1)

        # Top Bar & Header
        self.top_bar = ctk.CTkFrame(self.right_frame, fg_color="transparent")
        self.top_bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(self.top_bar, text="Search Results", font=("Roboto", 20, "bold")).pack(side="left")
        
        self.opt_sort = ctk.CTkOptionMenu(self.top_bar, width=150, values=["Relevance", "Rating", "Follows", "Year"], command=self.sort_results)
        self.opt_sort.pack(side="right")
        ctk.CTkLabel(self.top_bar, text="Sort by: ", font=("Roboto", 12)).pack(side="right", padx=5)

        # Table Header
        self.table_header = ctk.CTkFrame(self.right_frame, height=35, fg_color=COLOR_HEADER_BG, corner_radius=5)
        self.table_header.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        self.table_header.grid_columnconfigure(1, weight=1) 
        
        headers = [("Cover", 80, 0), ("Title / Info", 0, 1), ("Year", 80, 2), ("Rating", 80, 3), ("Follows", 100, 4), ("Action", 110, 5)]
        for text, width, col in headers:
            lbl = ctk.CTkLabel(self.table_header, text=text, font=("Roboto", 12, "bold"))
            if width > 0: lbl.configure(width=width)
            lbl.grid(row=0, column=col, padx=5, pady=5, sticky="ew" if width == 0 else "")

        # Results List
        self.scroll_results = ctk.CTkScrollableFrame(self.right_frame, label_text="", fg_color="transparent")
        self.scroll_results.grid(row=2, column=0, sticky="nsew")
        self.scroll_results.grid_columnconfigure(0, weight=1)

        self.log("System Ready.")

    # --- Logic Methods ---

    def log(self, msg):
        self.textbox_log.insert("end", ">> " + str(msg) + "\n")
        self.textbox_log.see("end")

    def set_status_detail(self, text):
        self.lbl_status_detail.configure(text=text)

    def update_preview_image(self, image_source):
        """
        Cập nhật ảnh Preview.
        image_source có thể là URL (str) hoặc File Path (str) hoặc PIL Image object.
        """
        try:
            if isinstance(image_source, str):
                if os.path.isfile(image_source): # Local file
                    pil_img = Image.open(image_source)
                else: # URL
                    pil_img = load_image_from_url(image_source, size=None)
            else:
                pil_img = image_source # Already PIL Image

            if pil_img:
                # Resize cho vừa khung preview (150x210)
                # Dùng aspect ratio
                pil_img.thumbnail((150, 210), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                self.lbl_preview.configure(image=ctk_img, text="")
        except Exception as e:
            print(f"Preview error: {e}")

    # --- Search & Sort ---
    def start_search(self):
        query = self.entry_search.get().strip()
        if not query: return
        self.log(f"Searching: {query}...")
        self.clear_results()
        self.btn_search.configure(state="disabled")
        threading.Thread(target=self._search_thread, args=(query,), daemon=True).start()

    def _search_thread(self, query):
        try:
            results = self.api.search_manga_advanced(query)
            self.search_results = results 
            # [MOI] Truyen query vao render de highlight
            self.after(0, lambda: self.render_results(results, query))
            self.after(0, lambda: self.log(f"Found {len(results)} manga."))
        except Exception as e:
            self.after(0, lambda: self.log(f"Error: {e}"))
        finally:
            self.after(0, lambda: self.btn_search.configure(state="normal"))

    def clear_results(self):
        for widget in self.scroll_results.winfo_children():
            widget.destroy()

    def render_results(self, manga_list, query=""):
        self.clear_results()
        if not manga_list:
            ctk.CTkLabel(self.scroll_results, text="No results found.", font=("Roboto", 16)).pack(pady=50)
            return
        for m in manga_list:
            # [MOI] Truyen query vao MangaRow
            MangaRow(self.scroll_results, m, self.on_manga_selected, search_query=query).pack(fill="x", pady=4, padx=5)

    def sort_results(self, choice):
        if not self.search_results: return
        sorted_list = self.search_results.copy()
        if choice == "Rating": sorted_list.sort(key=lambda x: x['rating'], reverse=True)
        elif choice == "Follows": sorted_list.sort(key=lambda x: x['follows'], reverse=True)
        elif choice == "Year": sorted_list.sort(key=lambda x: str(x['year']) if x['year'] else "0", reverse=True)
        
        # [MOI] Lay query hien tai tu o input
        current_query = self.entry_search.get().strip()
        self.render_results(sorted_list, current_query)

    def on_manga_selected(self, manga_data):
        self.current_manga = manga_data
        self.lbl_selected.configure(text=f"{manga_data['title']}")
        self.log(f"Selected: {manga_data['title']}")
        
        # Show Cover in Preview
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

    # --- DOWNLOAD LOGIC (MULTI-THREADED) ---
    def start_download(self):
        if not self.current_manga or not hasattr(self, 'chapters') or self.is_downloading: return
        self.is_downloading = True
        self.btn_download.configure(state="disabled", text="DOWNLOADING...", fg_color="gray")
        self.entry_search.configure(state="disabled")
        
        threading.Thread(target=self._download_process, daemon=True).start()

    def _download_process(self):
        manga_name = clean_filename(self.current_manga['title'])
        current_dir = os.path.dirname(os.path.abspath(__file__))
        save_dir = os.path.join(current_dir, "output", manga_name)
        create_folder(save_dir)

        total_chapters = len(self.chapters)
        self.after(0, lambda: self.log(f"Starting download: {manga_name}"))

        # Sử dụng ThreadPoolExecutor cho ảnh
        # Lưu ý: Chúng ta duyệt từng chapter tuần tự, nhưng tải ảnh trong chapter đó song song.
        # Lý do: Để dễ quản lý folder và tránh mở quá nhiều connection cùng lúc cho cả bộ truyện.
        max_workers = 3 # Số luồng tải ảnh tối đa
        
        for i, chap in enumerate(self.chapters):
            chap_num = chap['chapter']
            chap_dir_name = f"Chapter {chap_num}"
            chap_path = os.path.join(save_dir, chap_dir_name)
            
            # Update Progress Bar (Theo Chapter)
            progress_val = i / total_chapters
            self.after(0, lambda v=progress_val: self.progress_bar.set(v))

            # Check exist
            if os.path.exists(chap_path) and os.listdir(chap_path):
                self.after(0, lambda c=chap_num: self.log(f"Skipping Chap {c} (Existed)"))
                continue
            
            create_folder(chap_path)
            self.after(0, lambda c=chap_num: self.log(f"Fetching URLs Chap {c}..."))
            
            # Lấy link ảnh
            img_urls = self.api.get_chapter_images(chap['id'])
            total_imgs = len(img_urls)
            
            if total_imgs == 0:
                self.after(0, lambda c=chap_num: self.log(f"Warning: No images in Chap {c}"))
                continue

            self.after(0, lambda c=chap_num, t=total_imgs: self.set_status_detail(f"Downloading Ch.{c} ({t} images)..."))

            # --- PARALLEL DOWNLOAD IMAGES ---
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                # Map futures to urls
                future_to_url = {}
                for idx, url in enumerate(img_urls):
                    ext = url.split('.')[-1]
                    
                    # [MỚI] Logic đặt tên file
                    if self.switch_uuid.get() == 1:
                        # Dùng UUID
                        file_name = f"{uuid.uuid4().hex}.{ext}"
                    else:
                        # Dùng số thứ tự như cũ
                        file_name = f"{idx+1:03d}.{ext}"
                        
                    full_path = os.path.join(chap_path, file_name)
                    
                    # Submit task
                    future = executor.submit(self._download_single_image, url, full_path)
                    future_to_url[future] = (file_name, chap_num, idx+1, total_imgs, full_path)

                # Process results as they complete
                for future in concurrent.futures.as_completed(future_to_url):
                    fname, c_num, idx, t_imgs, fpath = future_to_url[future]
                    try:
                        success = future.result()
                        if success:
                            # Update UI Text chi tiết
                            status_txt = f"Ch.{c_num} | Img {idx}/{t_imgs}"
                            self.after(0, lambda t=status_txt: self.set_status_detail(t))
                            
                            # Update Preview (Hiển thị ảnh vừa tải xong)
                            # Để tránh lag, chỉ update nếu file tồn tại
                            self.after(0, lambda p=fpath: self.update_preview_image(p))
                    except Exception as exc:
                        self.after(0, lambda e=str(exc): self.log(f"Err: {e}"))
            
            self.after(0, lambda c=chap_num: self.log(f"Done Chap {c}"))

        # Finish
        self.is_downloading = False
        self.after(0, lambda: self.progress_bar.set(1.0))
        self.after(0, lambda: self.set_status_detail("Download Completed!"))
        self.after(0, lambda: self.log("All tasks finished."))
        self.after(0, lambda: self.btn_download.configure(state="normal", text="DOWNLOAD ALL", fg_color="green"))
        
        # ✅ FIX: mở lại ô search
        self.after(0, lambda: self.entry_search.configure(state="normal"))
        
        self.after(0, lambda: messagebox.showinfo(
            "Success", f"Downloaded {manga_name} successfully!"
        ))

    def _download_single_image(self, url, path):
        """Hàm worker để tải 1 ảnh"""
        return self.api.download_image(url, path)

if __name__ == "__main__":
    app = MangaApp()
    app.mainloop()