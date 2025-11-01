import numpy as np
from scipy.ndimage import uniform_filter

def wallis_filter(image_array, window_size=51, target_mean=128, target_std=50, c_limit=0.8, b_force=1.0):
    """
    使用Wallis滤波对影像进行局部自适应的匀光和对比度增强.
    """
    print(f"正在使用Wallis滤波进行局部自适应处理 (窗口大小: {window_size})...")

    if image_array.ndim == 2:
        bands = [image_array]
    else:
        bands = [image_array[i] for i in range(image_array.shape[0])]

    processed_bands = []
    for band in bands:
        original_dtype = band.dtype
        band_float = band.astype(np.float32)

        valid_mask = band > 0
        if not np.any(valid_mask):
            processed_bands.append(band)
            continue

        # 1. 计算局部均值 m_x
        sum_filter = uniform_filter(band_float * valid_mask, size=window_size)
        count_filter = uniform_filter(valid_mask.astype(float), size=window_size)
        count_filter = np.where(count_filter > 0, count_filter, 1)
        local_mean = sum_filter / count_filter
        # 2. 计算局部标准差 s_x
        sum_sq_filter = uniform_filter((band_float**2) * valid_mask, size=window_size)
        mean_of_squares = sum_sq_filter / count_filter
        local_var = np.maximum(0, mean_of_squares - local_mean**2)
        local_std = np.sqrt(local_var)
        # 3. 应用Wallis滤波公式
        # g(x,y) = (f(x,y) - m_x) * c * s_d / (c * s_x + (1-c)s_d) + b*m_d + (1-b)m_x

        gain_contrast = target_std / (local_std + 1e-6)
        gain_contrast = np.minimum(gain_contrast, c_limit)

        offset_brightness = b_force * target_mean + (1 - b_force) * local_mean
        processed_band_float = (band_float - local_mean) * gain_contrast + offset_brightness

        processed_band_float = np.where(valid_mask, processed_band_float, 0)

        dtype_info = np.iinfo(original_dtype) if np.issubdtype(original_dtype, np.integer) else np.finfo(original_dtype)
        processed_band_float = np.clip(processed_band_float, dtype_info.min, dtype_info.max)
        
        processed_bands.append(processed_band_float.astype(original_dtype))

    if image_array.ndim == 2:
        return processed_bands[0]
    else:
        return np.stack(processed_bands, axis=0) 