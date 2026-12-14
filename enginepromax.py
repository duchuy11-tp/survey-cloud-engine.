# -*- coding: utf-8 -*-
import os
import sys
import json
import time
import random
import requests
import numpy as np

# =====================================================================
# 1. ĐỌC THAM SỐ TỪ GITHUB ACTIONS & TỰ ĐỘNG QUÉT THƯ MỤC CLIENTS/
# =====================================================================
INPUT_CONFIG = os.getenv("CLIENT_CONFIG", "client_sample.json").strip()
BATCH_SAMPLES = int(os.getenv("BATCH_SAMPLES", "30"))
MIN_DELAY = int(os.getenv("MIN_DELAY", "20"))
MAX_DELAY = int(os.getenv("MAX_DELAY", "60"))

# Tự động tìm trong folder clients/ trước, nếu không có mới tìm ở thư mục gốc
if os.path.exists(os.path.join("clients", INPUT_CONFIG)):
    CONFIG_FILE = os.path.join("clients", INPUT_CONFIG)
elif os.path.exists(INPUT_CONFIG):
    CONFIG_FILE = INPUT_CONFIG
else:
    print(f"[LỖI] Không tìm thấy file: {INPUT_CONFIG} (đã quét cả thư mục 'clients/' và thư mục gốc)")
    sys.exit(1)

with open(CONFIG_FILE, "r", encoding="utf-8") as f:
    config = json.load(f)

PAGE_HISTORY = config.get("page_history", None)

# Chuẩn hóa link Google Form sang đuôi /formResponse
RAW_URL = config.get("form_url", "").strip()
if "viewform" in RAW_URL:
    FORM_URL = RAW_URL.split("viewform")[0] + "formResponse"
elif not RAW_URL.endswith("formResponse"):
    FORM_URL = RAW_URL.rstrip("/") + "/formResponse"
else:
    FORM_URL = RAW_URL

CLIENT_NAME = config.get("client_name", "Khach_Hang")
DEMOGRAPHICS = config.get("demographics", {})
X_VARS = config.get("independent_vars", {})
M_VARS = config.get("mediator_vars", {})
Y_VARS = config.get("dependent_var", {})
ITEM_LABELS = config.get("item_labels", {})
SHARED_BASE_SD = float(config.get("shared_base_sd", 0.25))

# Ánh xạ điểm số sang chữ hiển thị trên Form (Mặc định toàn cục, từng biến/từng câu có thể override)
LIKERT_LABELS = config.get("likert_labels", {
    "1": "1",
    "2": "2",
    "3": "3",
    "4": "4",
    "5": "5"
})

NUMERIC_KEYS = [int(k) for k in LIKERT_LABELS.keys() if str(k).isdigit()]
MIN_SCALE = min(NUMERIC_KEYS) if NUMERIC_KEYS else 1
MAX_SCALE = max(NUMERIC_KEYS) if NUMERIC_KEYS else 5
SCALE_SPAN = max(1, MAX_SCALE - MIN_SCALE)

MODEL_TYPE = "CẤU TRÚC SEM (TRUNG GIAN NỐI TIẾP)" if M_VARS else "HỒI QUY ĐA BIẾN (1 TẦNG)"

print("=" * 65)
print(f"HỆ THỐNG ENGINE SINH SỐ LIỆU KHẢO SÁT TỰ ĐỘNG")
print(f"Khách hàng       : {CLIENT_NAME}")
print(f"Loại mô hình     : {MODEL_TYPE} | Thang mặc định: {MIN_SCALE}-{MAX_SCALE} điểm")
print(f"Số mẫu đợt này   : {BATCH_SAMPLES} mẫu | Giãn cách: {MIN_DELAY}s - {MAX_DELAY}s")
print(f"Biến nhân khẩu   : {len(DEMOGRAPHICS)} câu")
print(f"Cấu trúc biến    : X={len(X_VARS)} | M(Trung gian)={len(M_VARS)} | Y={len(Y_VARS)}")
print("=" * 65)

