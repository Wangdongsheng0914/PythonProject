try:
    import Image
    import ImageDraw
except:
    from PIL import Image
    from PIL import ImageDraw
import shapefile
import random

# 读取shapefile
r = shapefile.Reader("china.shp")

# 获取数据范围
xdist = r.bbox[2] - r.bbox[0]
ydist = r.bbox[3] - r.bbox[1]

# 根据原始数据的宽高比确定输出图片尺寸
base_width = 800  # 基础宽度
aspect_ratio = xdist / ydist
iwidth = base_width
iheight = int(base_width / aspect_ratio)

print(f"原始数据范围: {xdist:.2f} x {ydist:.2f}")
print(f"宽高比: {aspect_ratio:.2f}")
print(f"输出图片尺寸: {iwidth} x {iheight}")

# 计算缩放比例
xratio = iwidth / xdist
yratio = iheight / ydist

# 创建白色背景图片
img = Image.new("RGB", (iwidth, iheight), "white")
draw = ImageDraw.Draw(img)

# 处理所有多边形
shapes = r.shapes()
print(f"总共有 {len(shapes)} 个多边形")

for i, shape in enumerate(shapes):
    # 为每个多边形生成随机颜色
    fill_color = (
        random.randint(50, 255),   # 红色分量
        random.randint(50, 255),   # 绿色分量
        random.randint(50, 255)    # 蓝色分量
    )
    
    # 边框颜色稍微深一些
    outline_color = (
        max(0, fill_color[0] - 30),
        max(0, fill_color[1] - 30),
        max(0, fill_color[2] - 30)
    )
    
    # 转换坐标
    pixels = []
    for x, y in shape.points:
        px = int(iwidth - ((r.bbox[2] - x) * xratio))
        py = int((r.bbox[3] - y) * yratio)
        pixels.append((px, py))
    
    # 绘制多边形
    if len(pixels) >= 3:  # 确保有足够的点形成多边形
        draw.polygon(pixels, outline=outline_color, fill=fill_color)

# 保存图片
img.save("china_color.png")
print("图片已保存为 china_color.png")