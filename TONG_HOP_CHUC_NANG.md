# TỔNG HỢP CÁC CHỨC NĂNG TRONG FILE `compare_two_song.py`

## 📋 TỔNG QUAN
File này thực hiện so sánh và đánh giá hai bản thu audio guitar bằng cách:
1. Phát hiện onset (thời điểm đánh nốt)
2. Căn chỉnh hai bản thu bằng DTW (Dynamic Time Warping)
3. Phân tích độ lệch thời gian, nốt thiếu/thừa, sai nhịp
4. Tính điểm và đưa ra gợi ý cải thiện

---

## 🔧 I. CHỨC NĂNG XỬ LÝ TẠP ÂM (Audio Denoising)

### 1. `pre_emphasis_filter()`
- **Mục đích**: Lọc pre-emphasis để tăng cường tần số cao và giảm tạp âm tần số thấp
- **Tham số**: 
  - `y`: Tín hiệu audio
  - `coef`: Hệ số pre-emphasis (0.95-0.99, mặc định 0.97)
- **Công dụng**: Cải thiện độ chính xác phát hiện onset

### 2. `bandpass_filter()`
- **Mục đích**: Lọc bandpass để chỉ giữ lại tần số guitar (80Hz - 8000Hz)
- **Tham số**:
  - `y`: Tín hiệu audio
  - `sr`: Sample rate
  - `low_freq`: Tần số thấp nhất (mặc định 80Hz)
  - `high_freq`: Tần số cao nhất (mặc định 8000Hz)
- **Công dụng**: Loại bỏ tạp âm ngoài dải tần guitar

### 3. `noise_gate()`
- **Mục đích**: Loại bỏ tạp âm nền khi không có tín hiệu
- **Tham số**:
  - `y`: Tín hiệu audio
  - `threshold_db`: Ngưỡng (dB, mặc định -40dB)
  - `attack_ms`: Thời gian mở gate (mặc định 1ms)
  - `release_ms`: Thời gian đóng gate (mặc định 50ms)
  - `sr`: Sample rate
- **Công dụng**: Chỉ cho phép tín hiệu vượt quá ngưỡng đi qua

### 4. `spectral_gating()`
- **Mục đích**: Loại bỏ tạp âm trong miền tần số
- **Tham số**:
  - `y`: Tín hiệu audio
  - `sr`: Sample rate
  - `noise_gate_db`: Ngưỡng năng lượng (dB, mặc định -50dB)
- **Công dụng**: Phát hiện và loại bỏ các thành phần tần số có năng lượng thấp

### 5. `median_filter_denoise()`
- **Mục đích**: Loại bỏ impulse noise (tiếng kêu đột ngột, click, pop)
- **Tham số**:
  - `y`: Tín hiệu audio
  - `kernel_size`: Kích thước kernel (mặc định 3)
- **Công dụng**: Lọc các nhiễu xung đột ngột

### 6. `denoise_audio()` ⭐
- **Mục đích**: Hàm tổng hợp để xử lý tạp âm với nhiều kỹ thuật
- **Tham số**: Nhiều flag để bật/tắt từng kỹ thuật lọc
- **Công dụng**: Áp dụng các bộ lọc theo thứ tự để tối ưu chất lượng audio

---

## 🎵 II. CHỨC NĂNG PHÁT HIỆN ONSET (Onset Detection)

### 7. `detect_onsets()` ⭐
- **Mục đích**: Phát hiện onset (thời điểm bắt đầu nốt) trong file audio
- **Tham số chính**:
  - `path`: Đường dẫn file audio
  - `sr`: Sample rate (None = giữ nguyên)
  - `delta`: Ngưỡng phát hiện onset (mặc định 0.07)
  - `trim_db`: Trim silence (mặc định 30dB)
  - `denoise`: Có xử lý tạp âm không (mặc định True)
  - Các flag cho từng kỹ thuật denoising
- **Trả về**: `OnsetResult` (times, frames, env, sr)
- **Công dụng**: Tìm thời điểm bạn đánh từng nốt trong bản nhạc

---

## 🔄 III. CHỨC NĂNG CĂN CHỈNH DTW (Dynamic Time Warping)

### 8. `dtw_align_onsets()`
- **Mục đích**: Classic DTW - căn chỉnh toàn bộ hai chuỗi onset time
- **Tham số**:
  - `ref_times`: Mảng thời gian onset của bản chuẩn
  - `perf_times`: Mảng thời gian onset của bản chơi
- **Trả về**: `(path, total_cost)` - đường đi DTW và tổng chi phí
- **Công dụng**: Căn chỉnh hai bản thu có độ dài tương đương

