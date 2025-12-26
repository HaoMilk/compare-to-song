"""
Test script để kiểm tra logic phân tích nốt nhạc
"""
import numpy as np
import sys
from compare_two_song import analyze_notes, dtw_align_onsets, dtw_align_onsets_subsequence

def test_case_1_perfect_match():
    """Test case 1: Ref và perf giống nhau hoàn toàn"""
    print("\n" + "="*60)
    print("TEST CASE 1: Perfect Match")
    print("="*60)
    
    ref_times = np.array([0.0, 0.5, 1.0, 1.5, 2.0])
    perf_times = np.array([0.0, 0.5, 1.0, 1.5, 2.0])
    
    path, _ = dtw_align_onsets(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.08)
    
    print(f"Ref times: {ref_times}")
    print(f"Perf times: {perf_times}")
    print(f"DTW path length: {len(path)}")
    print(f"\nResults:")
    print(f"  - Matched notes: {report.get('matched_notes', 0)}")
    print(f"  - Missing notes: {report.get('missing_notes_count', 0)}")
    print(f"  - Extra notes: {report.get('extra_notes_count', 0)}")
    print(f"  - Match rate: {report.get('match_rate', 0)*100:.1f}%")
    print(f"  - Mean offset: {report.get('mean_offset_ms', 0):.2f} ms")
    
    # Kiểm tra kết quả mong đợi
    assert report.get('matched_notes', 0) == 5, f"Expected 5 matched notes, got {report.get('matched_notes', 0)}"
    assert report.get('missing_notes_count', 0) == 0, f"Expected 0 missing notes"
    assert report.get('extra_notes_count', 0) == 0, f"Expected 0 extra notes"
    assert abs(report.get('mean_offset_ms', 0)) < 1.0, f"Expected mean offset < 1ms"
    print("✅ TEST CASE 1 PASSED")


def test_case_2_missing_notes():
    """Test case 2: Perf thiếu một số nốt"""
    print("\n" + "="*60)
    print("TEST CASE 2: Missing Notes")
    print("="*60)
    
    ref_times = np.array([0.0, 0.5, 1.0, 1.5, 2.0])
    perf_times = np.array([0.0, 0.5, 1.5, 2.0])  # Thiếu nốt ở 1.0
    
    path, _ = dtw_align_onsets(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.08)
    
    print(f"Ref times: {ref_times}")
    print(f"Perf times: {perf_times}")
    print(f"\nResults:")
    print(f"  - Matched notes: {report.get('matched_notes', 0)}")
    print(f"  - Missing notes: {report.get('missing_notes_count', 0)}")
    print(f"  - Extra notes: {report.get('extra_notes_count', 0)}")
    print(f"  - Match rate: {report.get('match_rate', 0)*100:.1f}%")
    if len(report.get('missing_notes_ref_times', [])) > 0:
        print(f"  - Missing note times: {report.get('missing_notes_ref_times', [])}")
    
    # Kiểm tra kết quả mong đợi
    assert report.get('matched_notes', 0) == 4, f"Expected 4 matched notes, got {report.get('matched_notes', 0)}"
    assert report.get('missing_notes_count', 0) == 1, f"Expected 1 missing note, got {report.get('missing_notes_count', 0)}"
    print("✅ TEST CASE 2 PASSED")


def test_case_3_extra_notes():
    """Test case 3: Perf có thêm nốt thừa"""
    print("\n" + "="*60)
    print("TEST CASE 3: Extra Notes")
    print("="*60)
    
    ref_times = np.array([0.0, 0.5, 1.0, 1.5])
    perf_times = np.array([0.0, 0.5, 0.75, 1.0, 1.5])  # Thêm nốt ở 0.75
    
    path, _ = dtw_align_onsets(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.08)
    
    print(f"Ref times: {ref_times}")
    print(f"Perf times: {perf_times}")
    print(f"\nResults:")
    print(f"  - Matched notes: {report.get('matched_notes', 0)}")
    print(f"  - Missing notes: {report.get('missing_notes_count', 0)}")
    print(f"  - Extra notes: {report.get('extra_notes_count', 0)}")
    print(f"  - Match rate: {report.get('match_rate', 0)*100:.1f}%")
    if len(report.get('extra_notes_perf_times', [])) > 0:
        print(f"  - Extra note times: {report.get('extra_notes_perf_times', [])}")
    
    # Kiểm tra kết quả mong đợi
    assert report.get('matched_notes', 0) == 4, f"Expected 4 matched notes, got {report.get('matched_notes', 0)}"
    assert report.get('extra_notes_count', 0) >= 1, f"Expected at least 1 extra note, got {report.get('extra_notes_count', 0)}"
    print("✅ TEST CASE 3 PASSED")


