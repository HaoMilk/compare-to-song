"""
Module tính điểm đánh giá dựa trên kết quả so sánh hai bài hát.
"""
import numpy as np
from typing import Dict, Any, List


def calculate_scoring(comparison_results: Dict[str, Any]) -> Dict[str, Any]:
    """
    Tính điểm đánh giá dựa trên kết quả so sánh.
    
    Args:
        comparison_results: Dictionary chứa kết quả so sánh từ analyze_notes()
        
    Returns:
        Dictionary chứa điểm số và đánh giá với cấu trúc:
        {
            "overall_score": float (0-100),
            "grade": str (A, B, C, D, F),
            "category_scores": {
                "accuracy": {...},
                "timing": {...},
                "rhythm": {...}
            },
            "suggestions": List[str]
        }
    """
    if "error" in comparison_results:
        return {
            "overall_score": 0,
            "grade": "F",
            "category_scores": {},
            "suggestions": ["Không thể đánh giá do lỗi trong quá trình so sánh."]
        }
    
    # Lấy các metrics từ kết quả so sánh
    matched_notes = comparison_results.get("matched_notes", 0)
    missing_notes = comparison_results.get("missing_notes_count", 0)
    extra_notes = comparison_results.get("extra_notes_count", 0)
    total_ref_notes = matched_notes + missing_notes
    
    match_rate = comparison_results.get("match_rate", 0.0)
    mean_offset_ms = abs(comparison_results.get("mean_offset_ms", 0.0))
    std_offset_ms = comparison_results.get("std_offset_ms", 0.0)
    max_offset_ms = abs(comparison_results.get("max_offset_ms", 0.0))
    
    tempo_ratio_mean = comparison_results.get("tempo_ratio_mean", 1.0)
    tempo_ratio_std = comparison_results.get("tempo_ratio_std", 0.0)
    mean_ioi_error_ms = comparison_results.get("mean_ioi_error_ms", 0.0)
    
    # Đảm bảo các giá trị hợp lệ
    if not isinstance(tempo_ratio_mean, (int, float)) or tempo_ratio_mean <= 0:
        tempo_ratio_mean = 1.0
    if not isinstance(tempo_ratio_std, (int, float)) or tempo_ratio_std < 0:
        tempo_ratio_std = 0.0
    if not isinstance(mean_ioi_error_ms, (int, float)) or mean_ioi_error_ms < 0:
        mean_ioi_error_ms = 0.0
    
    # Tính điểm cho từng category
    
    # 1. Điểm độ chính xác nốt (Accuracy Score) - 0-100
    # Dựa trên match_rate và tỷ lệ nốt thiếu/thừa
    if total_ref_notes == 0:
        accuracy_score = 0.0
    else:
        # Điểm cơ bản từ match_rate (0-70 điểm)
        base_accuracy = match_rate * 70
        
        # Trừ điểm cho nốt thiếu (mỗi nốt thiếu trừ 2 điểm, tối đa -20)
        missing_penalty = min(20, missing_notes * 2)
        
        # Trừ điểm cho nốt thừa (mỗi nốt thừa trừ 0.5 điểm, tối đa -10)
        extra_penalty = min(10, extra_notes * 0.5)
        
        accuracy_score = max(0, base_accuracy - missing_penalty - extra_penalty)
    
    # 2. Điểm độ chính xác thời gian (Timing Score) - 0-100
    # Dựa trên mean_offset_ms và std_offset_ms
    # Lý tưởng: mean_offset_ms < 50ms, std_offset_ms < 100ms
    timing_score = 100.0
    
    # Trừ điểm cho mean_offset_ms
    if mean_offset_ms > 200:
        timing_score -= 40
    elif mean_offset_ms > 100:
        timing_score -= 25
    elif mean_offset_ms > 50:
        timing_score -= 15
    elif mean_offset_ms > 20:
        timing_score -= 5
    
    # Trừ điểm cho std_offset_ms (độ biến thiên)
    if std_offset_ms > 200:
        timing_score -= 30
    elif std_offset_ms > 150:
        timing_score -= 20
    elif std_offset_ms > 100:
        timing_score -= 10
    elif std_offset_ms > 50:
        timing_score -= 5
    
    # Trừ điểm cho max_offset_ms (lệch lớn nhất)
    if max_offset_ms > 500:
        timing_score -= 20
    elif max_offset_ms > 300:
        timing_score -= 10
    elif max_offset_ms > 200:
        timing_score -= 5
    
    timing_score = max(0, timing_score)
    
    # 3. Điểm nhịp độ (Rhythm Score) - 0-100
    # Dựa trên tempo_ratio_mean, tempo_ratio_std và mean_ioi_error_ms
    rhythm_score = 100.0
    
    # Kiểm tra tempo ratio (lý tưởng: 0.97-1.03)
    tempo_deviation = abs(tempo_ratio_mean - 1.0)
    if tempo_deviation > 0.15:
        rhythm_score -= 40
    elif tempo_deviation > 0.10:
        rhythm_score -= 25
    elif tempo_deviation > 0.05:
        rhythm_score -= 15
    elif tempo_deviation > 0.03:
        rhythm_score -= 5
    
    # Trừ điểm cho độ biến thiên tempo (std)
    if tempo_ratio_std > 0.3:
        rhythm_score -= 30
    elif tempo_ratio_std > 0.2:
        rhythm_score -= 20
    elif tempo_ratio_std > 0.1:
        rhythm_score -= 10
    elif tempo_ratio_std > 0.05:
        rhythm_score -= 5
    
    # Trừ điểm cho lỗi IOI
    if mean_ioi_error_ms > 150:
        rhythm_score -= 20
    elif mean_ioi_error_ms > 100:
        rhythm_score -= 15
    elif mean_ioi_error_ms > 50:
        rhythm_score -= 10
    elif mean_ioi_error_ms > 25:
        rhythm_score -= 5
    
    rhythm_score = max(0, rhythm_score)
    
    # Tính điểm tổng thể (weighted average)
    # Trọng số: Accuracy 40%, Timing 35%, Rhythm 25%
    overall_score = (
        accuracy_score * 0.40 +
        timing_score * 0.35 +
        rhythm_score * 0.25
    )
    overall_score = round(overall_score, 1)
    
    # Xác định grade
    if overall_score >= 90:
        grade = "A"
    elif overall_score >= 80:
        grade = "B"
    elif overall_score >= 70:
        grade = "C"
    elif overall_score >= 60:
        grade = "D"
    else:
        grade = "F"
    
    # Tạo gợi ý cải thiện
    suggestions = []
    
    if accuracy_score < 70:
        if missing_notes > 0:
            suggestions.append(f"Bạn đã bỏ sót {missing_notes} nốt. Hãy tập trung vào việc chơi đầy đủ các nốt.")
        if extra_notes > 0:
            suggestions.append(f"Bạn đã chơi thừa {extra_notes} nốt. Hãy chú ý chỉ chơi đúng các nốt trong bài.")
        if match_rate < 0.8:
            suggestions.append("Tỷ lệ khớp nốt còn thấp. Hãy luyện tập để chơi chính xác hơn.")
    
    if timing_score < 70:
        if mean_offset_ms > 100:
            suggestions.append(f"Thời gian chơi nốt lệch trung bình {mean_offset_ms:.1f}ms. Hãy chú ý đến timing.")
        if std_offset_ms > 100:
            suggestions.append("Timing không ổn định. Hãy luyện tập với metronome để cải thiện.")
        if max_offset_ms > 300:
            suggestions.append(f"Có nốt lệch tới {max_offset_ms:.1f}ms. Hãy chú ý đến các nốt khó.")
    
    if rhythm_score < 70:
        tempo_deviation = abs(tempo_ratio_mean - 1.0)
        if tempo_deviation > 0.1:
            if tempo_ratio_mean > 1.0:
                suggestions.append("Bạn đang chơi chậm hơn so với bản gốc. Hãy tăng tốc độ.")
            else:
                suggestions.append("Bạn đang chơi nhanh hơn so với bản gốc. Hãy giảm tốc độ.")
        if tempo_ratio_std > 0.2:
            suggestions.append("Nhịp độ không ổn định. Hãy luyện tập với metronome để giữ nhịp đều.")
        if mean_ioi_error_ms > 100:
            suggestions.append("Khoảng cách giữa các nốt không đều. Hãy chú ý đến nhịp độ.")
    
    if overall_score >= 90:
        suggestions.append("Tuyệt vời! Bạn đã chơi rất tốt. Hãy tiếp tục duy trì!")
    elif overall_score >= 80:
        suggestions.append("Tốt! Bạn đang tiến bộ. Hãy tiếp tục luyện tập để đạt điểm cao hơn.")
    elif not suggestions:
        suggestions.append("Hãy tiếp tục luyện tập để cải thiện kỹ năng của bạn.")
    
    # Tạo category_scores
    category_scores = {
        "accuracy": {
            "score": round(accuracy_score, 1),
            "max_score": 100,
            "match_rate": round(match_rate * 100, 1) if match_rate else 0.0,
            "missing_notes": missing_notes,
            "extra_notes": extra_notes
        },
        "timing": {
            "score": round(timing_score, 1),
            "max_score": 100,
            "mean_offset_ms": round(mean_offset_ms, 1),
            "std_offset_ms": round(std_offset_ms, 1),
            "max_offset_ms": round(max_offset_ms, 1)
        },
        "rhythm": {
            "score": round(rhythm_score, 1),
            "max_score": 100,
            "tempo_ratio": round(tempo_ratio_mean, 3) if tempo_ratio_mean else 1.0,
            "tempo_std": round(tempo_ratio_std, 3) if tempo_ratio_std else 0.0,
            "mean_ioi_error_ms": round(mean_ioi_error_ms, 1) if mean_ioi_error_ms else 0.0
        }
    }
    
    return {
        "overall_score": overall_score,
        "grade": grade,
        "category_scores": category_scores,
        "suggestions": suggestions
    }