### 9. `dtw_align_onsets_subsequence()` ⭐
- **Mục đích**: Subsequence DTW - cho phép perf khớp vào một đoạn con của ref
- **Tham số**: Giống `dtw_align_onsets()`
- **Trả về**: `(path, total_cost)`
- **Công dụng**: Căn chỉnh khi bản chơi ngắn hơn bản chuẩn (chơi một đoạn)

---

## 📊 IV. CHỨC NĂNG PHÂN TÍCH VÀ ĐÁNH GIÁ

### 10. `analyze_notes()` ⭐⭐⭐
- **Mục đích**: So sánh vị trí nốt giữa bản chuẩn và bản chơi dựa trên DTW path
- **Tham số**:
  - `ref_times`: Thời gian onset của bản chuẩn
  - `perf_times`: Thời gian onset của bản chơi
  - `path`: Đường đi DTW
  - `match_window`: Cửa sổ dung sai thời gian (mặc định 0.08s = 80ms)
- **Phân tích**:
  - ✅ **Lệch thời gian (timing offsets)**: Độ lệch thời gian giữa các nốt tương ứng
  - ✅ **Thiếu nốt (missing notes)**: Nốt có trong bản chuẩn nhưng không có trong bản chơi
  - ✅ **Thừa nốt (extra notes)**: Nốt có trong bản chơi nhưng không có trong bản chuẩn
  - ✅ **Sai nhịp (wrong rhythm)**: So sánh tempo/IOI giữa hai bản
- **Trả về**: Dictionary chứa kết quả phân tích chi tiết

### 11. `calculate_score_and_suggestions()` ⭐⭐
- **Mục đích**: Tính điểm số và đưa ra gợi ý cải thiện
- **Tham số**: `report` - Dictionary từ `analyze_notes()`
- **Điểm số**:
  - **Độ chính xác nốt (Accuracy)**: 40 điểm
    - Dựa trên tỷ lệ khớp (match_rate)
    - Trừ điểm nếu có nhiều nốt thiếu/thừa
  - **Độ chính xác thời gian (Timing)**: 30 điểm
    - Dựa trên độ lệch thời gian trung bình (mean_offset_ms)
    - Trừ điểm nếu độ lệch chuẩn lớn (không ổn định)
  - **Nhịp độ (Rhythm)**: 30 điểm
    - Dựa trên tempo ratio và độ ổn định nhịp
    - Trừ điểm nếu nhịp không đều
- **Xếp loại**: Xuất sắc (≥90), Tốt (≥80), Khá (≥70), Trung bình (≥60), Cần cải thiện (<60)
- **Trả về**: Dictionary chứa điểm số, điểm từng hạng mục, gợi ý, và xếp loại

---

## 📄 V. CHỨC NĂNG HIỂN THỊ VÀ BÁO CÁO

### 12. `pretty_print_report()`
- **Mục đích**: In báo cáo so sánh hai bản thu một cách dễ đọc
- **Tham số**:
  - `report`: Dictionary kết quả phân tích
  - `top_k`: Số lượng nốt thiếu/thừa hiển thị (mặc định 10)
- **Hiển thị**:
  - Chế độ DTW (classic/subsequence)
  - Lệch thời gian (trung bình, độ lệch chuẩn, trung vị, tối đa)
  - So sánh nốt (khớp, thiếu, thừa, tỷ lệ khớp)
  - Sai nhịp (tempo ratio, độ ổn định, lệch nhịp)
  - Điểm số và đánh giá
  - Gợi ý cải thiện
  - Chi tiết nốt thiếu/thừa

---

## 🛠️ VI. CHỨC NĂNG TIỆN ÍCH (Utility Functions)

### 13. `get_audio_sample_rate()`
- **Mục đích**: Lấy sample rate gốc của file audio mà không load toàn bộ audio
- **Tham số**: `file_path` - Đường dẫn file audio
- **Trả về**: Sample rate (Hz) hoặc None nếu lỗi
- **Công dụng**: Kiểm tra sample rate nhanh để tự động căn chỉnh

### 14. `resolve_audio_path()`
- **Mục đích**: Tìm file audio, tự động tìm trong thư mục audio nếu file không tồn tại
- **Tham số**:
  - `file_path`: Đường dẫn file được chỉ định
  - `audio_dir`: Thư mục mặc định (mặc định: "audio")
- **Trả về**: Đường dẫn file đã được resolve
- **Công dụng**: Hỗ trợ tìm file tự động, linh hoạt với đường dẫn

---

## 🚀 VII. HÀM CHÍNH (Main Function)