# =====================================================================
# 2. HÀM SINH NHÂN KHẨU HỌC THEO TỶ LỆ THỰC TẾ + RÀNG BUỘC LOGIC CHÉO
# =====================================================================
def generate_demographics_payload():
    demo_payload = {}
    for entry_id, rules in DEMOGRAPHICS.items():
        options = rules.get("options", [])
        weights = rules.get("weights", [])
        is_checkbox = rules.get("is_checkbox", False)

        if not options:
            continue

        # Nếu là câu hỏi chọn nhiều đáp án (Checkbox)
        if is_checkbox:
            max_sel = rules.get("max_select", 3)
            k = random.randint(1, min(max_sel, len(options)))
            if weights and len(weights) == len(options):
                p = np.array(weights, dtype=float) / np.sum(weights)
                chosen = list(np.random.choice(options, size=k, replace=False, p=p))
            else:
                chosen = random.sample(options, k)
            demo_payload[entry_id] = chosen
        # Nếu là câu hỏi chọn 1 đáp án (Radio / Dropdown)
        else:
            if weights and len(weights) == len(options):
                chosen = random.choices(options, weights=weights, k=1)[0]
            else:
                chosen = random.choice(options)
            demo_payload[entry_id] = chosen

    # --- RÀNG BUỘC LOGIC CHÉO NHÂN KHẨU HỌC (Tự động chạy khi có các entry tương ứng) ---
    # 1. Tuổi <-> Nghề nghiệp (Từ 25 tuổi trở lên không gán Học sinh/Sinh viên)
    if demo_payload.get("entry.464820334") in ["Từ 25 đến dưới 30 tuổi", "Từ 30 đến dưới 35 tuổi"]:
        if demo_payload.get("entry.940414618") == "Học sinh/ Sinh viên":
            demo_payload["entry.940414618"] = random.choices(
                [
                    "Nhân viên văn phòng / Nhân viên doanh nghiệp",
                    "Người làm việc tự do",
                    "Chủ doanh nghiệp / Tự kinh doanh"
                ],
                weights=[68, 18, 14], k=1
            )[0]

    # 2. Nghề nghiệp <-> Thu nhập (entry.940414618 -> entry.2081337309)
    if "entry.940414618" in demo_payload and "entry.2081337309" in demo_payload:
        job = demo_payload["entry.940414618"]
        if job == "Đang tìm việc / Chưa có việc làm":
            demo_payload["entry.2081337309"] = random.choices(
                [
                    "Không có thu nhập hoặc trợ cấp sinh hoạt cá nhân.",
                    "Dưới 3.000.000 VNĐ"
                ],
                weights=[60, 40], k=1
            )[0]
        elif job == "Học sinh/ Sinh viên":
            demo_payload["entry.2081337309"] = random.choices(
                [
                    "Không có thu nhập hoặc trợ cấp sinh hoạt cá nhân.",
                    "Dưới 3.000.000 VNĐ",
                    "Từ 3.000.000 đến dưới 5.000.000 VNĐ",
                    "Từ 5.000.000 đến dưới 10.000.000 VNĐ"
                ],
                weights=[24, 42, 26, 8], k=1
            )[0]
        elif job == "Người làm việc tự do":
            demo_payload["entry.2081337309"] = random.choices(
                [
                    "Dưới 3.000.000 VNĐ",
                    "Từ 3.000.000 đến dưới 5.000.000 VNĐ",
                    "Từ 5.000.000 đến dưới 10.000.000 VNĐ",
                    "Từ 10.000.000 VNĐ trở lên"
                ],
                weights=[15, 30, 38, 17], k=1
            )[0]
        elif job in ["Nhân viên văn phòng / Nhân viên doanh nghiệp", "Chủ doanh nghiệp / Tự kinh doanh"]:
            demo_payload["entry.2081337309"] = random.choices(
                [
                    "Từ 3.000.000 đến dưới 5.000.000 VNĐ",
                    "Từ 5.000.000 đến dưới 10.000.000 VNĐ",
                    "Từ 10.000.000 VNĐ trở lên"
                ],
                weights=[12, 56, 32], k=1
            )[0]

    # 3. Thu nhập <-> Chi tiêu mỹ phẩm hàng tháng (entry.2081337309 -> entry.1098883816)
    if "entry.2081337309" in demo_payload and "entry.1098883816" in demo_payload:
        inc = demo_payload["entry.2081337309"]
        if inc in ["Không có thu nhập hoặc trợ cấp sinh hoạt cá nhân.", "Dưới 3.000.000 VNĐ"]:
            demo_payload["entry.1098883816"] = random.choices(
                [
                    "Tôi không chi tiền mua mỹ phẩm.",
                    "Dưới 200.000 VNĐ",
                    "Từ 200.000 đến dưới 500.000 VNĐ"
                ],
                weights=[10, 48, 42], k=1
            )[0]
        elif inc == "Từ 3.000.000 đến dưới 5.000.000 VNĐ":
            demo_payload["entry.1098883816"] = random.choices(
                [
                    "Dưới 200.000 VNĐ",
                    "Từ 200.000 đến dưới 500.000 VNĐ",
                    "Từ 500.000 đến dưới 1.000.000 VNĐ"
                ],
                weights=[25, 52, 23], k=1
            )[0]

    # 4. Mức độ nhận biết <-> Tần suất đọc review & Số lần mua
    if "entry.1767705670" in demo_payload:
        aware = demo_payload["entry.1767705670"]
        if aware == "Chưa từng nghe đến mỹ phẩm xanh.":
            if "entry.1020744105" in demo_payload:
                demo_payload["entry.1020744105"] = random.choices(["Không bao giờ", "Hiếm khi"], weights=[75, 25], k=1)[0]
            if "entry.1667815969" in demo_payload:
                demo_payload["entry.1667815969"] = "Chưa từng mua"
        elif aware == "Đã từng nghe đến mỹ phẩm xanh nhưng chưa tìm hiểu nhiều.":
            if "entry.1667815969" in demo_payload:
                demo_payload["entry.1667815969"] = random.choices(
                    ["Chưa từng mua", "Đã từng mua, nhưng không mua trong 12 tháng qua", "1-3 lần"],
                    weights=[32, 23, 45], k=1
                )[0]

    return demo_payload

