import numpy as np
import cv2
from skimage.graph import route_through_array
from scipy.ndimage import sobel

def find_seamline_hybrid(left_overlap, right_overlap):
    """
    使用混合增强算法寻找最优镶嵌线.
    该算法融合了基于像素能量的方法和基于特征点几何约束的方法.
    """
    print("正在使用混合增强算法寻找镶嵌线...")
    
    # 1. 计算基础能量代价
    if left_overlap.ndim == 3:
        cost_diff = np.sum(np.abs(left_overlap.astype(np.float32) - right_overlap.astype(np.float32)), axis=0)
        left_gray = np.mean(left_overlap, axis=0)
        right_gray = np.mean(right_overlap, axis=0)
    else:
        cost_diff = np.abs(left_overlap.astype(np.float32) - right_overlap.astype(np.float32))
        left_gray = left_overlap
        right_gray = right_overlap
        
    cost_grad_left = np.abs(sobel(left_gray, axis=0)) + np.abs(sobel(left_gray, axis=1))
    cost_grad_right = np.abs(sobel(right_gray, axis=0)) + np.abs(sobel(right_gray, axis=1))
    cost_base = cost_diff + 0.3 * (cost_grad_left + cost_grad_right)

    H, W = left_gray.shape
    left_has_data = left_overlap > 0
    right_has_data = right_overlap > 0

    if left_has_data.ndim == 3:
        left_has_data = np.all(left_has_data, axis=0)
    if right_has_data.ndim == 3:
        right_has_data = np.all(right_has_data, axis=0)

    one_side_only = np.logical_xor(left_has_data, right_has_data)
    penalty_cost = np.where(one_side_only, 1e9, 0)

    # 2. 计算几何代价
    cost_geom = np.zeros((H, W), dtype=np.float32)

    try:
        orb = cv2.ORB_create(nfeatures=1000)
        kp1, des1 = orb.detectAndCompute(left_gray.astype(np.uint8), None)
        kp2, des2 = orb.detectAndCompute(right_gray.astype(np.uint8), None)
        
        if des1 is not None and des2 is not None and len(kp1) > 10 and len(kp2) > 10:
            bf = cv2.BFMatcher(cv2.NORM_HAMMING)
            matches = bf.knnMatch(des1, des2, k=2)

            good = [m for m, n in matches if m.distance < 0.75 * n.distance]

            if len(good) > 10:
                src_pts = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
                dst_pts = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)

                M, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)

                if M is not None:
                    yy, xx = np.indices((H, W))
                    left_coords = np.vstack([xx.ravel(), yy.ravel(), np.ones(W*H)]).T
                    transformed_coords_homogeneous = left_coords @ M.T
                    transformed_coords = transformed_coords_homogeneous[:, :2] / transformed_coords_homogeneous[:, 2, np.newaxis]
                    right_coords_orig = np.vstack([xx.ravel(), yy.ravel()]).T
                    geom_error = np.linalg.norm(transformed_coords - right_coords_orig, axis=1)
                    cost_geom = geom_error.reshape(H, W)
                    print("几何代价计算成功。")

    except Exception as e:
        print(f"计算几何代价失败: {e}. 将仅使用基础能量代价。")

    # 3. 融合代价并寻找最短路径
    cost_base_norm = (cost_base - np.min(cost_base)) / (np.max(cost_base) - np.min(cost_base) + 1e-6)
    if np.any(cost_geom):
        cost_geom_norm = (cost_geom - np.min(cost_geom)) / (np.max(cost_geom) - np.min(cost_geom) + 1e-6)
        total_cost = 0.7 * cost_base_norm + 0.3 * cost_geom_norm
    else:
        total_cost = cost_base_norm

    total_cost += penalty_cost

    start_point = (0, np.argmin(total_cost[0, :]))
    end_point = (total_cost.shape[0] - 1, np.argmin(total_cost[-1, :]))
    
    indices, weight = route_through_array(total_cost, start_point, end_point, geometric=False, fully_connected=True)
    indices = np.array(indices).T
    path_coords = (indices[0], indices[1])

    # 4. 创建决策掩码
    decision_mask = np.zeros(total_cost.shape, dtype=bool)
    for r, c in zip(path_coords[0], path_coords[1]):
        decision_mask[r, :c] = True
        
    print("混合镶嵌线生成完毕。")
    return decision_mask 