### 15. `main()` ⭐⭐⭐
- **Mục đích**: Hàm chính - Entry point với giao diện dòng lệnh (CLI)
- **Quy trình xử lý**:
  1. Parse arguments từ command line
  2. Resolve đường dẫn file audio
  3. Kiểm tra và tự động căn chỉnh sample rate
  4. Phát hiện onset trong cả hai bản thu
  5. Tự động chọn hoặc sử dụng DTW mode (classic/subsequence)
  6. Căn chỉnh hai bản thu bằng DTW
  7. Phân tích so sánh
  8. Tính điểm và đánh giá
  9. In báo cáo ra console
  10. Xuất JSON output để API có thể parse

- **Tham số dòng lệnh chính**:
  - `--ref`: File audio bản chuẩn (required)
  - `--perf`: File audio bản chơi (required)
  - `--sr`: Sample rate (số hoặc "none" để tự động)
  - `--delta`: Ngưỡng phát hiện onset (mặc định 0.07)
  - `--match_window`: Cửa sổ dung sai thời gian (mặc định 0.08s)
  - `--subseq`: Sử dụng subsequence DTW
  - `--no-subseq`: Tắt subsequence DTW
  - `--trim-db`: Trim silence (mặc định 30dB)
  - Các flag cho denoising: `--no-denoise`, `--no-pre-emphasis`, `--no-bandpass`, `--no-noise-gate`, `--spectral-gating`, `--median-filter`

- **Output**: 
  - Console output: Báo cáo chi tiết
  - JSON output: Kết quả dạng JSON (giữa `===JSON_OUTPUT===` và `===END_JSON===`)

---

## 📦 VIII. DATA CLASSES

### 16. `OnsetResult` (dataclass)
- **Mục đích**: Lưu trữ kết quả phát hiện onset
- **Thuộc tính**:
  - `times`: Mảng thời gian onset (giây)
  - `frames`: Mảng frame onset
  - `env`: Onset strength envelope
  - `sr`: Sample rate

---

## 📈 QUY TRÌNH XỬ LÝ TỔNG THỂ

```
1. Load Audio
   ↓
2. Trim Silence (nếu có)
   ↓
3. Denoise Audio (nếu bật)
   ├─ Pre-emphasis Filter
   ├─ Bandpass Filter
   ├─ Median Filter (nếu bật)
   ├─ Noise Gate
   └─ Spectral Gating (nếu bật)
   ↓
4. Detect Onsets (cho cả ref và perf)
   ↓
5. Auto-detect hoặc chọn DTW Mode
   ├─ Classic DTW (nếu perf >= ref)
   └─ Subsequence DTW (nếu perf < ref)
   ↓
6. DTW Alignment
   ↓
7. Analyze Notes
   ├─ Timing Offsets
   ├─ Missing/Extra Notes
   └─ Rhythm Analysis
   ↓
8. Calculate Score & Suggestions
   ├─ Accuracy Score (40 điểm)
   ├─ Timing Score (30 điểm)
   └─ Rhythm Score (30 điểm)
   ↓
9. Generate Report
   ├─ Console Output (pretty print)
   └─ JSON Output (for API)
```

---

## 🎯 CÁC CHỨC NĂNG QUAN TRỌNG NHẤT

1. ⭐⭐⭐ **`main()`** - Entry point, điều phối toàn bộ quy trình
2. ⭐⭐⭐ **`analyze_notes()`** - Phân tích chi tiết so sánh hai bản thu
3. ⭐⭐ **`calculate_score_and_suggestions()`** - Tính điểm và đánh giá
4. ⭐⭐ **`detect_onsets()`** - Phát hiện onset (bước quan trọng đầu tiên)
5. ⭐ **`denoise_audio()`** - Xử lý tạp âm để cải thiện độ chính xác
6. ⭐ **`dtw_align_onsets_subsequence()`** - Căn chỉnh khi bản chơi ngắn hơn

---

## 💡 ĐIỂM NỔI BẬT

- ✅ **Tự động căn chỉnh sample rate** giữa hai file audio
- ✅ **Tự động chọn DTW mode** dựa trên độ dài hai bản thu
- ✅ **Xử lý tạp âm đa lớp** với nhiều kỹ thuật lọc
- ✅ **Phân tích chi tiết** về timing, accuracy, và rhythm
- ✅ **Hệ thống chấm điểm** với 3 hạng mục (100 điểm tổng)
- ✅ **Gợi ý cải thiện** dựa trên kết quả phân tích
- ✅ **Output đa định dạng**: Console (dễ đọc) + JSON (cho API)
- ✅ **Tự động tìm file** trong thư mục audio