# =====================================================================
# 3. ĐỘNG CƠ TOÁN HỌC LIKERT ĐA TẦNG (ĐA THANG ĐO, ĐA NHÃN, ĐẢO MÃ & SEM)
# =====================================================================
SCALE_RATIO = SCALE_SPAN / 4.0

def scale_mean(base_mean_5):
    return MIN_SCALE + (base_mean_5 - 1.0) * SCALE_RATIO

AUTO_PROFILES = [
    {"mean": scale_mean(3.95), "beta_m": 0.32, "beta_y": 0.26, "sd": round(0.48 * np.sqrt(SCALE_RATIO), 3)},
    {"mean": scale_mean(3.72), "beta_m": 0.30, "beta_y": 0.24, "sd": round(0.50 * np.sqrt(SCALE_RATIO), 3)},
    {"mean": scale_mean(3.55), "beta_m": 0.27, "beta_y": 0.21, "sd": round(0.52 * np.sqrt(SCALE_RATIO), 3)},
    {"mean": scale_mean(3.82), "beta_m": 0.25, "beta_y": 0.22, "sd": round(0.50 * np.sqrt(SCALE_RATIO), 3)},
    {"mean": scale_mean(3.40), "beta_m": 0.22, "beta_y": 0.19, "sd": round(0.54 * np.sqrt(SCALE_RATIO), 3)},
    {"mean": scale_mean(3.65), "beta_m": 0.26, "beta_y": 0.23, "sd": round(0.50 * np.sqrt(SCALE_RATIO), 3)},
    {"mean": scale_mean(3.90), "beta_m": 0.31, "beta_y": 0.25, "sd": round(0.48 * np.sqrt(SCALE_RATIO), 3)}
]

def extract_var_info(var_data, idx=0, role="x"):
    default_res_sd = 0.85 if role == "x" else (0.56 if role == "m" else 0.48)
    if role == "y":
        default_prof = {"mean": scale_mean(3.80), "beta_m": 0.0, "beta_y": 1.0, "sd": round(0.46 * np.sqrt(SCALE_RATIO), 3)}
    elif role == "m":
        default_prof = {"mean": scale_mean(3.65), "beta_m": 0.0, "beta_y": 0.35, "sd": round(0.46 * np.sqrt(SCALE_RATIO), 3)}
    else:
        default_prof = AUTO_PROFILES[idx % len(AUTO_PROFILES)]

    if isinstance(var_data, list):
        return var_data, default_prof["mean"], default_prof["beta_m"], default_prof["beta_y"], default_prof["sd"], MIN_SCALE, MAX_SCALE, set(), None, None, default_res_sd
    elif isinstance(var_data, dict):
        entries = var_data.get("entries", [])
        v_min = int(var_data.get("min_scale", MIN_SCALE))
        v_max = int(var_data.get("max_scale", MAX_SCALE))
        mean = float(var_data.get("mean", default_prof["mean"]))
        beta_fallback = float(var_data.get("beta", default_prof["beta_y"]))
        beta_m = float(var_data.get("beta_m", default_prof["beta_m"]))
        beta_y = float(var_data.get("beta_y", beta_fallback))
        sd = float(var_data.get("sd", default_prof["sd"]))
        rev_entries = set(var_data.get("reverse_entries", []))
        parents = var_data.get("parents", None)
        var_labels = var_data.get("labels", None)
        residual_sd = float(var_data.get("residual_sd", default_res_sd))
        return entries, mean, beta_m, beta_y, sd, v_min, v_max, rev_entries, parents, var_labels, residual_sd
    return [], scale_mean(3.70), 0.25, 0.22, 0.48, MIN_SCALE, MAX_SCALE, set(), None, None, default_res_sd

