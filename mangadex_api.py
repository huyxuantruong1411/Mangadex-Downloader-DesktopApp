import requests
import time
import logging
import uuid
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MangaDexAPI:
    BASE_URL = "https://api.mangadex.org"
    
    # [UPDATE] Thay đổi User-Agent thành Chrome thật để tránh bị chặn bot
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://mangadex.org/",
        "Origin": "https://mangadex.org",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive"
    }

    # Danh sách nội dung (bao gồm 18+)
    CONTENT_RATINGS = ["safe", "suggestive", "erotica", "pornographic"]

    def __init__(self):
        self.session = requests.Session()
        # [UPDATE] Tăng khả năng retry khi gặp lỗi mạng
        retries = Retry(
            total=5, 
            backoff_factor=1.5, 
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS"]
        )
        self.session.mount('https://', HTTPAdapter(max_retries=retries))

    def _request(self, endpoint, params=None):
        try:
            # [UPDATE] Thêm timeout dài hơn chút
            resp = self.session.get(
                f"{self.BASE_URL}{endpoint}", 
                params=params, 
                headers=self.HEADERS, 
                timeout=15
            )
            
            if resp.status_code == 429:
                retry_after = int(resp.headers.get('Retry-After', 5))
                logger.warning(f"Rate limited. Sleeping {retry_after}s...")
                time.sleep(retry_after)
                return self._request(endpoint, params)
            
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.ConnectionError as e:
            logger.error(f"Connection Error (ISP Block suspected?): {e}")
            return None
        except Exception as e:
            logger.error(f"API Error ({endpoint}): {e}")
            return None

    def search_manga_advanced(self, query):
        """Search trả về đầy đủ thông tin: Title, Author, Artist, Year, Cover URL, Alt Titles."""
        if self._is_uuid(query):
            params = {"ids[]": [query]}
        else:
            params = {
                "title": query, 
                "limit": 20, 
                "order[relevance]": "desc",
            }
        
        params["contentRating[]"] = self.CONTENT_RATINGS
        params["includes[]"] = ["author", "artist", "cover_art"]

        data = self._request("/manga", params)
        if not data or "data" not in data:
            return []

        manga_list = []
        manga_ids = []

        for item in data["data"]:
            attr = item["attributes"]
            m_id = item["id"]
            manga_ids.append(m_id)

            title = attr["title"].get("en") or list(attr["title"].values())[0] if attr["title"] else "No Title"
            
            # [MOI] Lay danh sach ten phu (Alt Titles)
            alt_titles = []
            if "altTitles" in attr:
                for alt_dict in attr["altTitles"]:
                    # alt_dict la cac dict nhu {"vi": "Ten TV"}, {"ja": "Ten Nhat"} -> lay values
                    alt_titles.extend(alt_dict.values())

            authors = [rel["attributes"]["name"] for rel in item["relationships"] if rel["type"] == "author" and "attributes" in rel]
            artists = [rel["attributes"]["name"] for rel in item["relationships"] if rel["type"] == "artist" and "attributes" in rel]
            
            cover_file = None
            for rel in item["relationships"]:
                if rel["type"] == "cover_art" and "attributes" in rel:
                    cover_file = rel["attributes"]["fileName"]
                    break
            
            cover_url = f"https://uploads.mangadex.org/covers/{m_id}/{cover_file}.256.jpg" if cover_file else None

            manga_list.append({
                "id": m_id,
                "title": title,
                "alt_titles": alt_titles, # [MOI] Them truong nay
                "year": attr.get("year") or "N/A",
                "author": ", ".join(authors) if authors else "Unknown",
                "artist": ", ".join(artists) if artists else "Unknown",
                "cover_url": cover_url,
                "status": attr.get("status"),
                "follows": 0,
                "rating": 0.0
            })

        if manga_ids:
            stats = self._get_statistics(manga_ids)
            for m in manga_list:
                s = stats.get(m["id"], {})
                m["follows"] = s.get("follows", 0)
                m["rating"] = s.get("rating", {}).get("bayesian", 0.0)

        return manga_list

    def _get_statistics(self, manga_ids):
        params = {"manga[]": manga_ids}
        data = self._request("/statistics/manga", params)
        if data and "statistics" in data:
            return data["statistics"]
        return {}

    def get_aggregate_chapters(self, manga_id, lang):
        all_chapters = []
        offset = 0
        limit = 500
        while True:
            params = {
                "limit": limit,
                "offset": offset,
                "translatedLanguage[]": [lang],
                "order[chapter]": "asc",
                "includeFutureUpdates": 0,
                "contentRating[]": self.CONTENT_RATINGS
            }
            
            data = self._request(f"/manga/{manga_id}/feed", params)
            if not data or "data" not in data:
                break
            
            for chap in data["data"]:
                attr = chap["attributes"]
                if attr.get("externalUrl") is not None:
                    continue

                all_chapters.append({
                    "id": chap["id"],
                    "chapter": attr.get("chapter", "Oneshot"),
                    "title": attr.get("title") or "",
                    "scan_group": "Unknown" 
                })
            
            if offset + limit >= data.get("total", 0):
                break
            offset += limit
        
        unique_chapters = {}
        for c in all_chapters:
            # Fix lỗi duplicate key nếu chapter là None
            chap_num = c["chapter"] if c["chapter"] is not None else "Oneshot"
            if chap_num not in unique_chapters:
                unique_chapters[chap_num] = c
        
        result = list(unique_chapters.values())
        
        def get_chap_num(x):
            try:
                return float(x["chapter"])
            except:
                return 999999.0
                
        result.sort(key=get_chap_num)
        return result

    def get_available_languages(self, manga_id):
        params = {
            "manga": manga_id, 
            "limit": 100,
            "contentRating[]": self.CONTENT_RATINGS
        }
        data = self._request("/chapter", params)
        langs = set()
        if data and "data" in data:
            for c in data["data"]:
                langs.add(c["attributes"]["translatedLanguage"])
        return list(langs)

    def get_chapter_images(self, chapter_id):
        data = self._request(f"/at-home/server/{chapter_id}")
        if not data: return []
        base = data["baseUrl"]
        hash_ = data["chapter"]["hash"]
        return [f"{base}/data/{hash_}/{f}" for f in data["chapter"]["data"]]

    def download_image(self, url, path):
        try:
            # [UPDATE] Thêm User-Agent cho request tải ảnh
            with self.session.get(url, stream=True, timeout=20, headers=self.HEADERS) as r:
                r.raise_for_status()
                with open(path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
            return True
        except:
            return False

    def _is_uuid(self, text):
        try:
            uuid.UUID(str(text))
            return True
        except:
            return False