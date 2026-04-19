import requests
import re
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class HentaiFoxAPI:
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://hentaifox.com/",
        "Accept-Language": "en-US,en;q=0.9"
    }

    def __init__(self):
        self.session = requests.Session()

    def get_gallery_info(self, gallery_id):
        """Lấy thông tin Title, Cover và Tổng số trang từ trang 1 của Gallery"""
        url = f"https://hentaifox.com/g/{gallery_id}/1/"
        try:
            resp = self.session.get(url, headers=self.HEADERS, timeout=15)
            if resp.status_code == 404 or "404 - Not Found" in resp.text:
                return None
            
            html = resp.text
            
            # 1. Trích xuất Title (Loại bỏ chữ " - Page 1 - HentaiFox")
            title_match = re.search(r'<title>(.*?)\s*-\s*Page 1', html)
            title = title_match.group(1).strip() if title_match else f"HF_Gallery_{gallery_id}"
            
            # 2. Trích xuất tổng số trang (Total Pages)
            pages_match = re.search(r'<input type="hidden" name="pages" id="pages" value="(\d+)"', html)
            total_pages = int(pages_match.group(1)) if pages_match else 0
            
            # 3. Trích xuất Cover (Ảnh của trang 1)
            img_match = re.search(r'<img id="gimg"([^>]+)data-src="([^"]+)"', html)
            cover_url = img_match.group(2) if img_match else None
            
            return {
                "id": gallery_id,
                "title": title,
                "total_pages": total_pages,
                "cover_url": cover_url
            }
        except Exception as e:
            logger.error(f"HentaiFox Fetch Error: {e}")
            return None

    def get_image_url_for_page(self, gallery_id, page):
        """Lấy direct URL của ảnh trên một trang cụ thể"""
        url = f"https://hentaifox.com/g/{gallery_id}/{page}/"
        try:
            resp = self.session.get(url, headers=self.HEADERS, timeout=15)
            if resp.status_code == 404 or "404 - Not Found" in resp.text:
                return None # Trả về None nếu gặp lỗi 404
            
            img_match = re.search(r'<img id="gimg"([^>]+)data-src="([^"]+)"', resp.text)
            return img_match.group(2) if img_match else None
        except:
            return None

    def download_image(self, url, path):
        try:
            with self.session.get(url, stream=True, timeout=20, headers=self.HEADERS) as r:
                r.raise_for_status()
                with open(path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
            return True
        except:
            return False