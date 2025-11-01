import numpy as np
from skimage.graph import route_through_array
from scipy.ndimage import sobel


def find_seamline(left_overlap, right_overlap):
    """
    在重叠区域中找到最优镶嵌线.
    """
    print("正在计算能量图并寻找最优镶嵌线...")
    
    # 1. 计算能量函数（代价）
    if left_overlap.ndim == 3:
        cost_diff = np.sum(np.abs(left_overlap.astype(np.float32) - right_overlap.astype(np.float32)), axis=0)
    else:
        cost_diff = np.abs(left_overlap.astype(np.float32) - right_overlap.astype(np.float32))
    if left_overlap.ndim == 3:
        left_gray = np.mean(left_overlap, axis=0)
        right_gray = np.mean(right_overlap, axis=0)
    else:
        left_gray = left_overlap
        right_gray = right_overlap
        
    cost_grad_left = np.abs(sobel(left_gray, axis=0)) + np.abs(sobel(left_gray, axis=1))
    cost_grad_right = np.abs(sobel(right_gray, axis=0)) + np.abs(sobel(right_gray, axis=1))
    total_cost = cost_diff + 0.3 * cost_grad_left + 0.3 * cost_grad_right
    
    # 2. 寻找最短路径，使用迪杰斯特拉算法
    start_point = (0, np.argmin(total_cost[0, :]))
    end_point = (total_cost.shape[0] - 1, np.argmin(total_cost[-1, :]))
    try:
        indices, weight = route_through_array(total_cost, start_point, end_point, geometric=False, fully_connected=True)
        indices = np.array(indices).T
        path_coords = (indices[0], indices[1])
    except Exception as e:
        print(f"寻找镶嵌线失败: {e}. 将使用简单的垂直线代替。")
        center_col = total_cost.shape[1] // 2
        path_coords = (np.arange(total_cost.shape[0]), np.full(total_cost.shape[0], center_col))

    # 3. 创建决策掩码
    decision_mask = np.zeros(total_cost.shape, dtype=bool)
    for r, c in zip(path_coords[0], path_coords[1]):
        decision_mask[r, :c] = True
        
    print("镶嵌线生成完毕。")
    return decision_mask