def calculate_scoring_from_json(json_path: str) -> Dict[str, Any]:
    """
    Tính điểm đánh giá từ file JSON kết quả so sánh.
    
    Args:
        json_path: Đường dẫn đến file JSON chứa kết quả so sánh
        
    Returns:
        Dictionary chứa điểm số và đánh giá
    """
    import json
    
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # Lấy results từ JSON
    results = data.get("results", {})
    
    return calculate_scoring(results)


if __name__ == "__main__":
    # Test với file JSON mẫu
    import sys
    import os
    
    if len(sys.argv) > 1:
        json_path = sys.argv[1]
    else:
        # Mặc định dùng file trong thư mục results
        json_path = os.path.join(os.path.dirname(__file__), "results", "ket_qua_so_sanh.json")
    
    if os.path.exists(json_path):
        scoring = calculate_scoring_from_json(json_path)
        
        print("\n" + "="*60)
        print("KẾT QUẢ ĐÁNH GIÁ")
        print("="*60)
        print(f"\nĐiểm tổng thể: {scoring['overall_score']}/100")
        print(f"Hạng: {scoring['grade']}")
        
        print("\n--- Điểm từng hạng mục ---")
        for category, scores in scoring['category_scores'].items():
            print(f"\n{category.upper()}:")
            for key, value in scores.items():
                print(f"  {key}: {value}")
        
        print("\n--- Gợi ý cải thiện ---")
        for i, suggestion in enumerate(scoring['suggestions'], 1):
            print(f"{i}. {suggestion}")
        
        print("\n" + "="*60)
        
        # In JSON output
        import json
        print("\n===JSON_OUTPUT===")
        print(json.dumps(scoring, ensure_ascii=False, indent=2))
        print("===END_JSON===")
    else:
        print(f"❌ Không tìm thấy file: {json_path}")

