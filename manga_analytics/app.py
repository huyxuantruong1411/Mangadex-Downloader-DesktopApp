import os
import re
import matplotlib
# Thiết lập backend 'Agg' để vẽ hình không cần GUI (quan trọng khi chạy server)
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
import pymongo
from flask import Flask, render_template, request
from wordcloud import WordCloud
from collections import Counter
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize

# --- Tải dữ liệu NLTK (Chỉ chạy khi chưa có) ---
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt')
    nltk.download('stopwords')

app = Flask(__name__)

# --- CẤU HÌNH DB ---
CLIENT = pymongo.MongoClient("mongodb://localhost:27017/")
DB = CLIENT["manga_raw_data"]
IMG_FOLDER = 'static'
if not os.path.exists(IMG_FOLDER):
    os.makedirs(IMG_FOLDER)

# ==========================================
# PHẦN 1: CẤU HÌNH TỪ ĐIỂN & MAPPING
# ==========================================

# 1.1 Mapping cho Tag (Dữ liệu MangaDex)
SENSITIVE_MAPPING = {
    'Sexual Violence': ['Sexual Violence'],
    'Gore': ['Gore', 'Zombies'],
    'Violence': ['Crime', 'Mafia', 'Military', 'Post-Apocalyptic'],
    'Disturbing': ['Psychological', 'Horror', 'Tragedy', 'Survival', 'Thriller', 'Ghosts', 'Incest'],
    'Ecchi': ['Monster Girls', 'Loli', 'Shota'], 
    'Hentai': [], 
    'Self-Harm': [] 
}

# 1.2 Từ khóa Trigger cho NLP (Dữ liệu Review MAL)
TRIGGER_WORDS = {
    'kill', 'murder', 'death', 'suicide', 'genocide', 'massacre', 'blood', 'gore', 
    'beheaded', 'torture', 'execution', 'slaughter', 'brutal',
    'rape', 'sexual', 'assault', 'abuse', 'molest', 'incest', 'non-consensual', 
    'harassment', 'forced', 'violation', 'slave', 'ntr', 'cuckold',
    'depressing', 'trauma', 'ptsd', 'dark', 'disturbing', 'psychological', 
    'hopeless', 'despair', 'toxic', 'manipulation', 'gaslighting', 'scary', 'horror',
    'drugs', 'addiction', 'alcohol', 'crime', 'illegal'
}

# ==========================================
# PHẦN 2: CÁC HÀM XỬ LÝ DỮ LIỆU & VẼ BIỂU ĐỒ
# ==========================================

def get_data_frame():
    """Lấy dữ liệu MangaDex và gán nhãn demographic + sensitive"""
    stats_col = DB["mangadex_statistics"]
    manga_col = DB["mangadex_manga"]

    print("--- [Tags] Đang tải dữ liệu thống kê & metadata... ---")
    stats_docs = list(stats_col.find({}, {"mangaId": 1, "statistics.follows": 1}))
    popularity_map = {item['mangaId']: item.get('statistics', {}).get('follows', 0) for item in stats_docs}

    projection = {
        "id": 1, "attributes.tags": 1, 
        "attributes.publicationDemographic": 1, "attributes.contentRating": 1
    }
    manga_docs = list(manga_col.find({}, projection))

    processed_data = []
    for manga in manga_docs:
        manga_id = manga.get("id")
        follows = popularity_map.get(manga_id, 0)
        
        if follows == 0: continue # Bỏ qua truyện rác

        attrs = manga.get("attributes", {})
        demo = attrs.get("publicationDemographic") 
        content_rating = attrs.get("contentRating")

        tags = []
        raw_tags = attrs.get("tags", [])
        if raw_tags:
            for tag_obj in raw_tags:
                try:
                    tags.append(tag_obj['attributes']['name']['en'])
                except: continue

        # Logic gán nhãn
        sensitive_flags = set()
        if content_rating in ['pornographic', 'erotica']: sensitive_flags.add('Hentai')
        elif content_rating == 'suggestive': sensitive_flags.add('Ecchi')

        for category, keywords in SENSITIVE_MAPPING.items():
            for tag in tags:
                if tag in keywords:
                    sensitive_flags.add(category)

        is_safe = len(sensitive_flags) == 0
        if is_safe: sensitive_flags.add('Safe')

        processed_data.append({
            "id": manga_id, "follows": follows,
            "demographic": demo if demo else "Unknown",
            "tags": tags,
            "sensitive_categories": list(sensitive_flags),
            "is_safe": is_safe
        })

    return pd.DataFrame(processed_data)

