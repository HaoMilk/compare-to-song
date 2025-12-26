import argparse
import json
import os
import sys
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
import librosa
from scipy.spatial.distance import cdist

# Fix encoding for Windows console
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        # Fallback for older Python versions
        import codecs
        sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
        sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')


@dataclass
class OnsetResult:
    times: np.ndarray        # onset times (seconds)
    frames: np.ndarray       # onset frames
    env: np.ndarray          # onset strength envelope
    sr: int


def detect_onsets(
    path: str,
    sr: int | None = None,           # None = giữ sample rate gốc
    mono: bool = True,
    hop_length: int = 512,
    backtrack: bool = True,
    delta: float = 0.07,             # ngưỡng phát hiện (tùy audio)
    wait: int = 0,
    trim_db: float = 30.0,           # trim silence với top_db (0 = không trim)
) -> OnsetResult:
    """
    Phát hiện onset (thời điểm bắt đầu nốt) trong file audio.
    Onset detection → tìm thời điểm bạn đánh từng nốt.
    
    Args:
        path: Đường dẫn file audio
        sr: Sample rate (None = giữ nguyên)
        mono: Chuyển sang mono
        hop_length: Hop length cho STFT
        backtrack: Có backtrack onset không
        delta: Ngưỡng phát hiện onset
        wait: Số frame tối thiểu giữa các onset
        trim_db: Trim silence với top_db (0 = không trim)
    """
    # 1. Load audio - mono=True makes sure it's a single channel
    y, sr_loaded = librosa.load(path, sr=sr, mono=mono)

    # 2. Trim silence ở đầu/cuối nếu trim_db > 0
    if trim_db > 0:
        y, _ = librosa.effects.trim(y, top_db=trim_db)

    # 3. Compute onset envelope (how likely an onset is at each frame)
    onset_envelope = librosa.onset.onset_strength(y=y, sr=sr_loaded, hop_length=hop_length)

    # 3. Detect onsets (in frames)
    onset_frames = librosa.onset.onset_detect(
        onset_envelope=onset_envelope,
        sr=sr_loaded,
        hop_length=hop_length,
        backtrack=backtrack,
        delta=delta,
        wait=wait,
        units="frames",
    )

    # 4. Convert frames -> times (seconds)
    onset_times = librosa.frames_to_time(onset_frames, sr=sr_loaded, hop_length=hop_length)
    
    return OnsetResult(times=onset_times, frames=onset_frames, env=onset_envelope, sr=sr_loaded)


def dtw_align_onsets(ref_times: np.ndarray, perf_times: np.ndarray) -> Tuple[np.ndarray, float]:
    """
    DTW trên chuỗi onset time (1D).
    Trả về: path (Kx2) gồm index map (i_ref, j_perf) và total_cost.
    """
    if len(ref_times) == 0 or len(perf_times) == 0:
        return np.zeros((0, 2), dtype=int), float("inf")

    # cost matrix: |t_ref - t_perf|
    D = cdist(ref_times[:, None], perf_times[:, None], metric="euclidean")

    # DTW (classic)
    n, m = D.shape
    C = np.full((n + 1, m + 1), np.inf)
    C[0, 0] = 0.0

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            C[i, j] = D[i - 1, j - 1] + min(C[i - 1, j], C[i, j - 1], C[i - 1, j - 1])

    total_cost = C[n, m]

    # backtrack path
    i, j = n, m
    path = []
    while i > 0 and j > 0:
        path.append((i - 1, j - 1))
        step = np.argmin([C[i - 1, j], C[i, j - 1], C[i - 1, j - 1]])
        if step == 0:
            i -= 1
        elif step == 1:
            j -= 1
        else:
            i -= 1
            j -= 1

    path.reverse()
    return np.array(path, dtype=int), float(total_cost)


def dtw_align_onsets_subsequence(ref_times: np.ndarray, perf_times: np.ndarray) -> Tuple[np.ndarray, float]:
    """
    Subsequence DTW: cho phép perf khớp vào một đoạn con của ref (open-begin, open-end).
    Perf phải đi hết, ref có thể bắt đầu từ bất kỳ điểm nào và kết thúc ở bất kỳ điểm nào.
    Trả về: path (Kx2) gồm index map (i_ref, j_perf) và total_cost.
    """
    if len(ref_times) == 0 or len(perf_times) == 0:
        return np.zeros((0, 2), dtype=int), float("inf")

    # cost matrix: |t_ref - t_perf|
    D = cdist(ref_times[:, None], perf_times[:, None], metric="euclidean")

    # DTW (subsequence): open-begin theo ref, open-end theo ref
    n, m = D.shape
    C = np.full((n + 1, m + 1), np.inf)
    # Open-begin: cho phép bắt đầu từ bất kỳ điểm nào trong ref
    C[0, :] = 0.0

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            C[i, j] = D[i - 1, j - 1] + min(C[i - 1, j], C[i, j - 1], C[i - 1, j - 1])

    # Open-end: perf phải đi hết (j=m), i có thể dừng ở bất kỳ
    # Tìm i_end sao cho C[i_end, m] nhỏ nhất
    i_end = np.argmin(C[1:, m]) + 1  # +1 vì argmin trả về index từ 0
    total_cost = C[i_end, m]

    # backtrack path từ (i_end, m) về
    i, j = i_end, m
    path = []
    while i > 0 and j > 0:
        path.append((i - 1, j - 1))
        step = np.argmin([C[i - 1, j], C[i, j - 1], C[i - 1, j - 1]])
        if step == 0:
            i -= 1
        elif step == 1:
            j -= 1
        else:
            i -= 1
            j -= 1

    path.reverse()
    return np.array(path, dtype=int), float(total_cost)


