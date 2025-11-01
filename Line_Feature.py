import numpy as np
import cv2

def find_seamline_feature(left_overlap, right_overlap):
    """
    在重叠区域中通过特征点匹配找到镶嵌线.
    """
    print("正在使用特征点匹配寻找镶嵌线...")

    # 1. 准备影像
    if left_overlap.ndim == 3:
        left_gray = cv2.cvtColor(np.moveaxis(left_overlap, 0, -1), cv2.COLOR_RGB2GRAY).astype(np.uint8)
        right_gray = cv2.cvtColor(np.moveaxis(right_overlap, 0, -1), cv2.COLOR_RGB2GRAY).astype(np.uint8)
    else:
        left_gray = left_overlap.astype(np.uint8)
        right_gray = right_overlap.astype(np.uint8)

    H, W = left_gray.shape

    try:
        # 2. 特征点检测与匹配
        orb = cv2.ORB_create(nfeatures=1000)
        kp1, des1 = orb.detectAndCompute(left_gray, None)
        kp2, des2 = orb.detectAndCompute(right_gray, None)

        if des1 is None or des2 is None or len(kp1) < 2 or len(kp2) < 2:
            raise ValueError("特征点不足，无法进行匹配。")

        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        matches = bf.match(des1, des2)

        matches = sorted(matches, key=lambda x: x.distance)
        good_matches = matches[:min(50, int(len(matches) * 0.3))]

        if len(good_matches) < 2:
            raise ValueError("可靠的匹配点不足。")

        # 3. 构建和优化镶嵌线路径

        points1 = np.float32([kp1[m.queryIdx].pt for m in good_matches])
        points2 = np.float32([kp2[m.trainIdx].pt for m in good_matches])
        

        path_points = (points1 + points2) / 2.0


        if len(path_points) > 0:
            path_points = path_points[np.argsort(path_points[:, 1])]

        if len(path_points) == 0 or path_points[0, 1] > 0:
            start_point = np.array([[W / 2, 0]])
            if len(path_points) > 0:
                path_points = np.concatenate((start_point, path_points), axis=0)
            else:
                path_points = start_point
        
        if path_points[-1, 1] < H - 1:
            end_point = np.array([[W / 2, H - 1]])
            path_points = np.concatenate((path_points, end_point), axis=0)
        
        # 4. 创建初始决策掩码

        seam_path_x = np.interp(np.arange(H), path_points[:, 1], path_points[:, 0]).astype(int)
        

        initial_decision_mask = np.zeros((H, W), dtype=bool)
        rows_idx = np.arange(H)
        cols_idx = np.arange(W)
        initial_decision_mask[rows_idx[:, np.newaxis], cols_idx] = cols_idx < seam_path_x[:, np.newaxis]

        # 5. 关键优化：修正镶嵌线以避开无效数据（黑色）区域
        left_valid_mask = left_gray > 0
        right_valid_mask = right_gray > 0
        corrected_mask = initial_decision_mask.copy()
        force_take_from_right = (corrected_mask == True) & (left_valid_mask == False)
        corrected_mask[force_take_from_right] = False
        force_take_from_left = (corrected_mask == False) & (right_valid_mask == False)
        corrected_mask[force_take_from_left] = True
        
        decision_mask = corrected_mask

    except Exception as e:
        print(f"特征匹配生成镶嵌线失败: {e}. 将使用简单的垂直线代替。")
        decision_mask = np.zeros((H, W), dtype=bool)
        center_col = W // 2
        decision_mask[:, :center_col] = True

    print("特征点镶嵌线生成完毕。")
    return decision_mask 