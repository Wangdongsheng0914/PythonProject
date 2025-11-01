import numpy as np
from scipy.ndimage import uniform_filter

def uniform_light_correction(image_array, filter_size_factor=0.1):
    """
    对影像进行全局匀光处理.
    """
    if image_array.ndim == 2:
        bands = [image_array]
    elif image_array.ndim == 3:
        bands = [image_array[i] for i in range(image_array.shape[0])]
    else:
        print("不支持的影像维度.")
        return None

    corrected_bands = []
    for band in bands:
        original_dtype = band.dtype
        valid_data_mask = band > 0
        if not np.any(valid_data_mask):
            corrected_bands.append(band)
            continue

        filter_size = int(min(band.shape) * filter_size_factor)
        if filter_size % 2 == 0:
            filter_size += 1

        band_float = band.astype(np.float32)

        sum_filter = uniform_filter(band_float * valid_data_mask, size=filter_size)
        count_filter = uniform_filter(valid_data_mask.astype(float), size=filter_size)
        count_filter = np.where(count_filter > 0, count_filter, 1)
        illumination = sum_filter / count_filter

        mean_intensity = np.mean(band_float[valid_data_mask])
        corrected_band_float = band_float.copy()
        valid_illumination = illumination[valid_data_mask]
        valid_illumination[valid_illumination == 0] = 1e-6
        corrected_band_float[valid_data_mask] = (band_float[valid_data_mask] / valid_illumination) * mean_intensity

        dtype_info = np.iinfo(original_dtype) if np.issubdtype(original_dtype, np.integer) else np.finfo(original_dtype)
        corrected_band_float = np.clip(corrected_band_float, dtype_info.min, dtype_info.max)
        
        corrected_bands.append(corrected_band_float.astype(original_dtype))

    if image_array.ndim == 2:
        return corrected_bands[0]
    else:
        return np.stack(corrected_bands, axis=0) 