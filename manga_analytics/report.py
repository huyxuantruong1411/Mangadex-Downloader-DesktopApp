import pymongo
import pandas as pd

# 1. Cấu hình kết nối
client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client["manga_raw_data"]

# 2. Hàm lấy dữ liệu thống kê (Lấy Follows để làm trọng số phổ biến)
def get_popularity_stats():
    print("Đang tải statistics...")
    stats_col = db["mangadex_statistics"]
    # Chỉ lấy những field cần thiết để tối ưu bộ nhớ
    projection = {
        "mangaId": 1,
        "statistics.follows": 1
    }
    data = list(stats_col.find({}, projection))
    
    # Chuyển về dạng Dictionary {mangaId: follows_count} cho nhanh
    # Nếu không có follows thì mặc định là 0
    return {item['mangaId']: item.get('statistics', {}).get('follows', 0) for item in data}

# 3. Hàm lấy thông tin truyện (Năm xuất bản và Tags)
def get_manga_metadata():
    print("Đang tải manga metadata...")
    manga_col = db["mangadex_manga"]
    projection = {
        "id": 1, # UUID của manga
        "attributes.year": 1,
        "attributes.tags": 1
    }
    return list(manga_col.find({}, projection))

# --- THỰC THI CHÍNH ---

# Bước 1: Tải dữ liệu
popularity_map = get_popularity_stats()
manga_list = get_manga_metadata()

print(f"Đã tải {len(manga_list)} bộ truyện. Đang xử lý...")

# Bước 2: Xử lý dữ liệu sang DataFrame để tính toán
processed_data = []

for manga in manga_list:
    manga_id = manga.get("id")
    attrs = manga.get("attributes", {})
    
    # Lấy số lượt follows (độ phổ biến), nếu không khớp ID thì là 0
    follows = popularity_map.get(manga_id, 0)
    
    # Chỉ xét những bộ có độ quan tâm nhất định (ví dụ > 0 follows) 
    # để tránh làm loãng số liệu bởi rác
    if follows == 0:
        continue

    # Lấy năm (xử lý trường hợp None)
    year = attrs.get("year")
    
    # Lấy danh sách tên tags (tiếng Anh)
    # Cấu trúc: tags -> [ { attributes: { name: { en: "Tag Name" } } } ]
    tags = []
    raw_tags = attrs.get("tags", [])
    if raw_tags:
        for tag_obj in raw_tags:
            try:
                tag_name = tag_obj['attributes']['name']['en']
                tags.append(tag_name)
            except (KeyError, TypeError):
                continue
                
    processed_data.append({
        "id": manga_id,
        "follows": follows, # Đây chính là TRỌNG SỐ (Weight)
        "year": year,
        "tags": tags
    })

# Tạo DataFrame
df = pd.DataFrame(processed_data)

# --- TRẢ LỜI CÂU HỎI ---

print("\n" + "="*50)
print("KẾT QUẢ PHÂN TÍCH")
print("="*50)

# Tổng trọng số (Tổng lượng follows toàn hệ thống trong dataset này)
total_popularity = df['follows'].sum()

# === CÂU 1: Tỉ lệ chọn phải bộ truyện sau năm 2010 ===
# Lọc các bộ có năm > 2010
df_post_2010 = df[ (df['year'].notnull()) & (df['year'] > 2010) ]
popularity_post_2010 = df_post_2010['follows'].sum()

ratio_2010 = (popularity_post_2010 / total_popularity) * 100

print(f"\n1. TỈ LỆ CHỌN TRÚNG TRUYỆN SAU NĂM 2010:")
print(f"   => {ratio_2010:.2f}%")
print(f"   (Dựa trên {popularity_post_2010:,} lượt follows của truyện > 2010 trên tổng {total_popularity:,} lượt)")

# === CÂU 2: Phân phối xác suất các Tag (Top tags) ===
# Chúng ta cần 'explode' cột tags ra để mỗi dòng là 1 tag kèm theo số follow của truyện gốc
df_exploded = df.explode('tags')

# Gom nhóm theo tag và tính tổng follow cho từng tag
tag_stats = df_exploded.groupby('tags')['follows'].sum().reset_index()

# Tính phần trăm: (Tổng follow của tag X / Tổng follow toàn hệ thống) * 100
# Lưu ý: Tổng % có thể > 100% vì 1 truyện có nhiều tag
tag_stats['probability'] = (tag_stats['follows'] / total_popularity) * 100

# Sắp xếp từ cao xuống thấp
tag_stats_sorted = tag_stats.sort_values(by='probability', ascending=False)

print(f"\n2. XÁC SUẤT GẶP CÁC TAG (Top 20):")
print(f"{'Tag Name':<30} | {'Probability':<15}")
print("-" * 50)

for index, row in tag_stats_sorted.head(20).iterrows():
    print(f"{row['tags']:<30} | {row['probability']:.2f}%")

# Kiểm tra tag cụ thể bạn hỏi
target_tags = ["Sexual Violence", "Gore"]
print(f"\n--- Kiểm tra Tag cụ thể ---")
for tag in target_tags:
    result = tag_stats_sorted[tag_stats_sorted['tags'] == tag]
    if not result.empty:
        prob = result.iloc[0]['probability']
        print(f"Tag '{tag}': {prob:.2f}% khả năng gặp phải.")
    else:
        print(f"Tag '{tag}': 0.00% (Không tìm thấy trong dữ liệu)")