def test_case_4_timing_offset():
    """Test case 4: Perf có timing offset nhỏ"""
    print("\n" + "="*60)
    print("TEST CASE 4: Timing Offset")
    print("="*60)
    
    ref_times = np.array([0.0, 0.5, 1.0, 1.5, 2.0])
    perf_times = np.array([0.05, 0.55, 1.05, 1.55, 2.05])  # Lệch 50ms
    
    path, _ = dtw_align_onsets(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.08)
    
    print(f"Ref times: {ref_times}")
    print(f"Perf times: {perf_times}")
    print(f"\nResults:")
    print(f"  - Matched notes: {report.get('matched_notes', 0)}")
    print(f"  - Mean offset: {report.get('mean_offset_ms', 0):.2f} ms")
    print(f"  - Std offset: {report.get('std_offset_ms', 0):.2f} ms")
    
    # Kiểm tra kết quả mong đợi
    mean_offset = abs(report.get('mean_offset_ms', 0))
    assert 45 < mean_offset < 55, f"Expected mean offset ~50ms, got {mean_offset:.2f}ms"
    print("✅ TEST CASE 4 PASSED")


def test_case_5_one_to_one_mapping():
    """Test case 5: Kiểm tra one-to-one mapping khi có nhiều matches"""
    print("\n" + "="*60)
    print("TEST CASE 5: One-to-One Mapping")
    print("="*60)
    
    # Tạo trường hợp một perf note có thể match với nhiều ref notes
    ref_times = np.array([0.0, 0.5, 1.0])
    perf_times = np.array([0.25, 0.75])  # Mỗi perf note ở giữa 2 ref notes
    
    path, _ = dtw_align_onsets(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.3)  # Window lớn để có nhiều matches
    
    print(f"Ref times: {ref_times}")
    print(f"Perf times: {perf_times}")
    print(f"DTW path: {path}")
    print(f"\nResults:")
    print(f"  - Matched notes: {report.get('matched_notes', 0)}")
    print(f"  - Missing notes: {report.get('missing_notes_count', 0)}")
    print(f"  - Extra notes: {report.get('extra_notes_count', 0)}")
    
    # Kiểm tra: số matched notes không được vượt quá min(len(ref), len(perf))
    matched = report.get('matched_notes', 0)
    assert matched <= min(len(ref_times), len(perf_times)), \
        f"Matched notes ({matched}) should not exceed min({len(ref_times)}, {len(perf_times)})"
    print("✅ TEST CASE 5 PASSED")


def test_case_6_subsequence_dtw():
    """Test case 6: Subsequence DTW khi perf ngắn hơn ref"""
    print("\n" + "="*60)
    print("TEST CASE 6: Subsequence DTW")
    print("="*60)
    
    ref_times = np.array([0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0])
    perf_times = np.array([0.0, 0.5, 1.0, 1.5])  # Chỉ chơi một phần
    
    path, _ = dtw_align_onsets_subsequence(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.08)
    
    print(f"Ref times: {ref_times}")
    print(f"Perf times: {perf_times}")
    print(f"DTW path length: {len(path)}")
    print(f"\nResults:")
    print(f"  - Matched notes: {report.get('matched_notes', 0)}")
    print(f"  - Missing notes: {report.get('missing_notes_count', 0)}")
    print(f"  - Match rate: {report.get('match_rate', 0)*100:.1f}%")
    print(f"  - Ref compare range: {report.get('ref_compare_start_time', 0):.2f}s - {report.get('ref_compare_end_time', 0):.2f}s")
    
    # Kiểm tra: match rate chỉ tính trong khoảng được so sánh
    ref_start = report.get('ref_compare_start_time', 0)
    ref_end = report.get('ref_compare_end_time', 0)
    assert ref_end <= ref_times[-1], "Compare end should not exceed ref duration"
    print("✅ TEST CASE 6 PASSED")


def test_case_7_edge_case_empty():
    """Test case 7: Edge case - empty inputs"""
    print("\n" + "="*60)
    print("TEST CASE 7: Edge Cases")
    print("="*60)
    
    # Test với empty perf
    ref_times = np.array([0.0, 0.5, 1.0])
    perf_times = np.array([])
    
    path, _ = dtw_align_onsets(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.08)
    
    assert "error" in report, "Should return error for empty perf"
    print("✅ Empty perf handled correctly")
    
    # Test với empty ref
    ref_times = np.array([])
    perf_times = np.array([0.0, 0.5])
    
    path, _ = dtw_align_onsets(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.08)
    
    assert "error" in report, "Should return error for empty ref"
    print("✅ Empty ref handled correctly")
    print("✅ TEST CASE 7 PASSED")


def main():
    """Chạy tất cả test cases"""
    print("\n" + "="*60)
    print("KIỂM TRA LOGIC PHÂN TÍCH NỐT NHẠC")
    print("="*60)
    
    try:
        test_case_1_perfect_match()
        test_case_2_missing_notes()
        test_case_3_extra_notes()
        test_case_4_timing_offset()
        test_case_5_one_to_one_mapping()
        test_case_6_subsequence_dtw()
        test_case_7_edge_case_empty()
        
        print("\n" + "="*60)
        print("✅ TẤT CẢ TEST CASES ĐÃ PASS!")
        print("="*60)
        return 0
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())


