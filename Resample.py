import numpy as np
from osgeo import gdal
from scipy.ndimage import map_coordinates

def resample_to_grid_dataset(source_ds, target_ds, resample_alg='cubic'):
    """
    使用自定义算法将源影像重采样到目标影像的网格，参考gdal中的重采样算法
    """
    print(f"正在使用自定义 '{resample_alg}' 算法重采样...")

    # 1. 提取源和目标的地理参考信息
    src_gt = source_ds.GetGeoTransform()
    src_proj = source_ds.GetProjectionRef()
    src_array = source_ds.ReadAsArray()
    src_dtype = source_ds.GetRasterBand(1).DataType
    num_bands = source_ds.RasterCount

    tgt_pixel_width = target_ds.GetGeoTransform()[1]
    tgt_pixel_height = target_ds.GetGeoTransform()[5]

    # 2. 定义输出影像的地理参考和尺寸
    out_gt = (src_gt[0], tgt_pixel_width, src_gt[2], 
              src_gt[3], src_gt[4], tgt_pixel_height)

    src_lr_x = src_gt[0] + source_ds.RasterXSize * src_gt[1]
    src_lr_y = src_gt[3] + source_ds.RasterYSize * src_gt[5]
    out_cols = int(np.ceil(abs((src_lr_x - src_gt[0]) / tgt_pixel_width)))
    out_rows = int(np.ceil(abs((src_lr_y - src_gt[3]) / tgt_pixel_height)))
    # 3. 创建新网格的坐标，并将其变换回源影像的像素坐标系
    out_rows_indices, out_cols_indices = np.indices((out_rows, out_cols))
    out_geo_x = out_gt[0] + out_cols_indices * out_gt[1]
    out_geo_y = out_gt[3] + out_rows_indices * out_gt[5]
    D = src_gt[1] * src_gt[5] - src_gt[2] * src_gt[4]
    if D == 0:
        raise RuntimeError("源影像的地理变换矩阵是奇异的，无法计算逆矩阵。")
    inv_D = 1.0 / D
    src_p = inv_D * (src_gt[5] * (out_geo_x - src_gt[0]) - src_gt[2] * (out_geo_y - src_gt[3]))
    src_l = inv_D * (-src_gt[4] * (out_geo_x - src_gt[0]) + src_gt[1] * (out_geo_y - src_gt[3]))
    # 4. 使用scipy进行插值
    coords = np.array([src_l.ravel(), src_p.ravel()])
    alg_map = {'cubic': 3, 'linear': 1, 'nearest': 0}
    order = alg_map.get(resample_alg, 3)
    if num_bands > 1:
        resampled_bands = []
        for i in range(num_bands):
            resampled_band_flat = map_coordinates(src_array[i], coords, order=order, cval=0, prefilter=(order > 1))
            resampled_bands.append(resampled_band_flat.reshape(out_rows, out_cols))
        resampled_array = np.stack(resampled_bands, axis=0)
    else:
        resampled_flat = map_coordinates(src_array, coords, order=order, cval=0, prefilter=(order > 1))
        resampled_array = resampled_flat.reshape((1, out_rows, out_cols))
    # 5. 创建并返回一个新的GDAL内存数据集
    mem_driver = gdal.GetDriverByName('MEM')
    out_ds = mem_driver.Create('', out_cols, out_rows, num_bands, src_dtype)
    out_ds.SetGeoTransform(out_gt)
    out_ds.SetProjection(src_proj)
    for i in range(num_bands):
        out_ds.GetRasterBand(i+1).WriteArray(resampled_array[i])
        out_ds.GetRasterBand(i+1).SetNoDataValue(0)
    print("自定义重采样完成。")
    return out_ds 