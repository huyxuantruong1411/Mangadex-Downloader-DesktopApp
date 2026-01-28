import re
import os
import requests
from PIL import Image
from io import BytesIO

def clean_filename(filename):
    return re.sub(r'[<>:"/\\|?*]', '', str(filename)).strip()

def create_folder(path):
    if not os.path.exists(path):
        os.makedirs(path)

def load_image_from_url(url, size=(50, 70)):
    """Tải ảnh từ URL và resize để hiển thị thumbnail"""
    try:
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        img_data = response.content
        image = Image.open(BytesIO(img_data))
        # Resize giữ tỉ lệ hoặc crop, ở đây ta resize cố định cho list view
        image.thumbnail(size, Image.Resampling.LANCZOS) 
        return image
    except Exception as e:
        return None