def analyze_notes(
    ref_times: np.ndarray,
    perf_times: np.ndarray,
    path: np.ndarray,
    match_window: float = 0.08,   # trong +/- 80ms xem như "khớp"
) -> dict:
    """
    So sánh vị trí nốt giữa bản chuẩn (ref) và bản chơi (perf) dựa trên DTW path.
    
    Phân tích:
    - Lệch thời gian (timing offsets): độ lệch thời gian giữa các nốt tương ứng
    - Thiếu nốt (missing notes): nốt có trong bản chuẩn nhưng không có trong bản chơi
    - Thừa nốt (extra notes): nốt có trong bản chơi nhưng không có trong bản chuẩn
    - Sai nhịp (wrong rhythm): so sánh tempo/IOI giữa hai bản
    """
    report = {}

    if len(ref_times) == 0:
        report["error"] = "Reference has no onsets."
        return report
    if len(perf_times) == 0:
        report["error"] = "Performance has no onsets."
        return report
    if len(path) == 0:
        report["error"] = "DTW path empty."
        return report

    # map theo DTW - căn chỉnh hai bản thu với nhau
    ref_idx = path[:, 0]
    perf_idx = path[:, 1]

    # Tính offsets ban đầu từ toàn bộ DTW path để xác định matched pairs
    offsets_all = perf_times[perf_idx] - ref_times[ref_idx]
    
    # 2. Thiếu nốt và thừa nốt:
    # "Khớp" nếu |offset| <= match_window
    matched_mask = np.abs(offsets_all) <= match_window
    matched_pairs_raw = path[matched_mask]

    # Cải thiện: chọn best match để đảm bảo mỗi ref note chỉ match với một perf note tốt nhất
    # và mỗi perf note chỉ match với một ref note tốt nhất (one-to-one mapping)
    # Với cùng i_ref, nếu có nhiều j_perf thì giữ cặp có abs(offset) nhỏ nhất
    best_matches_by_ref = {}  # {i_ref: (j_perf, offset)}
    offsets_matched = offsets_all[matched_mask]
    for pair_idx in range(len(matched_pairs_raw)):
        i_ref = matched_pairs_raw[pair_idx, 0]
        j_perf = matched_pairs_raw[pair_idx, 1]
        offset = offsets_matched[pair_idx]
        
        if i_ref not in best_matches_by_ref:
            best_matches_by_ref[i_ref] = (j_perf, offset)
        else:
            # Giữ cặp có |offset| nhỏ hơn
            _, existing_offset = best_matches_by_ref[i_ref]
            if abs(offset) < abs(existing_offset):
                best_matches_by_ref[i_ref] = (j_perf, offset)
    
    # Đảm bảo one-to-one mapping: nếu một perf note được map với nhiều ref notes,
    # chỉ giữ cặp có abs(offset) nhỏ nhất
    best_matches_by_perf = {}  # {j_perf: (i_ref, offset)}
    for i_ref, (j_perf, offset) in best_matches_by_ref.items():
        if j_perf not in best_matches_by_perf:
            best_matches_by_perf[j_perf] = (i_ref, offset)
        else:
            # Giữ cặp có |offset| nhỏ hơn
            _, existing_offset = best_matches_by_perf[j_perf]
            if abs(offset) < abs(existing_offset):
                best_matches_by_perf[j_perf] = (i_ref, offset)
    
    # Tạo lại matched_pairs từ best matches (one-to-one)
    if len(best_matches_by_perf) > 0:
        best_matched_pairs = np.array([[i_ref, j_perf] for j_perf, (i_ref, _) in best_matches_by_perf.items()])
    else:
        best_matched_pairs = np.zeros((0, 2), dtype=int)

    # Đảm bảo an toàn khi best_matched_pairs rỗng
    if len(best_matched_pairs) > 0:
        matched_ref = set(best_matched_pairs[:, 0].tolist())
        matched_perf = set(best_matched_pairs[:, 1].tolist())
    else:
        matched_ref = set()
        matched_perf = set()

    # Xác định khoảng thời gian so sánh:
    # - Nếu perf ngắn hơn ref, chỉ so sánh trong khoảng thời gian của perf
    # - Xác định khoảng thời gian tương ứng trong ref từ DTW path
    perf_duration = perf_times[-1] if len(perf_times) > 0 else 0.0
    ref_duration = ref_times[-1] if len(ref_times) > 0 else 0.0
    
    # Xác định khoảng thời gian ref được so sánh từ DTW path
    if len(path) > 0:
        ref_idx_in_path = path[:, 0]
        ref_times_in_path = ref_times[ref_idx_in_path]
        ref_compare_start = float(np.min(ref_times_in_path)) if len(ref_times_in_path) > 0 else 0.0
        ref_compare_end = float(np.max(ref_times_in_path)) if len(ref_times_in_path) > 0 else ref_duration
    else:
        ref_compare_start = 0.0
        ref_compare_end = ref_duration
    
    # Thiếu nốt: chỉ tính những nốt trong ref nằm trong khoảng thời gian được so sánh
    # (không tính nốt ngoài khoảng thời gian này)
    missing_ref = [
        i for i in range(len(ref_times)) 
        if i not in matched_ref 
        and ref_compare_start <= ref_times[i] <= ref_compare_end
    ]
    
    # Thừa nốt: chỉ tính những nốt trong perf nằm trong khoảng thời gian của perf
    # (không tính nốt ngoài khoảng thời gian này - tức là chỉ tính trong khoảng 0 đến perf_duration)
    extra_perf = [
        j for j in range(len(perf_times)) 
        if j not in matched_perf 
        and 0.0 <= perf_times[j] <= perf_duration
    ]
    
    # Cập nhật matched_pairs để dùng cho phần sau
    matched_pairs = best_matched_pairs
    
    # 1. Tính lại lệch thời gian (timing offsets) từ best matched pairs (one-to-one)
    # Đảm bảo timing offsets khớp với matched_pairs cuối cùng
    if len(matched_pairs) > 0:
        ref_idx_matched = matched_pairs[:, 0]
        perf_idx_matched = matched_pairs[:, 1]
        offsets = perf_times[perf_idx_matched] - ref_times[ref_idx_matched]
    else:
        offsets = np.array([])
    
    report["timing_offsets_sec"] = offsets.tolist()  # Chuyển numpy array thành list
    if len(offsets) > 0:
        report["mean_offset_ms"] = float(np.mean(offsets) * 1000)
        report["std_offset_ms"] = float(np.std(offsets) * 1000)
        report["median_offset_ms"] = float(np.median(offsets) * 1000)
        report["max_offset_ms"] = float(np.max(np.abs(offsets)) * 1000)
    else:
        report["mean_offset_ms"] = 0.0
        report["std_offset_ms"] = 0.0
        report["median_offset_ms"] = 0.0
        report["max_offset_ms"] = 0.0

    report["matched_notes"] = int(len(matched_ref))
    report["missing_notes_count"] = int(len(missing_ref))
    report["extra_notes_count"] = int(len(extra_perf))
    # Chuyển numpy arrays thành list để JSON serialization
    report["missing_notes_ref_times"] = ref_times[missing_ref].tolist() if len(missing_ref) else []
    report["extra_notes_perf_times"] = perf_times[extra_perf].tolist() if len(extra_perf) else []
    
    # Tính tỷ lệ khớp: chỉ tính dựa trên số nốt trong khoảng thời gian được so sánh
    # (không tính nốt ngoài khoảng thời gian này)
    ref_notes_in_compare_range = [
        i for i in range(len(ref_times)) 
        if ref_compare_start <= ref_times[i] <= ref_compare_end
    ]
    total_ref_notes_in_range = len(ref_notes_in_compare_range)
    
    if total_ref_notes_in_range > 0:
        report["match_rate"] = float(len(matched_ref) / total_ref_notes_in_range)
    else:
        report["match_rate"] = 0.0
    
    # Lưu thông tin về khoảng thời gian so sánh để dùng sau này
    report["ref_compare_start_time"] = float(ref_compare_start)
    report["ref_compare_end_time"] = float(ref_compare_end)
    report["perf_duration"] = float(perf_duration)

    # 3. Sai nhịp (wrong rhythm): so sánh IOI (khoảng cách giữa 2 onset liên tiếp)
    # Dùng các cặp ref/perf đã khớp (theo thứ tự ref)
    if len(matched_pairs) >= 2:
        # sort theo ref index
        matched_pairs_sorted = matched_pairs[np.argsort(matched_pairs[:, 0])]
        rt = ref_times[matched_pairs_sorted[:, 0]]
        pt = perf_times[matched_pairs_sorted[:, 1]]

        # Tính IOI (Inter-Onset Interval) - khoảng cách giữa các nốt liên tiếp
        ref_ioi = np.diff(rt)
        perf_ioi = np.diff(pt)

        # Tính độ lệch IOI (sai nhịp)
        if len(ref_ioi) > 0 and len(perf_ioi) > 0:
            # Căn chỉnh độ dài để so sánh
            min_len = min(len(ref_ioi), len(perf_ioi))
            ref_ioi_aligned = ref_ioi[:min_len]
            perf_ioi_aligned = perf_ioi[:min_len]
            
            # Độ lệch IOI (ms)
            ioi_errors = np.abs(perf_ioi_aligned - ref_ioi_aligned) * 1000
            report["ioi_errors_ms"] = ioi_errors.tolist()
            report["mean_ioi_error_ms"] = float(np.mean(ioi_errors))
            report["max_ioi_error_ms"] = float(np.max(ioi_errors))
            
            # Tempo ratio từng đoạn: perf_ioi / ref_ioi
            # >1: chơi chậm hơn; <1: chơi nhanh hơn
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = np.where(ref_ioi_aligned > 1e-6, perf_ioi_aligned / ref_ioi_aligned, np.nan)

            ratio = ratio[np.isfinite(ratio)]
            if len(ratio):
                report["tempo_ratio_mean"] = float(np.mean(ratio))
                report["tempo_ratio_std"] = float(np.std(ratio))
                report["tempo_ratio_min"] = float(np.min(ratio))
                report["tempo_ratio_max"] = float(np.max(ratio))
                
                # Đánh giá sai nhịp
                if report["tempo_ratio_std"] > 0.15:  # Độ lệch chuẩn lớn = nhịp không ổn định
                    report["tempo_comment"] = f"Sai nhịp: Nhịp không ổn định (độ lệch: {report['tempo_ratio_std']:.3f})"
                elif report["tempo_ratio_mean"] > 1.05:
                    report["tempo_comment"] = f"Sai nhịp: Chơi chậm hơn chuẩn ({report['tempo_ratio_mean']:.3f}x)"
                elif report["tempo_ratio_mean"] < 0.95:
                    report["tempo_comment"] = f"Sai nhịp: Chơi nhanh hơn chuẩn ({report['tempo_ratio_mean']:.3f}x)"
                else:
                    report["tempo_comment"] = "Gần đúng nhịp"
            else:
                report["tempo_comment"] = "Không đủ dữ liệu IOI để đánh giá tempo."
        else:
            report["tempo_comment"] = "Không đủ dữ liệu IOI để đánh giá tempo."
    else:
        report["tempo_comment"] = "Không đủ onset khớp để đánh giá tempo."

    return report


