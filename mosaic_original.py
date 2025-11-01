import numpy as np
from osgeo import gdal
import os

# --- 导入我们自己的模块 ---
from Resample import resample_to_grid_dataset
from Line import find_seamline
from Line_Feature import find_seamline_feature
from Line_Hybrid import find_seamline_hybrid
from Merge import feather_blend

def create_raw_mosaics(left_path, right_path):
    """
    直接对原始影像进行镶嵌，不进行任何匀光和色彩校正。
    此函数会生成三种不同镶嵌线算法的结果以供对比。
    """
    print("--- 步骤 1: 读取影像并对齐网格 ---")
    if not os.path.exists(left_path) or not os.path.exists(right_path):
        print(f"错误: 输入文件未找到. 请检查 {left_path} 和 {right_path} 是否存在。")
        return

    left_ds = gdal.Open(left_path)
    right_ds = gdal.Open(right_path)

    if left_ds is None or right_ds is None:
        print(f"错误: 无法使用GDAL打开一个或多个影像文件。")
        return

    # 使用我们自定义的重采样函数对齐影像网格
    print("正在对右影像进行重采样以对齐网格...")
    warped_right_ds = resample_to_grid_dataset(right_ds, left_ds, resample_alg='cubic')

    left_img = left_ds.ReadAsArray()
    right_img = warped_right_ds.ReadAsArray()
    
    print("--- 步骤 2: 计算几何参数和重叠区域 ---")
    left_gt = left_ds.GetGeoTransform()
    right_gt = warped_right_ds.GetGeoTransform()
    
    # 使用左影像的像素大小作为基准
    canvas_pixel_width = left_gt[1]
    canvas_pixel_height = left_gt[5]

    # 计算最终输出影像的地理范围
    ulx = min(left_gt[0], right_gt[0])
    uly = max(left_gt[3], right_gt[3])
    lrx = max(left_gt[0] + left_ds.RasterXSize * left_gt[1], right_gt[0] + warped_right_ds.RasterXSize * right_gt[1])
    lry = min(left_gt[3] + left_ds.RasterYSize * left_gt[5], right_gt[3] + warped_right_ds.RasterYSize * right_gt[5])

    # 计算输出影像的尺寸 (向上取整以包含所有像素)
    out_cols = int(np.ceil((lrx - ulx) / canvas_pixel_width))
    out_rows = int(np.ceil((uly - lry) / abs(canvas_pixel_height)))

    # 计算左、右影像在输出影像中的像素偏移量
    left_offset_x = int(round((left_gt[0] - ulx) / canvas_pixel_width))
    left_offset_y = int(round((uly - left_gt[3]) / abs(canvas_pixel_height)))
    right_offset_x = int(round((right_gt[0] - ulx) / canvas_pixel_width))
    right_offset_y = int(round((uly - right_gt[3]) / abs(canvas_pixel_height)))

    # 找到重叠区域的精确范围 (在输出影像的画布坐标系下)
    overlap_ulx = max(left_offset_x, right_offset_x)
    overlap_uly = max(left_offset_y, right_offset_y)
    overlap_lrx = min(left_offset_x + left_ds.RasterXSize, right_offset_x + warped_right_ds.RasterXSize)
    overlap_lry = min(left_offset_y + left_ds.RasterYSize, right_offset_y + warped_right_ds.RasterYSize)
    
    overlap_w = overlap_lrx - overlap_ulx
    overlap_h = overlap_lry - overlap_uly

    if overlap_w <= 0 or overlap_h <= 0:
        print("错误：影像之间没有重叠区域。")
        left_ds, right_ds, warped_right_ds = None, None, None
        return

    print(f"重叠区域尺寸: {overlap_w} x {overlap_h} 像素")

    # 从各自影像中提取重叠区的数据
    left_overlap_x_start = overlap_ulx - left_offset_x
    left_overlap_y_start = overlap_uly - left_offset_y
    left_overlap_slice = left_img[:, left_overlap_y_start : left_overlap_y_start + overlap_h, left_overlap_x_start : left_overlap_x_start + overlap_w]

    right_overlap_x_start = overlap_ulx - right_offset_x
    right_overlap_y_start = overlap_uly - right_offset_y
    right_overlap_slice = right_img[:, right_overlap_y_start : right_overlap_y_start + overlap_h, right_overlap_x_start : right_overlap_x_start + overlap_w]

    
    # --- 步骤 3: 生成并保存不同算法的镶嵌结果 ---
    
    algorithms = {
        "pixel_based": (find_seamline, "基于像素能量"),
        "feature_based": (find_seamline_feature, "基于特征点"),
        "hybrid": (find_seamline_hybrid, "混合模式")
    }
    
    # 最终镶嵌图的地理转换参数
    final_gt = (ulx, canvas_pixel_width, 0, uly, 0, canvas_pixel_height)

    for name, (func, desc) in algorithms.items():
        print(f"\n--- 生成方法: {desc} ({name}) ---")
        output_path = f"original_mosaic_raw_{name}.tif"
        
        # 1. 找到镶嵌线
        decision_mask = func(left_overlap_slice, right_overlap_slice)
        
        # 2. 羽化融合
        blended_overlap = feather_blend(left_overlap_slice, right_overlap_slice, decision_mask)
        
        # 3. 构建完整镶嵌图
        final_mosaic = np.zeros((left_ds.RasterCount, out_rows, out_cols), dtype=left_img.dtype)

        # 组合影像：先放右，再放左，这样重叠区被左影像覆盖
        final_mosaic[:, right_offset_y:right_offset_y+warped_right_ds.RasterYSize, right_offset_x:right_offset_x+warped_right_ds.RasterXSize] = right_img
        final_mosaic[:, left_offset_y:left_offset_y+left_ds.RasterYSize, left_offset_x:left_offset_x+left_ds.RasterXSize] = left_img
        
        # 最后将融合好的重叠区放上去，覆盖掉原来的重叠区
        final_mosaic[:, overlap_uly:overlap_uly+overlap_h, overlap_ulx:overlap_ulx+overlap_w] = blended_overlap
        
        # 4. 保存为GeoTiff
        driver = gdal.GetDriverByName('GTiff')
        out_ds = driver.Create(output_path, out_cols, out_rows, left_ds.RasterCount, left_ds.GetRasterBand(1).DataType)
        out_ds.SetGeoTransform(final_gt)
        out_ds.SetProjection(left_ds.GetProjectionRef())
        
        for i in range(left_ds.RasterCount):
            out_ds.GetRasterBand(i + 1).WriteArray(final_mosaic[i])
            out_ds.GetRasterBand(i + 1).SetNoDataValue(0)
            
        out_ds.FlushCache()
        out_ds = None
        print(f"成功保存镶嵌结果: {output_path}")

    # 清理GDAL数据集
    left_ds = None
    right_ds = None
    warped_right_ds = None

if __name__ == '__main__':
    left_image_path = 'left.tif'
    right_image_path = 'right.tif'
    
    print("="*50)
    print("即将对原始影像 'left.tif' 和 'right.tif' 进行镶嵌...")
    print("此过程将不进行匀光和色彩校正，以展示最原始的镶嵌效果。")
    print("="*50)
    
    create_raw_mosaics(left_image_path, right_image_path)
    
    print("\n所有原始影像镶嵌任务完成。") 