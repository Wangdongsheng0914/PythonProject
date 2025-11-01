import numpy as np
from osgeo import gdal# 导入gdal
from Light_Wallis import wallis_filter
from Line import find_seamline
from Line_Feature import find_seamline_feature
from Line_Hybrid import find_seamline_hybrid
from Merge import feather_blend
from Resample import resample_to_grid_dataset


def save_geotiff(output_path, image_array, reference_dataset):
    """
    将NumPy数组保存为GeoTIFF文件.
    """
    driver = gdal.GetDriverByName('GTiff')
    if image_array.ndim == 2:
        bands, rows, cols = 1, image_array.shape[0], image_array.shape[1]
    else:
        bands, rows, cols = image_array.shape

    gdal_type = gdal.GetDataTypeName(reference_dataset.GetRasterBand(1).DataType)

    output_dataset = driver.Create(output_path, cols, rows, bands, gdal.GetDataTypeByName(gdal_type))
    
    output_dataset.SetGeoTransform(reference_dataset.GetGeoTransform())
    output_dataset.SetProjection(reference_dataset.GetProjectionRef())
    
    if bands == 1:
        output_dataset.GetRasterBand(1).WriteArray(image_array)
    else:
        for i in range(bands):
            output_dataset.GetRasterBand(i + 1).WriteArray(image_array[i])
            
    output_dataset.FlushCache()
    output_dataset = None


def get_image_info(image_path):
    """ 读取并打印影像的元数据信息 """
    try:
        dataset = gdal.Open(image_path)
        if dataset is None:
            print(f"无法打开文件: {image_path}")
            return
        
        print(f"--- 影像信息: {image_path} ---")
        num_bands = dataset.RasterCount
        print(f"  - 波段数目: {num_bands}")

        projection = dataset.GetProjectionRef()
        if projection:
            print(f"  - 坐标系 (WKT): {projection}")
        else:
            print("  - 坐标系: 未定义")
        print("----------------------------------")
        
    except Exception as e:
        print(f"读取影像信息时出错: {e}")
    finally:
        if 'dataset' in locals() and dataset is not None:
            dataset = None


def histogram_matching(source_array, reference_array=None, reference_pixels_list=None):
    """
    将源影像的直方图匹配到参考影像或参考像素分布.
    """
    if reference_array is None and reference_pixels_list is None:
        raise ValueError("Either reference_array or reference_pixels_list must be provided.")

    print("正在进行直方图匹配 (已忽略NoData值)...")
    
    original_dtype = source_array.dtype
    original_shape = source_array.shape

    source_3d = source_array if source_array.ndim == 3 else source_array[np.newaxis, ...]
    
    if reference_array is not None:
        ref_3d = reference_array if reference_array.ndim == 3 else reference_array[np.newaxis, ...]

    matched_bands = []
    for i in range(source_3d.shape[0]):
        source_band = source_3d[i]

        source_valid_mask = source_band > 0
        
        if not np.any(source_valid_mask):
            matched_bands.append(source_band)
            continue
            
        source_pixels = source_band[source_valid_mask].ravel()

        if reference_pixels_list:
            ref_pixels = reference_pixels_list[i]
        else:
            ref_band = ref_3d[i]
            ref_valid_mask = ref_band > 0
            ref_pixels = ref_band[ref_valid_mask].ravel()

        if ref_pixels.size == 0:
            matched_bands.append(source_band)
            continue

        s_values, bin_idx, s_counts = np.unique(source_pixels, return_inverse=True, return_counts=True)
        t_values, t_counts = np.unique(ref_pixels, return_counts=True)

        s_quantiles = np.cumsum(s_counts).astype(np.float64) / source_pixels.size
        t_quantiles = np.cumsum(t_counts).astype(np.float64) / ref_pixels.size
        
        interp_t_values = np.interp(s_quantiles, t_quantiles, t_values)

        matched_band = source_band.copy() 
        matched_band[source_valid_mask] = interp_t_values[bin_idx]
        
        matched_bands.append(matched_band)

    matched_3d = np.stack(matched_bands, axis=0)
    
    if len(original_shape) == 2:
        return matched_3d[0].astype(original_dtype)
    else:
        return matched_3d.astype(original_dtype)