def calculate_score_and_suggestions(report: dict) -> dict:
    """
    Tính điểm số và đưa ra gợi ý cải thiện dựa trên kết quả phân tích.
    
    Args:
        report: Dictionary chứa kết quả phân tích từ analyze_notes()
    
    Returns:
        Dictionary chứa:
        - overall_score: Điểm tổng thể (0-100)
        - category_scores: Điểm từng hạng mục
        - suggestions: Danh sách gợi ý cải thiện
        - grade: Xếp loại (Xuất sắc, Tốt, Khá, Trung bình, Yếu)
    """
    if "error" in report:
        return {
            "overall_score": 0,
            "category_scores": {},
            "suggestions": ["Không thể đánh giá do lỗi phân tích."],
            "grade": "Không xác định",
        }
    
    suggestions = []
    category_scores = {}
    
    # 1. Điểm độ chính xác nốt (Accuracy Score) - 40 điểm
    match_rate = report.get("match_rate", 0.0)
    missing_notes = report.get("missing_notes_count", 0)
    extra_notes = report.get("extra_notes_count", 0)
    matched_notes = report.get("matched_notes", 0)
    
    # Tính tổng số nốt ref trong khoảng thời gian so sánh
    # Sử dụng matched_notes + missing_notes để tính total_ref_notes trong range
    total_ref_notes_in_range = matched_notes + missing_notes
    
    # Tính điểm dựa trên tỷ lệ khớp
    accuracy_score = match_rate * 40  # Tối đa 40 điểm
    
    # Trừ điểm nếu có nhiều nốt thừa (tỷ lệ nốt thừa so với tổng số nốt ref trong range)
    if total_ref_notes_in_range > 0:
        extra_ratio = extra_notes / total_ref_notes_in_range
        if extra_ratio > 0.5:  # Nếu thừa > 50% số nốt ref
            accuracy_score *= 0.7
            suggestions.append(f"Bạn đang chơi quá nhiều nốt thừa ({extra_notes} nốt). Hãy tập trung vào đúng các nốt trong bản nhạc.")
        elif extra_ratio > 0.2:
            accuracy_score *= 0.85
            suggestions.append(f"Có {extra_notes} nốt thừa. Hãy chơi chính xác hơn theo bản nhạc.")
    elif extra_notes > 0:
        # Nếu không có ref notes trong range nhưng có extra notes, vẫn cảnh báo
        suggestions.append(f"Có {extra_notes} nốt thừa. Hãy chơi chính xác hơn theo bản nhạc.")
    
    if missing_notes > 0:
        missing_ratio = missing_notes / total_ref_notes_in_range if total_ref_notes_in_range > 0 else 0
        if missing_ratio > 0.2:
            suggestions.append(f"Bạn đang thiếu {missing_notes} nốt. Hãy chơi đầy đủ tất cả các nốt trong bản nhạc.")
        elif missing_ratio > 0.1:
            suggestions.append(f"Bạn thiếu {missing_notes} nốt. Hãy kiểm tra lại và chơi đầy đủ hơn.")
    
    category_scores["accuracy"] = {
        "score": round(accuracy_score, 1),
        "max_score": 40,
        "match_rate": round(match_rate * 100, 1),
        "missing_notes": missing_notes,
        "extra_notes": extra_notes,
    }
    
    # 2. Điểm độ chính xác thời gian (Timing Score) - 30 điểm
    mean_offset_ms_raw = report.get("mean_offset_ms", 0)
    mean_offset_ms = abs(mean_offset_ms_raw)
    std_offset_ms = report.get("std_offset_ms", 0)
    max_offset_ms = report.get("max_offset_ms", 0)
    
    # Tính điểm dựa trên độ lệch thời gian trung bình
    # Lý tưởng: < 50ms = 30 điểm, < 100ms = 25 điểm, < 200ms = 20 điểm, < 300ms = 15 điểm, >= 300ms = 10 điểm
    if mean_offset_ms < 50:
        timing_score = 30
    elif mean_offset_ms < 100:
        timing_score = 25
    elif mean_offset_ms < 200:
        timing_score = 20
    elif mean_offset_ms < 300:
        timing_score = 15
    else:
        timing_score = 10
    
    # Trừ điểm nếu độ lệch chuẩn lớn (thời gian không ổn định)
    if std_offset_ms > 150:
        timing_score *= 0.7
        suggestions.append(f"Thời gian chơi không ổn định (độ lệch chuẩn: {std_offset_ms:.1f}ms). Hãy tập với metronome để cải thiện nhịp độ.")
    elif std_offset_ms > 100:
        timing_score *= 0.85
        suggestions.append(f"Thời gian chơi cần ổn định hơn (độ lệch chuẩn: {std_offset_ms:.1f}ms).")
    
    if mean_offset_ms > 200:
        if mean_offset_ms_raw > 0:
            suggestions.append(f"Bạn đang chơi muộn trung bình {mean_offset_ms:.1f}ms. Hãy tập chơi sớm hơn một chút.")
        elif mean_offset_ms_raw < 0:
            suggestions.append(f"Bạn đang chơi sớm trung bình {mean_offset_ms:.1f}ms. Hãy tập chơi đúng nhịp hơn.")
    
    if max_offset_ms > 500:
        suggestions.append(f"Có một số nốt lệch thời gian rất nhiều (tối đa {max_offset_ms:.1f}ms). Hãy chú ý đến độ chính xác thời gian của từng nốt.")
    
    category_scores["timing"] = {
        "score": round(timing_score, 1),
        "max_score": 30,
        "mean_offset_ms": round(mean_offset_ms, 1),
        "std_offset_ms": round(std_offset_ms, 1),
        "max_offset_ms": round(max_offset_ms, 1),
    }
    
    # 3. Điểm nhịp độ (Rhythm Score) - 30 điểm
    tempo_ratio_mean = report.get("tempo_ratio_mean", 1.0)
    tempo_ratio_std = report.get("tempo_ratio_std", 0.0)
    mean_ioi_error_ms = report.get("mean_ioi_error_ms", 0)
    
    # Tính điểm dựa trên tempo ratio (1.0 = đúng nhịp)
    tempo_deviation = abs(tempo_ratio_mean - 1.0)
    if tempo_deviation < 0.05:  # Rất gần 1.0
        rhythm_score = 30
    elif tempo_deviation < 0.1:
        rhythm_score = 25
    elif tempo_deviation < 0.2:
        rhythm_score = 20
    elif tempo_deviation < 0.3:
        rhythm_score = 15
    else:
        rhythm_score = 10
    
    # Trừ điểm nếu độ ổn định nhịp kém
    if tempo_ratio_std > 0.2:
        rhythm_score *= 0.6
        suggestions.append(f"Nhịp độ không ổn định (độ lệch: {tempo_ratio_std:.3f}). Hãy tập với metronome để giữ nhịp đều đặn.")
    elif tempo_ratio_std > 0.15:
        rhythm_score *= 0.75
        suggestions.append(f"Nhịp độ cần ổn định hơn. Hãy tập với metronome.")
    
    # Trừ điểm nếu lệch nhịp trung bình lớn
    if mean_ioi_error_ms > 100:
        rhythm_score *= 0.8
        suggestions.append(f"Khoảng cách giữa các nốt không đều (lệch trung bình: {mean_ioi_error_ms:.1f}ms). Hãy chú ý đến nhịp độ giữa các nốt.")
    elif mean_ioi_error_ms > 50:
        rhythm_score *= 0.9
    
    # Gợi ý về tempo
    if tempo_ratio_mean > 1.1:
        suggestions.append(f"Bạn đang chơi chậm hơn chuẩn ({tempo_ratio_mean:.2f}x). Hãy tăng tốc độ chơi.")
    elif tempo_ratio_mean < 0.9:
        suggestions.append(f"Bạn đang chơi nhanh hơn chuẩn ({tempo_ratio_mean:.2f}x). Hãy giảm tốc độ và chơi chính xác hơn.")
    
    category_scores["rhythm"] = {
        "score": round(rhythm_score, 1),
        "max_score": 30,
        "tempo_ratio": round(tempo_ratio_mean, 3),
        "tempo_stability": round(tempo_ratio_std, 3),
        "mean_ioi_error_ms": round(mean_ioi_error_ms, 1),
    }
    
    # Tính điểm tổng thể
    overall_score = accuracy_score + timing_score + rhythm_score
    
    # Xếp loại
    if overall_score >= 90:
        grade = "Xuất sắc"
        if not suggestions:
            suggestions.append("Bạn đang chơi rất tốt! Hãy tiếp tục duy trì và cải thiện thêm.")
    elif overall_score >= 80:
        grade = "Tốt"
    elif overall_score >= 70:
        grade = "Khá"
    elif overall_score >= 60:
        grade = "Trung bình"
    else:
        grade = "Cần cải thiện"
    
    # Thêm gợi ý chung nếu điểm thấp
    if overall_score < 60:
        suggestions.insert(0, "Bạn cần luyện tập nhiều hơn. Hãy tập từng phần nhỏ, chơi chậm và chính xác trước khi tăng tốc độ.")
    elif overall_score < 70:
        suggestions.insert(0, "Bạn đang có tiến bộ. Hãy tiếp tục luyện tập để cải thiện độ chính xác và nhịp độ.")
    
    return {
        "overall_score": round(overall_score, 1),
        "category_scores": category_scores,
        "suggestions": suggestions,
        "grade": grade,
    }