def draw_demographic_dist(df):
    """Vẽ biểu đồ Safe vs Unsafe theo Demographic (Màu đã Swap: Xanh/Đỏ)"""
    target_demos = ['shounen', 'seinen', 'shoujo', 'josei']
    df_demo = df[df['demographic'].isin(target_demos)].copy()

    df_demo['Risk_Type'] = df_demo['is_safe'].apply(lambda x: 'Safe Content' if x else 'Sensitive Elements')
    grouped = df_demo.groupby(['demographic', 'Risk_Type'])['follows'].sum().unstack(fill_value=0)
    grouped_pct = grouped.div(grouped.sum(axis=1), axis=0) * 100

    plt.figure(figsize=(10, 6))
    # Màu: Safe (Xanh lá), Risk (Đỏ)
    ax = grouped_pct.plot(kind='bar', stacked=True, color=['#2ecc71', '#e74c3c'], alpha=0.9, rot=0)
    
    plt.title('Tỉ lệ nội dung Nhạy Cảm theo Demographic\n(Dựa trên lượng Follows)', fontsize=14)
    plt.ylabel('Tỉ lệ phần trăm (%)')
    plt.legend(bbox_to_anchor=(1.0, 1), loc='upper left', title="Phân loại")
    
    for c in ax.containers:
        labels = [f'{v.get_height():.1f}%' if v.get_height() > 5 else '' for v in c]
        ax.bar_label(c, labels=labels, label_type='center', color='white', weight='bold')

    plt.tight_layout()
    plt.savefig(f'{IMG_FOLDER}/demo_risk.png')
    plt.close()

def generate_demographic_heatmaps(df):
    """Sinh ra 5 Heatmap rủi ro"""
    target_groups = ['All', 'shounen', 'seinen', 'shoujo', 'josei']
    sensitive_cols = ['Ecchi', 'Hentai', 'Violence', 'Gore', 'Sexual Violence', 'Disturbing']

    for group in target_groups:
        if group == 'All': df_subset = df.copy()
        else: df_subset = df[df['demographic'] == group].copy()
        
        if len(df_subset) < 5: continue

        all_tags = df_subset.explode('tags')
        exclude_tags = sensitive_cols + ['Safe'] + [t for list_t in SENSITIVE_MAPPING.values() for t in list_t]
        
        top_tags_series = all_tags[~all_tags['tags'].isin(exclude_tags)].groupby('tags')['follows'].sum().sort_values(ascending=False).head(15)
        top_tags = top_tags_series.index.tolist()

        matrix_data = []
        for tag in top_tags:
            tag_mangas = df_subset[df_subset['tags'].apply(lambda x: tag in x)]
            total = tag_mangas['follows'].sum()
            row = {'Tag': tag}
            for sens_col in sensitive_cols:
                risk_subset = tag_mangas[tag_mangas['sensitive_categories'].apply(lambda x: sens_col in x)]
                risk_follows = risk_subset['follows'].sum()
                pct = (risk_follows / total) * 100 if total > 0 else 0
                row[sens_col] = pct
            matrix_data.append(row)

        if matrix_data:
            df_heatmap = pd.DataFrame(matrix_data).set_index('Tag')
            plt.figure(figsize=(12, 10))
            sns.heatmap(df_heatmap, annot=True, fmt=".1f", cmap="Reds", 
                        linewidths=.5, vmin=0, vmax=60, 
                        cbar_kws={'label': 'Tỉ lệ rủi ro (%)'})
            plt.title(f"MA TRẬN RỦI RO: Nhóm {group.upper()}", fontsize=16, fontweight='bold')
            plt.tight_layout()
            plt.savefig(f'{IMG_FOLDER}/heatmap_{group.lower()}.png')
            plt.close()

# ==========================================
# PHẦN 3: CÁC HÀM XỬ LÝ NLP (REVIEW ANALYSIS)
# ==========================================

def clean_text(text):
    if not text: return ""
    text = text.lower()
    text = re.sub(r'[^a-z\s]', '', text)
    return text

def extract_keywords(reviews_list):
    full_text = " ".join([clean_text(r.get('review', '')) for r in reviews_list])
    tokens = word_tokenize(full_text)
    stop_words = set(stopwords.words('english'))
    stop_words.update({'story', 'character', 'art', 'manga', 'read', 'reading', 'good', 'bad', 'really', 'plot', 'chapters', 'time'})
    
    filtered_tokens = [w for w in tokens if w not in stop_words and len(w) > 2]
    
    triggers_found = []
    normal_words = []
    for word in filtered_tokens:
        if word in TRIGGER_WORDS or word + 'e' in TRIGGER_WORDS or word[:-1] in TRIGGER_WORDS:
            triggers_found.append(word)
        else:
            normal_words.append(word)
    return Counter(triggers_found), Counter(normal_words)