ITEM_OFFSETS = {}
for role_key, group in [("x", X_VARS), ("m", M_VARS), ("y", Y_VARS)]:
    for g_idx, (_, g_val) in enumerate(group.items()):
        entries, _, _, _, _, v_min, v_max, _, _, _, _ = extract_var_info(g_val, g_idx, role=role_key)
        v_ratio = max(1, v_max - v_min) / 4.0
        for e_idx, entry_id in enumerate(entries):
            ITEM_OFFSETS[entry_id] = ((e_idx % 3) - 1) * 0.13 * np.sqrt(v_ratio)

def generate_likert_payload():
    likert_payload = {}
    roll = random.random()

    def map_label(score_int, entry_id=None, use_global_labels=True, var_labels=None):
        key = str(score_int)
        if entry_id and entry_id in ITEM_LABELS and key in ITEM_LABELS[entry_id]:
            return ITEM_LABELS[entry_id][key]
        if var_labels and key in var_labels:
            return var_labels[key]
        if use_global_labels:
            return LIKERT_LABELS.get(key, key)
        return key

    # --- TRƯỜNG HỢP 1: DỮ LIỆU RÁC - NGƯỜI ĐIỀN BỪA (1.5%) ---
    if roll < 0.015:
        for role_key, group in [("x", X_VARS), ("m", M_VARS), ("y", Y_VARS)]:
            for i, val in enumerate(group.values()):
                ents, _, _, _, _, v_min, v_max, _, _, var_labels, _ = extract_var_info(val, i, role=role_key)
                use_lbl = (v_min == MIN_SCALE and v_max == MAX_SCALE)
                for entry_id in ents:
                    likert_payload[entry_id] = map_label(random.randint(v_min, v_max), entry_id, use_lbl, var_labels)
        return likert_payload, "RÁC (Điền ngẫu nhiên)"

    # --- TRƯỜNG HỢP 2: DỮ LIỆU RÁC - NGƯỜI KHÓ TÍNH / TIÊU CỰC (1.5%) ---
    elif roll < 0.030:
        for role_key, group in [("x", X_VARS), ("m", M_VARS), ("y", Y_VARS)]:
            for i, val in enumerate(group.values()):
                ents, _, _, _, _, v_min, v_max, _, _, var_labels, _ = extract_var_info(val, i, role=role_key)
                v_span = max(1, v_max - v_min)
                low_center = v_min + 0.28 * v_span
                low_cap = max(v_min + 1, int(np.ceil((v_min + v_max) / 2.0)))
                use_lbl = (v_min == MIN_SCALE and v_max == MAX_SCALE)
                for entry_id in ents:
                    low_score = int(np.clip(np.round(np.random.normal(low_center, 0.65)), v_min, low_cap))
                    likert_payload[entry_id] = map_label(low_score, entry_id, use_lbl, var_labels)
        return likert_payload, "RÁC (Điểm thấp/Khó tính)"

    # --- TRƯỜNG HỢP 3: DỮ LIỆU CHUẨN MÔ HÌNH ĐA BIẾN / SEM NỐI TIẾP (97%) ---
    shared_base = np.random.normal(0, SHARED_BASE_SD)
    all_latents = {}
    effect_on_m = 0.0
    effect_on_y = 0.0
    num_x = max(1, len(X_VARS))
    scale_factor = 1.0 / np.sqrt(num_x / 3.0)

    def fill_var_entries(entries, target_mean, latent_val, noise_sd, v_min, v_max, rev_entries, var_labels):
        v_ratio = max(1, v_max - v_min) / 4.0
        l_boost = np.sqrt(v_ratio)
        use_lbl = (v_min == MIN_SCALE and v_max == MAX_SCALE)
        for entry_id in entries:
            item_offset = ITEM_OFFSETS.get(entry_id, 0.0)
            loading = random.uniform(0.68, 0.78) * l_boost
            noise = np.random.normal(0, noise_sd)
            raw_score = (target_mean + item_offset) + loading * latent_val + noise
            final_score = int(np.clip(np.round(raw_score), v_min, v_max))
            if entry_id in rev_entries:
                final_score = v_min + v_max - final_score
            likert_payload[entry_id] = map_label(final_score, entry_id, use_lbl, var_labels)

    # 3.1. Sinh nhân tố tiềm ẩn và điểm cho các biến độc lập X
    for idx, (x_code, x_val) in enumerate(X_VARS.items()):
        entries, target_mean, beta_m, beta_y, noise_sd, v_min, v_max, rev_entries, _, var_labels, res_sd = extract_var_info(x_val, idx, role="x")
        lat_x = 0.35 * shared_base + np.random.normal(0, res_sd)
        all_latents[x_code] = lat_x
        effect_on_m += beta_m * scale_factor * lat_x
        effect_on_y += beta_y * scale_factor * lat_x
        fill_var_entries(entries, target_mean, lat_x, noise_sd, v_min, v_max, rev_entries, var_labels)

    # 3.2. Sinh điểm cho biến trung gian M (Hỗ trợ cả song song lẫn nối tiếp M1 -> M2 qua "parents")
    num_m = max(1, len(M_VARS))
    m_scale = 1.0 / np.sqrt(num_m)
    for idx, (m_code, m_val) in enumerate(M_VARS.items()):
        entries, target_mean, _, beta_m_to_y, noise_sd, v_min, v_max, rev_entries, parents, var_labels, res_sd = extract_var_info(m_val, idx, role="m")
        if parents:
            parent_eff = sum(float(w) * all_latents.get(p_code, 0.0) for p_code, w in parents.items())
            lat_m = parent_eff + np.random.normal(0, res_sd)
        else:
            lat_m = effect_on_m + np.random.normal(0, res_sd)
            effect_on_y += beta_m_to_y * m_scale * lat_m
        all_latents[m_code] = lat_m
        fill_var_entries(entries, target_mean, lat_m, noise_sd, v_min, v_max, rev_entries, var_labels)

    # 3.3. Sinh điểm cho các biến phụ thuộc Y (Hỗ trợ "parents" riêng cho từng Y)
    shared_y = effect_on_y + np.random.normal(0, 0.48)
    for idx, (y_code, y_val) in enumerate(Y_VARS.items()):
        entries, target_mean, _, _, noise_sd, v_min, v_max, rev_entries, parents, var_labels, res_sd = extract_var_info(y_val, idx, role="y")
        if parents:
            parent_eff = sum(float(w) * all_latents.get(p_code, 0.0) for p_code, w in parents.items())
            lat_y = parent_eff + np.random.normal(0, res_sd)
        else:
            lat_y = shared_y
        fill_var_entries(entries, target_mean, lat_y, noise_sd, v_min, v_max, rev_entries, var_labels)

    return likert_payload, "CHUẨN"