def pretty_print_report(report: dict, top_k: int = 10):
    """
    In báo cáo so sánh hai bản thu một cách dễ đọc.
    """
    if "error" in report:
        print("[ERROR]", report["error"])
        return

    print("\n" + "="*60)
    print("BÁO CÁO SO SÁNH HAI BẢN THU")
    print("="*60)
    
    # 0. DTW Mode
    if 'dtw_mode' in report:
        print(f"\n0. CHẾ ĐỘ DTW: {report['dtw_mode'].upper()}")
        if report['dtw_mode'] == 'subsequence' and 'ref_segment_start_time' in report:
            if report['ref_segment_start_time'] is not None:
                print(f"   - Đoạn ref được khớp: {report['ref_segment_start_time']:.2f}s - {report['ref_segment_end_time']:.2f}s")
    
    # 1. Lệch thời gian
    print("\n1. LỆCH THỜI GIAN (Timing Deviation):")
    print(f"   - Trung bình: {report['mean_offset_ms']:.1f} ms")
    print(f"   - Độ lệch chuẩn: {report['std_offset_ms']:.1f} ms")
    print(f"   - Trung vị: {report['median_offset_ms']:.1f} ms")
    if 'max_offset_ms' in report:
        print(f"   - Lệch tối đa: {report['max_offset_ms']:.1f} ms")
    
    # 2. So sánh nốt
    print("\n2. SO SÁNH VỊ TRÍ NỐT:")
    print(f"   - Số nốt khớp: {report['matched_notes']}")
    print(f"   - Thiếu nốt (có trong bản chuẩn, không có trong bản chơi): {report['missing_notes_count']}")
    print(f"   - Thừa nốt (có trong bản chơi, không có trong bản chuẩn): {report['extra_notes_count']}")
    if 'match_rate' in report:
        print(f"   - Tỷ lệ khớp: {report['match_rate']*100:.1f}%")
    
    # 3. Sai nhịp
    print("\n3. SAI NHỊP (Rhythm Analysis):")
    if 'tempo_comment' in report:
        print(f"   - {report['tempo_comment']}")
        if 'tempo_ratio_mean' in report:
            print(f"   - Tỷ lệ tempo: {report['tempo_ratio_mean']:.3f} (1.0 = đúng nhịp)")
            if 'tempo_ratio_std' in report:
                print(f"   - Độ ổn định: {report['tempo_ratio_std']:.3f} (càng nhỏ càng ổn định)")
            if 'mean_ioi_error_ms' in report:
                print(f"   - Lệch nhịp trung bình: {report['mean_ioi_error_ms']:.1f} ms")
            if 'max_ioi_error_ms' in report:
                print(f"   - Lệch nhịp tối đa: {report['max_ioi_error_ms']:.1f} ms")
    else:
        print("   - Không đủ dữ liệu để đánh giá")
    
    # 4. Điểm số và đánh giá
    if 'scoring' in report:
        scoring = report['scoring']
        print("\n4. ĐIỂM SỐ VÀ ĐÁNH GIÁ:")
        print(f"   - Điểm tổng thể: {scoring['overall_score']}/100")
        print(f"   - Xếp loại: {scoring['grade']}")
        
        if 'category_scores' in scoring:
            cat_scores = scoring['category_scores']
            print("\n   Điểm từng hạng mục:")
            if 'accuracy' in cat_scores:
                acc = cat_scores['accuracy']
                print(f"   - Độ chính xác nốt: {acc['score']}/{acc['max_score']} (Tỷ lệ khớp: {acc['match_rate']}%)")
            if 'timing' in cat_scores:
                tim = cat_scores['timing']
                print(f"   - Độ chính xác thời gian: {tim['score']}/{tim['max_score']} (Lệch TB: {tim['mean_offset_ms']}ms)")
            if 'rhythm' in cat_scores:
                rhy = cat_scores['rhythm']
                print(f"   - Nhịp độ: {rhy['score']}/{rhy['max_score']} (Tỷ lệ tempo: {rhy['tempo_ratio']:.3f})")
        
        if 'suggestions' in scoring and len(scoring['suggestions']) > 0:
            print("\n   Gợi ý cải thiện:")
            for i, suggestion in enumerate(scoring['suggestions'], 1):
                print(f"   {i}. {suggestion}")

    # Chi tiết nốt thiếu/thừa
    miss = report.get("missing_notes_ref_times", [])
    extra = report.get("extra_notes_perf_times", [])

    if len(miss):
        # Chuyển đổi sang numpy array nếu là list để có thể dùng array2string
        if isinstance(miss, list):
            miss_arr = np.array(miss)
        else:
            miss_arr = miss
        display_count = min(top_k, len(miss_arr))
        print(f"\n   Nốt thiếu tại các thời điểm (giây) [hiển thị {display_count} đầu tiên]:")
        print("   " + np.array2string(miss_arr[:display_count], precision=3, separator=", "))
    
    if len(extra):
        # Chuyển đổi sang numpy array nếu là list để có thể dùng array2string
        if isinstance(extra, list):
            extra_arr = np.array(extra)
        else:
            extra_arr = extra
        display_count = min(top_k, len(extra_arr))
        print(f"\n   Nốt thừa tại các thời điểm (giây) [hiển thị {display_count} đầu tiên]:")
        print("   " + np.array2string(extra_arr[:display_count], precision=3, separator=", "))
    
    print("\n" + "="*60)




