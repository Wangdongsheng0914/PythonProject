import numpy as np
from scipy.ndimage import distance_transform_edt

def feather_blend(left_image, right_image, decision_mask, blend_width=20):
    """
    使用羽化方法在镶嵌线周围平滑地融合两张影像.
    """
    print(f"正在以 {blend_width} 像素宽度进行羽化融合...")

    # 1. 计算到镶嵌线边界的距离
    left_distance = distance_transform_edt(decision_mask)
    right_distance = distance_transform_edt(~decision_mask)

    # 2. 创建权重掩码
    left_alpha = np.clip(left_distance / blend_width, 0, 1)
    right_alpha = np.clip(right_distance / blend_width, 0, 1)
    total_alpha = left_alpha + right_alpha
    total_alpha[total_alpha == 0] = 1.0
    left_weight = left_alpha / total_alpha
    right_weight = right_alpha / total_alpha

    # 3. 应用权重进行融合
    if left_image.ndim == 3:
        left_weight = np.expand_dims(left_weight, axis=-1)
        right_weight = np.expand_dims(right_weight, axis=-1)
        left_image_hwc = np.moveaxis(left_image, 0, -1)
        right_image_hwc = np.moveaxis(right_image, 0, -1)
        blended_hwc = left_image_hwc * left_weight + right_image_hwc * right_weight
        blended_chw = np.moveaxis(blended_hwc, -1, 0)
        
    else:
        blended_chw = left_image * left_weight + right_image * right_weight
        
    print("羽化融合完成。")
    return np.ceil(blended_chw).astype(left_image.dtype) 