def create_custom_mosaic(left_path, right_path):
    """
    执行镶嵌算法，对右侧影像重采样来对齐影像网格
    """
    print("\n--- 步骤 3: 执行自定义镶嵌 ---")
    left_ds = gdal.Open(left_path)
    right_ds = gdal.Open(right_path)

    warped_right_ds = resample_to_grid_dataset(right_ds, left_ds, resample_alg='cubic')

    left_img = left_ds.ReadAsArray()
    right_img = warped_right_ds.ReadAsArray()
    left_gt = left_ds.GetGeoTransform()
    right_gt = warped_right_ds.GetGeoTransform()

    # --- 1. 计算总范围和重叠区 (现在基于对齐后的数据) ---
    canvas_pixel_width = left_gt[1]
    canvas_pixel_height = left_gt[5]

    ulx = min(left_gt[0], right_gt[0])
    uly = max(left_gt[3], right_gt[3])
    lrx = max(left_gt[0] + left_ds.RasterXSize * left_gt[1], right_gt[0] + warped_right_ds.RasterXSize * right_gt[1])
    lry = min(left_gt[3] + left_ds.RasterYSize * left_gt[5], right_gt[3] + warped_right_ds.RasterYSize * right_gt[5])

    out_cols = int((lrx - ulx) / canvas_pixel_width)
    out_rows = int((lry - uly) / canvas_pixel_height)

    left_offset_x = int((left_gt[0] - ulx) / canvas_pixel_width)
    left_offset_y = int((left_gt[3] - uly) / canvas_pixel_height)
    right_offset_x = int((right_gt[0] - ulx) / canvas_pixel_width)
    right_offset_y = int((right_gt[3] - uly) / canvas_pixel_height)

    overlap_ulx = max(left_offset_x, right_offset_x)
    overlap_uly = max(left_offset_y, right_offset_y)
    overlap_lrx = min(left_offset_x + left_ds.RasterXSize, right_offset_x + warped_right_ds.RasterXSize)
    overlap_lry = min(left_offset_y + left_ds.RasterYSize, right_offset_y + warped_right_ds.RasterYSize)
    
    overlap_w = overlap_lrx - overlap_ulx
    overlap_h = overlap_lry - overlap_uly

    if overlap_w <= 0 or overlap_h <= 0:
        print("影像没有重叠，无法进行镶嵌。")
        return

    # --- 2. 提取重叠区数据并生成镶嵌线 ---
    left_overlap_x_start = overlap_ulx - left_offset_x
    left_overlap_y_start = overlap_uly - left_offset_y
    left_overlap_slice = left_img[:, left_overlap_y_start : left_overlap_y_start + overlap_h, left_overlap_x_start : left_overlap_x_start + overlap_w]

    right_overlap_x_start = overlap_ulx - right_offset_x
    right_overlap_y_start = overlap_uly - right_offset_y
    right_overlap_slice = right_img[:, right_overlap_y_start : right_overlap_y_start + overlap_h, right_overlap_x_start : right_overlap_x_start + overlap_w]

    # 方法1：基于像素能量最小化的最短路径算法 (视觉效果优先)
    print("\n--- 生成方法1：基于像素能量的镶嵌 ---")
    decision_mask_1 = find_seamline(left_overlap_slice, right_overlap_slice)
    blended_overlap_1 = feather_blend(left_overlap_slice, right_overlap_slice, decision_mask_1)
    save_mosaic_from_blend("processed_mosaic_custom_pixel_based.tif", left_ds, right_ds, warped_right_ds, blended_overlap_1)

    # 方法2：参考论文的基于特征点匹配的连接点算法 (有缺陷)
    print("\n--- 生成方法2：基于特征点匹配的镶嵌 ---")
    decision_mask_2 = find_seamline_feature(left_overlap_slice, right_overlap_slice)
    blended_overlap_2 = feather_blend(left_overlap_slice, right_overlap_slice, decision_mask_2)
    save_mosaic_from_blend("processed_mosaic_custom_feature_based.tif", left_ds, right_ds, warped_right_ds, blended_overlap_2)

    # 方法3：混合增强算法 (视觉与几何的平衡)
    print("\n--- 生成方法3：混合增强镶嵌 ---")
    decision_mask_3 = find_seamline_hybrid(left_overlap_slice, right_overlap_slice)
    blended_overlap_3 = feather_blend(left_overlap_slice, right_overlap_slice, decision_mask_3)
    save_mosaic_from_blend("processed_mosaic_custom_hybrid.tif", left_ds, right_ds, warped_right_ds, blended_overlap_3)