def get_audio_sample_rate(file_path: str) -> int:
    """
    Lấy sample rate gốc của file audio mà không load toàn bộ audio.
    
    Args:
        file_path: Đường dẫn file audio
    
    Returns:
        Sample rate của file (Hz)
    """
    try:
        # Load một đoạn nhỏ để lấy sample rate
        y, sr = librosa.load(file_path, sr=None, duration=0.1, mono=False)
        return sr
    except Exception as e:
        print(f"[WARNING] Không thể đọc sample rate từ {file_path}: {e}")
        return None


def resolve_audio_path(file_path: str, audio_dir: str = "audio") -> str:
    """
    Tìm file audio, tự động tìm trong thư mục audio nếu file không tồn tại.
    
    Args:
        file_path: Đường dẫn file được chỉ định
        audio_dir: Thư mục mặc định để tìm file (mặc định: "audio")
    
    Returns:
        Đường dẫn file đã được resolve
    """
    # Nếu là đường dẫn tuyệt đối và file tồn tại, trả về ngay
    if os.path.isabs(file_path) and os.path.exists(file_path):
        return file_path
    
    # Nếu file tồn tại ở đường dẫn tương đối, trả về ngay
    if os.path.exists(file_path):
        return file_path
    
    # Thử tìm trong thư mục audio
    script_dir = Path(__file__).parent
    audio_path = script_dir / audio_dir / file_path
    
    if audio_path.exists():
        return str(audio_path)
    
    # Thử với tên file đầy đủ trong thư mục audio
    audio_path_with_dir = script_dir / audio_dir / os.path.basename(file_path)
    if audio_path_with_dir.exists():
        return str(audio_path_with_dir)
    
    # Nếu không tìm thấy, trả về đường dẫn gốc (sẽ báo lỗi khi load)
    return file_path