# =====================================================================
# 4. VÒNG LẶP GỬI FORM & GHI LOG TRỰC TIẾP
# =====================================================================
USER_AGENTS = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.6312.99 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
]

session = requests.Session()
success_count = 0
fail_count = 0

for i in range(1, BATCH_SAMPLES + 1):
    # Gộp phần Nhân khẩu học + Phần câu hỏi Likert
    full_payload = {}
    full_payload.update(generate_demographics_payload())
    likert_data, sample_type = generate_likert_payload()
    full_payload.update(likert_data)

    # Bắt buộc kèm fvv="1" và pageHistory để Google Forms ghi nhận đầy đủ các trang
    full_payload["fvv"] = "1"
    if PAGE_HISTORY is not None:
        full_payload["pageHistory"] = str(PAGE_HISTORY)

    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Content-Type": "application/x-www-form-urlencoded"
    }

    now_str = time.strftime("%H:%M:%S")
    try:
        res = session.post(FORM_URL, data=full_payload, headers=headers, timeout=15)
        if res.status_code == 200:
            success_count += 1
            print(f"[{i}/{BATCH_SAMPLES}] {now_str} | Gửi thành công | Loại mẫu: {sample_type}")
        else:
            fail_count += 1
            print(f"[{i}/{BATCH_SAMPLES}] {now_str} | Lỗi HTTP {res.status_code} (Kiểm tra lại mã entry hoặc câu bắt buộc)")
    except requests.RequestException as e:
        fail_count += 1
        print(f"[{i}/{BATCH_SAMPLES}] {now_str} | Lỗi mạng: {e}")

    if i < BATCH_SAMPLES:
        sleep_sec = random.uniform(MIN_DELAY, MAX_DELAY)
        time.sleep(sleep_sec)

print("=" * 65)
print(f"HOÀN TẤT ĐỢT CHẠY: Thành công {success_count}/{BATCH_SAMPLES} | Lỗi: {fail_count}")
print("=" * 65)