def save_mosaic_from_blend(output_path, left_ds, right_ds, warped_right_ds, blended_overlap):
    """构建并保存最终的镶嵌图"""
    print(f"正在保存镶嵌结果至: {output_path}")

    left_gt = left_ds.GetGeoTransform()
    right_gt = warped_right_ds.GetGeoTransform()
    left_img = left_ds.ReadAsArray()
    right_img = warped_right_ds.ReadAsArray()

    canvas_pixel_width = left_gt[1]
    canvas_pixel_height = left_gt[5]
    ulx = min(left_gt[0], right_gt[0])
    uly = max(left_gt[3], right_gt[3])
    lrx = max(left_gt[0] + left_ds.RasterXSize * left_gt[1], right_gt[0] + warped_right_ds.RasterXSize * right_gt[1])
    lry = min(left_gt[3] + left_ds.RasterYSize * left_gt[5], right_gt[3] + warped_right_ds.RasterYSize * right_gt[5])
    out_cols = int((lrx - ulx) / canvas_pixel_width)
    out_rows = int((lry - uly) / canvas_pixel_height)
    left_offset_x = int((left_gt[0] - ulx) / canvas_pixel_width)
    left_offset_y = int((left_gt[3] - uly) / canvas_pixel_height)
    right_offset_x = int((right_gt[0] - ulx) / canvas_pixel_width)
    right_offset_y = int((right_gt[3] - uly) / canvas_pixel_height)
    overlap_ulx = max(left_offset_x, right_offset_x)
    overlap_uly = max(left_offset_y, right_offset_y)
    overlap_lrx = min(left_offset_x + left_ds.RasterXSize, right_offset_x + warped_right_ds.RasterXSize)
    overlap_lry = min(left_offset_y + left_ds.RasterYSize, right_offset_y + warped_right_ds.RasterYSize)

    final_mosaic = np.zeros((left_ds.RasterCount, out_rows, out_cols), dtype=left_img.dtype)
    final_mosaic[:, right_offset_y:right_offset_y+warped_right_ds.RasterYSize, right_offset_x:right_offset_x+warped_right_ds.RasterXSize] = right_img
    final_mosaic[:, left_offset_y:left_offset_y+left_ds.RasterYSize, left_offset_x:left_offset_x+left_ds.RasterXSize] = left_img
    final_mosaic[:, overlap_uly:overlap_lry, overlap_ulx:overlap_lrx] = blended_overlap
    final_mosaic = np.where(final_mosaic > 0, final_mosaic, 0)

    driver = gdal.GetDriverByName('GTiff')
    out_ds = driver.Create(output_path, out_cols, out_rows, left_ds.RasterCount, left_ds.GetRasterBand(1).DataType)
    out_ds.SetGeoTransform((ulx, left_gt[1], 0, uly, 0, left_gt[5]))
    out_ds.SetProjection(left_ds.GetProjectionRef())
    for i in range(left_ds.RasterCount):
        out_ds.GetRasterBand(i+1).WriteArray(final_mosaic[i])
        out_ds.GetRasterBand(i+1).SetNoDataValue(0)
    out_ds.FlushCache()
    out_ds = None


if __name__ == '__main__':

    left_image_path = 'left.tif'
    right_image_path = 'right.tif'

    get_image_info(left_image_path)
    get_image_info(right_image_path)

    left_corrected_path = 'left_corrected.tif'
    right_corrected_path = 'right_corrected.tif'
    left_matched_path = 'left_matched.tif'
    right_matched_path = 'right_matched.tif'
    final_mosaic_path = 'mosaic_final.tif'

    # --- 1. 匀光处理 ---
    print("\n--- 步骤 1: 匀光/局部增强处理 ---")

    
    # 全局匀光
    # print("使用全局匀光算法...")
    # left_corrected_image = uniform_light_correction(gdal.Open(left_image_path).ReadAsArray())
    # right_corrected_image = uniform_light_correction(gdal.Open(right_image_path).ReadAsArray())

    # Wallis滤波
    print("使用Wallis滤波算法...")
    left_corrected_image = wallis_filter(gdal.Open(left_image_path).ReadAsArray())
    right_corrected_image = wallis_filter(gdal.Open(right_image_path).ReadAsArray())

    # --- 保存预处理结果 ---
    print("保存预处理结果...")
    left_dataset_ref = gdal.Open(left_image_path)
    if left_corrected_image is not None:
        save_geotiff(left_corrected_path, left_corrected_image, left_dataset_ref)
        print(f"左影像预处理完成，已保存至: {left_corrected_path}")

    right_dataset_ref = gdal.Open(right_image_path)
    if right_corrected_image is not None:
        save_geotiff(right_corrected_path, right_corrected_image, right_dataset_ref)
        print(f"右影像预行处理完成，已保存至: {right_corrected_path}")


    # --- 2. 全局直方图匹配 ---
    if left_corrected_image is not None and right_corrected_image is not None:
        print("\n--- 步骤 2: 创建全局色彩基准并进行匹配 ---")

        left_3d = left_corrected_image if left_corrected_image.ndim == 3 else left_corrected_image[np.newaxis, ...]
        right_3d = right_corrected_image if right_corrected_image.ndim == 3 else right_corrected_image[np.newaxis, ...]
        
        global_ref_pixels_list = []
        for i in range(left_3d.shape[0]):
            left_valid_pixels = left_3d[i][left_3d[i] > 0].ravel()
            right_valid_pixels = right_3d[i][right_3d[i] > 0].ravel()
            global_ref_pixels = np.concatenate((left_valid_pixels, right_valid_pixels))
            global_ref_pixels_list.append(global_ref_pixels)

        print("正在将左影像匹配到全局基准...")
        left_matched_image = histogram_matching(left_corrected_image, reference_pixels_list=global_ref_pixels_list)
        save_geotiff(left_matched_path, left_matched_image, gdal.Open(left_image_path))
        print(f"左影像匹配完成，已保存至: {left_matched_path}")
        
        print("\n正在将右影像匹配到全局基准...")
        right_matched_image = histogram_matching(right_corrected_image, reference_pixels_list=global_ref_pixels_list)
        save_geotiff(right_matched_path, right_matched_image, gdal.Open(right_image_path))
        print(f"右影像匹配完成，已保存至: {right_matched_path}")
    
        # --- 3. 最终影像镶嵌 ---
        create_custom_mosaic(left_matched_path, right_matched_path)

    if 'left_dataset_ref' in locals():
        left_dataset_ref = None
    if 'right_dataset_ref' in locals():
        right_dataset_ref = None

