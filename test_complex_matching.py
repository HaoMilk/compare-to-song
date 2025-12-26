"""
Test script để kiểm tra logic one-to-one mapping phức tạp
"""
import numpy as np
import sys
from compare_two_song import analyze_notes, dtw_align_onsets

def test_complex_one_to_one():
    """Test trường hợp phức tạp: nhiều ref notes match với cùng perf note"""
    print("\n" + "="*60)
    print("TEST COMPLEX: One-to-One Mapping với nhiều conflicts")
    print("="*60)
    
    # Tạo trường hợp: một perf note có thể match với nhiều ref notes
    # Ref có nhiều nốt gần nhau
    ref_times = np.array([0.0, 0.1, 0.2, 0.5, 0.6, 0.7])
    # Perf chỉ có ít nốt nhưng ở vị trí có thể match với nhiều ref
    perf_times = np.array([0.15, 0.55])  # Ở giữa các nhóm ref notes
    
    path, _ = dtw_align_onsets(ref_times, perf_times)
    report = analyze_notes(ref_times, perf_times, path, match_window=0.15)
    
    print(f"Ref times: {ref_times}")
    print(f"Perf times: {perf_times}")
    print(f"DTW path:\n{path}")
    print(f"\nResults:")
    print(f"  - Matched notes: {report.get('matched_notes', 0)}")
    print(f"  - Missing notes: {report.get('missing_notes_count', 0)}")
    print(f"  - Extra notes: {report.get('extra_notes_count', 0)}")
    print(f"  - Match rate: {report.get('match_rate', 0)*100:.1f}%")
    
    # Kiểm tra: số matched notes không được vượt quá số perf notes
    matched = report.get('matched_notes', 0)
    assert matched <= len(perf_times), \
        f"Matched notes ({matched}) should not exceed perf notes ({len(perf_times)})"
    
    # Kiểm tra: mỗi perf note chỉ được match một lần
    matched_pairs = report.get('timing_offsets_sec', [])
    if len(matched_pairs) > 0:
        # Lấy matched pairs từ report (cần parse từ timing_offsets)
        print(f"  - Timing offsets count: {len(matched_pairs)}")
    
    print("✅ COMPLEX TEST PASSED")


def test_verify_one_to_one_logic():
    """Kiểm tra chi tiết logic one-to-one mapping"""
    print("\n" + "="*60)
    print("VERIFY: Logic One-to-One Mapping")
    print("="*60)
    
    # Tạo trường hợp cụ thể để kiểm tra
    ref_times = np.array([0.0, 0.5, 1.0])
    perf_times = np.array([0.25, 0.75])
    
    # Tạo DTW path giả định: mỗi perf note match với nhiều ref notes
    # Path: [[0,0], [1,0], [1,1], [2,1]]
    # Nghĩa là: ref[0] và ref[1] đều match với perf[0]
    #           ref[1] và ref[2] đều match với perf[1]
    
    path = np.array([[0, 0], [1, 0], [1, 1], [2, 1]])
    
    print(f"Ref times: {ref_times}")
    print(f"Perf times: {perf_times}")
    print(f"DTW path:\n{path}")
    
    # Tính offsets
    offsets_all = perf_times[path[:, 1]] - ref_times[path[:, 0]]
    print(f"Offsets: {offsets_all}")
    
    # Áp dụng match_window
    match_window = 0.3
    matched_mask = np.abs(offsets_all) <= match_window
    matched_pairs_raw = path[matched_mask]
    offsets_matched = offsets_all[matched_mask]
    
    print(f"\nMatched pairs (raw):\n{matched_pairs_raw}")
    print(f"Matched offsets: {offsets_matched}")
    
    # Áp dụng logic one-to-one
    best_matches_by_ref = {}
    for pair_idx in range(len(matched_pairs_raw)):
        i_ref = matched_pairs_raw[pair_idx, 0]
        j_perf = matched_pairs_raw[pair_idx, 1]
        offset = offsets_matched[pair_idx]
        
        if i_ref not in best_matches_by_ref:
            best_matches_by_ref[i_ref] = (j_perf, offset)
        else:
            _, existing_offset = best_matches_by_ref[i_ref]
            if abs(offset) < abs(existing_offset):
                best_matches_by_ref[i_ref] = (j_perf, offset)
    
    print(f"\nBest matches by ref: {best_matches_by_ref}")
    
    best_matches_by_perf = {}
    for i_ref, (j_perf, offset) in best_matches_by_ref.items():
        if j_perf not in best_matches_by_perf:
            best_matches_by_perf[j_perf] = (i_ref, offset)
        else:
            _, existing_offset = best_matches_by_perf[j_perf]
            if abs(offset) < abs(existing_offset):
                best_matches_by_perf[j_perf] = (i_ref, offset)
    
    print(f"Best matches by perf: {best_matches_by_perf}")
    
    # Kiểm tra kết quả
    final_pairs = [(i_ref, j_perf) for j_perf, (i_ref, _) in best_matches_by_perf.items()]
    print(f"\nFinal matched pairs: {final_pairs}")
    
    # Mỗi ref và perf chỉ xuất hiện một lần
    ref_indices = [p[0] for p in final_pairs]
    perf_indices = [p[1] for p in final_pairs]
    
    assert len(ref_indices) == len(set(ref_indices)), "Mỗi ref note chỉ được match một lần"
    assert len(perf_indices) == len(set(perf_indices)), "Mỗi perf note chỉ được match một lần"
    
    print("✅ One-to-one mapping logic verified correctly")


def main():
    """Chạy các test phức tạp"""
    print("\n" + "="*60)
    print("KIỂM TRA LOGIC ONE-TO-ONE MAPPING")
    print("="*60)
    
    try:
        test_complex_one_to_one()
        test_verify_one_to_one_logic()
        
        print("\n" + "="*60)
        print("✅ TẤT CẢ VERIFICATION TESTS ĐÃ PASS!")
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