def generate_wordcloud(trigger_counter, normal_counter, manga_id):
    if not trigger_counter and not normal_counter: return None
    weighted_freq = dict(normal_counter)
    for word, count in trigger_counter.items():
        weighted_freq[word] = count * 15 # Tăng trọng số trigger để nổi bật
        
    def color_func(word, **kwargs):
        if word in TRIGGER_WORDS or word in [t for t in trigger_counter]:
            return "rgb(255, 0, 0)" # Đỏ
        return "rgb(50, 50, 50)" # Xám

    wc = WordCloud(width=800, height=400, background_color='white', color_func=color_func)
    wc.generate_from_frequencies(weighted_freq)
    filename = f'wordcloud_{manga_id}.png'
    wc.to_file(f'{IMG_FOLDER}/{filename}')
    return filename

# ==========================================
# PHẦN 4: ROUTES (ĐỊA CHỈ WEB)
# ==========================================

@app.route('/')
def index():
    """Trang chủ: Hiển thị Biểu đồ chung"""
    try:
        # 1. Vẽ biểu đồ thống kê Tag
        df = get_data_frame()
        if not df.empty:
            draw_demographic_dist(df)
            generate_demographic_heatmaps(df)
            unsafe_ratio = (df[~df['is_safe']]['follows'].sum() / df['follows'].sum()) * 100
        else:
            unsafe_ratio = 0
            
        return render_template('index.html', total=len(df), unsafe_ratio=unsafe_ratio)
    except Exception as e:
        return f"Lỗi Server: {str(e)}"

@app.route('/review-selector')
def review_selector():
    """Trang chọn truyện để phân tích Review (Hỗ trợ Search Text + UUID + MAL ID)"""
    mal_col = DB["mal_data"]
    
    query = request.args.get('q', '').strip()
    match_condition = {"reviews": {"$ne": None}}
    
    # --- LOGIC TÌM KIẾM ĐA DẠNG ---
    if query:
        # 1. Kiểm tra xem có phải UUID không? (Format: 8-4-4-4-12 hex)
        # Ví dụ: 801513ba-a712-498c-8f57-cae55b38cc92
        is_uuid = re.match(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$', query)
        
        if is_uuid:
            # Nếu là UUID, tìm trong collection MangaDex để lấy MAL ID
            mangadex_col = DB["mangadex_manga"]
            manga_doc = mangadex_col.find_one({"id": query}, {"attributes.links.mal": 1})
            
            # Lấy MAL ID từ links (nếu có)
            mal_id_str = manga_doc.get('attributes', {}).get('links', {}).get('mal') if manga_doc else None
            
            if mal_id_str and mal_id_str.isdigit():
                print(f"-> UUID Map found: {query} => MAL ID: {mal_id_str}")
                match_condition["manga_id"] = int(mal_id_str)
            else:
                # Tìm thấy UUID nhưng truyện đó không có link MAL, hoặc không tìm thấy UUID
                match_condition["manga_id"] = -1 # Force no result
        
        # 2. Kiểm tra xem có phải số nguyên (MAL ID trực tiếp) không?
        elif query.isdigit():
             match_condition["manga_id"] = int(query)
             
        # 3. Nếu không phải ID, tìm theo Tên (Text Search)
        else:
            match_condition["$or"] = [
                {"metadata.data.title": {"$regex": query, "$options": "i"}},
                {"metadata.data.title_english": {"$regex": query, "$options": "i"}},
                {"metadata.data.title_japanese": {"$regex": query, "$options": "i"}},
                {"metadata.data.title_synonyms": {"$regex": query, "$options": "i"}}
            ]

    pipeline = [
        {"$match": match_condition},
        {"$project": {
            "mal_id": "$manga_id",
            "title": "$metadata.data.title",
            "review_count": {"$size": {"$ifNull": ["$reviews", []]}},
            "image": "$metadata.data.images.jpg.image_url"
        }},
        {"$sort": {"review_count": -1}}, 
        {"$limit": 50} 
    ]
    
    mangas = list(mal_col.aggregate(pipeline))
    return render_template('home.html', mangas=mangas, search_query=query)

@app.route('/analyze/<int:manga_id>')
def analyze(manga_id):
    """Trang chi tiết phân tích 1 bộ truyện"""
    mal_col = DB["mal_data"]
    manga = mal_col.find_one({"manga_id": manga_id})
    if not manga: return "Không tìm thấy Manga ID này."
    
    reviews = manga.get('reviews', [])
    trigger_counts, normal_counts = extract_keywords(reviews)
    wc_filename = generate_wordcloud(trigger_counts, normal_counts, manga_id)
    top_triggers = trigger_counts.most_common(10)
    meta = manga.get('metadata', {}).get('data', {})
    
    return render_template('analyze.html', 
                           manga=meta, wc_image=wc_filename, 
                           triggers=top_triggers, total_reviews=len(reviews))

if __name__ == '__main__':
    print("Server đang chạy tại http://127.0.0.1:5000")
    app.run(debug=True)