def main():
    """
    Hàm chính: So sánh hai bản thu audio sử dụng Dynamic Time Warping (DTW).
    
    Quy trình:
    1. Onset detection → tìm thời điểm bạn đánh từng nốt
    2. Dynamic Time Warping (DTW) → căn chỉnh hai bản thu với nhau
    3. So sánh vị trí nốt:
       - Lệch thời gian (timing deviation)
       - Thiếu nốt (missing notes)
       - Thừa nốt (extra notes)
       - Sai nhịp (wrong rhythm)
    """
    p = argparse.ArgumentParser(
        description="So sánh hai bản thu audio sử dụng DTW - Phân tích lệch thời gian, thiếu/thừa nốt, sai nhịp"
    )
    p.add_argument("--ref", required=True, help="Reference audio (bản chuẩn) - có thể chỉ tên file nếu đặt trong thư mục audio")
    p.add_argument("--perf", required=True, help="Performance audio (bản chơi của bạn) - có thể chỉ tên file nếu đặt trong thư mục audio")
    p.add_argument("--audio-dir", default="audio", help="Thư mục chứa file audio (mặc định: 'audio')")
    p.add_argument("--sr", default="none", help="Sample rate: số hoặc 'none' để giữ nguyên")
    p.add_argument("--hop", type=int, default=512, help="hop_length cho onset detection")
    p.add_argument("--delta", type=float, default=0.07, help="Ngưỡng phát hiện onset (delta threshold)")
    p.add_argument("--match_window", type=float, default=0.08, help="Cửa sổ dung sai thời gian (giây) để coi là khớp")
    p.add_argument("--subseq", action="store_true", help="Sử dụng subsequence DTW (cho phép perf khớp vào đoạn con của ref)")
    p.add_argument("--no-subseq", action="store_true", help="Tắt subsequence DTW, luôn dùng classic DTW")
    p.add_argument("--trim-db", type=float, default=30.0, help="Trim silence với top_db (0 = không trim, mặc định: 30)")
    
    args = p.parse_args()

    # Resolve đường dẫn file audio
    ref_path = resolve_audio_path(args.ref, args.audio_dir)
    perf_path = resolve_audio_path(args.perf, args.audio_dir)
    
    print(f"[INFO] Bản chuẩn: {ref_path}")
    print(f"[INFO] Bản chơi: {perf_path}")
    
    # Kiểm tra file tồn tại
    if not os.path.exists(ref_path):
        error_msg = f"Không tìm thấy file bản chuẩn: {ref_path}"
        print(f"[ERROR] {error_msg}")
        print("\n===JSON_OUTPUT===")
        print(json.dumps({
            "success": False,
            "error": error_msg,
            "results": {}
        }, ensure_ascii=False, indent=2))
        print("===END_JSON===")
        sys.exit(1)
    if not os.path.exists(perf_path):
        error_msg = f"Không tìm thấy file bản chơi: {perf_path}"
        print(f"[ERROR] {error_msg}")
        print("\n===JSON_OUTPUT===")
        print(json.dumps({
            "success": False,
            "error": error_msg,
            "results": {}
        }, ensure_ascii=False, indent=2))
        print("===END_JSON===")
        sys.exit(1)

    # Xử lý sample rate: tự động căn chỉnh nếu không chỉ định
    if args.sr.lower() == "none":
        # Tự động phát hiện và căn chỉnh sample rate
        print("\n[INFO] Đang kiểm tra sample rate của hai file...")
        ref_sr_original = get_audio_sample_rate(ref_path)
        perf_sr_original = get_audio_sample_rate(perf_path)
        
        if ref_sr_original is None or perf_sr_original is None:
            print("[WARNING] Không thể phát hiện sample rate, sử dụng sample rate mặc định 22050 Hz")
            target_sr = 22050
        else:
            print(f"[INFO] Sample rate gốc - Bản chuẩn: {ref_sr_original} Hz, Bản chơi: {perf_sr_original} Hz")
            
            if ref_sr_original != perf_sr_original:
                # Căn chỉnh về sample rate cao hơn để giữ chất lượng tốt nhất
                target_sr = max(ref_sr_original, perf_sr_original)
                print(f"[INFO] ⚠️  Sample rate khác nhau! Tự động căn chỉnh về {target_sr} Hz để đảm bảo so sánh chính xác")
            else:
                target_sr = ref_sr_original
                print(f"[INFO] ✅ Sample rate giống nhau: {target_sr} Hz")
        
        sr = target_sr
    else:
        # Sử dụng sample rate được chỉ định
        sr = int(args.sr)
        print(f"[INFO] Sử dụng sample rate được chỉ định: {sr} Hz")

    try:
        # Trim silence nếu trim_db > 0
        if args.trim_db > 0:
            print(f"\n[INFO] Đang trim silence (top_db={args.trim_db})...")
        
        print("\nĐang phát hiện onset trong bản chuẩn...")
        ref_on = detect_onsets(
            ref_path,
            sr=sr,
            hop_length=args.hop,
            delta=args.delta,
            trim_db=args.trim_db,
        )
        print(f"[REF]  Số onset: {len(ref_on.times)} | Sample rate: {ref_on.sr} Hz")
        if len(ref_on.times) > 0:
            print(f"       Thời gian onset (giây): {ref_on.times[:5]}...")
            print(f"       Thời gian kết thúc: {ref_on.times[-1]:.2f}s")
        else:
            print(f"       Thời gian onset (giây): []")

        print("\nĐang phát hiện onset trong bản chơi...")
        perf_on = detect_onsets(
            perf_path,
            sr=sr,
            hop_length=args.hop,
            delta=args.delta,
            trim_db=args.trim_db,
        )
        print(f"[PERF] Số onset: {len(perf_on.times)} | Sample rate: {perf_on.sr} Hz")
        if len(perf_on.times) > 0:
            print(f"       Thời gian onset (giây): {perf_on.times[:5]}...")
            print(f"       Thời gian kết thúc: {perf_on.times[-1]:.2f}s")
        else:
            print(f"       Thời gian onset (giây): []")
        
        # Kiểm tra lại để đảm bảo sample rate đã được căn chỉnh
        if ref_on.sr != perf_on.sr:
            print(f"\n[WARNING] ⚠️  Sample rate vẫn khác nhau sau khi xử lý!")
            print(f"          REF: {ref_on.sr} Hz, PERF: {perf_on.sr} Hz")
            print(f"          Có thể ảnh hưởng đến độ chính xác của so sánh.")
        else:
            print(f"\n[INFO] ✅ Đã căn chỉnh sample rate thành công: {ref_on.sr} Hz")

        # Xác định DTW mode
        if args.subseq:
            dtw_mode = "subsequence"
            print(f"\n[INFO] Sử dụng subsequence DTW (được chỉ định bởi --subseq)")
        elif args.no_subseq:
            dtw_mode = "classic"
            print(f"\n[INFO] Sử dụng classic DTW (được chỉ định bởi --no-subseq)")
        else:
            # Tự động phát hiện: dùng subseq nếu perf ngắn hơn ref
            if len(ref_on.times) > 0 and len(perf_on.times) > 0:
                ref_duration = ref_on.times[-1]
                perf_duration = perf_on.times[-1]
                if perf_duration < ref_duration:
                    dtw_mode = "subsequence"
                    print(f"\n[INFO] Tự động chọn subsequence DTW (perf {perf_duration:.2f}s < ref {ref_duration:.2f}s)")
                else:
                    dtw_mode = "classic"
                    print(f"\n[INFO] Tự động chọn classic DTW (perf {perf_duration:.2f}s >= ref {ref_duration:.2f}s)")
            else:
                dtw_mode = "classic"
                print(f"\n[INFO] Sử dụng classic DTW (mặc định)")

        print("\nĐang căn chỉnh hai bản thu bằng DTW...")
        if dtw_mode == "subsequence":
            path, total_cost = dtw_align_onsets_subsequence(ref_on.times, perf_on.times)
        else:
            path, total_cost = dtw_align_onsets(ref_on.times, perf_on.times)
        print(f"[DTW]  Mode: {dtw_mode} | Tổng chi phí: {total_cost:.4f} | Độ dài đường đi: {len(path)}")

        print("\nĐang phân tích so sánh...")
        report = analyze_notes(ref_on.times, perf_on.times, path, match_window=args.match_window)
        
        # Kiểm tra nếu có lỗi trong report
        if "error" in report:
            print(f"[ERROR] {report['error']}")
            # Trả về JSON error ngay lập tức
            print("\n===JSON_OUTPUT===")
            print(json.dumps({
                "success": False,
                "error": report["error"],
                "results": {}
            }, ensure_ascii=False, indent=2))
            print("===END_JSON===")
            sys.exit(1)
        
        # Thêm thông tin sample rate vào report
        report["sample_rate_used"] = ref_on.sr  # hoặc perf_on.sr (chúng đã bằng nhau)
        report["sample_rate_aligned"] = (ref_on.sr == perf_on.sr)
        
        # Thêm thông tin DTW mode
        report["dtw_mode"] = dtw_mode
        
        # Tính điểm và gợi ý cải thiện
        print("\nĐang tính điểm và đánh giá...")
        score_data = calculate_score_and_suggestions(report)
        report["scoring"] = score_data
        
        # Nếu dùng subsequence DTW, tính ref segment
        if dtw_mode == "subsequence" and len(path) > 0:
            ref_idx = path[:, 0]
            if len(ref_idx) > 0:
                ref_segment_start_idx = np.min(ref_idx)
                ref_segment_end_idx = np.max(ref_idx)
                report["ref_segment_start_time"] = float(ref_on.times[ref_segment_start_idx])
                report["ref_segment_end_time"] = float(ref_on.times[ref_segment_end_idx])
                print(f"[DTW]  Ref segment: {report['ref_segment_start_time']:.2f}s - {report['ref_segment_end_time']:.2f}s")
            else:
                report["ref_segment_start_time"] = None
                report["ref_segment_end_time"] = None
        else:
            report["ref_segment_start_time"] = None
            report["ref_segment_end_time"] = None
        
        # Đảm bảo tất cả numpy arrays được chuyển thành list để JSON serialization
        def convert_numpy_to_list(obj):
            """Recursively convert numpy arrays to lists"""
            if isinstance(obj, np.ndarray):
                return obj.tolist()
            elif isinstance(obj, (np.integer, np.floating)):
                return float(obj)
            elif isinstance(obj, dict):
                return {key: convert_numpy_to_list(value) for key, value in obj.items()}
            elif isinstance(obj, list):
                return [convert_numpy_to_list(item) for item in obj]
            else:
                return obj
        
        # In báo cáo ra console (sử dụng report gốc với numpy arrays)
        pretty_print_report(report)
        
        # Convert numpy arrays thành list cho JSON output
        report_for_json = convert_numpy_to_list(report)
        
        # In JSON ra stdout (để API có thể parse)
        print("\n===JSON_OUTPUT===")
        print(json.dumps({
            "success": True,
            "results": report_for_json
        }, ensure_ascii=False, indent=2))
        print("===END_JSON===")
    except Exception as e:
        error_msg = f"Lỗi khi phân tích audio: {str(e)}"
        print(f"[ERROR] {error_msg}")
        import traceback
        traceback.print_exc()
        
        # Luôn trả về JSON error
        print("\n===JSON_OUTPUT===")
        print(json.dumps({
            "success": False,
            "error": error_msg,
            "results": {}
        }, ensure_ascii=False, indent=2))
        print("===END_JSON===")
        sys.exit(1)


if __name__ == "__main__":
    main()
