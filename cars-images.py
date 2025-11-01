import os
import re
import requests
from bs4 import BeautifulSoup
import json
from PIL import Image
from io import BytesIO
import time
import random
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter


def get_session():
    headers = {
        'pragma': 'no-cache',
        'accept-language': 'zh-CN,zh;q=0.9',
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/75.0.3770.142 Safari/537.36',
        'accept': '*/*',
        'cache-control': 'no-cache',
        'authority': 'www.dongchedi.com'
    }
    session = requests.Session()
    retry = Retry(
        total=5,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=10, pool_maxsize=10)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update(headers)
    return session


def sanitize(filename):
    return re.sub(r'[\\/:*?"<>|]', '_', filename)

def is_logo_like(img_url, alt_str=None):
    """判定url或alt字符串是否明显为logo或图标"""
    logo_kw = ['logo','标志','icon','site-logo','mark','avatar','品牌','emblem','徽标']
    target = (img_url or '').lower() + ' ' + ((alt_str or '').lower())
    return any(kw in target for kw in logo_kw)

def is_car_shape_image(img_stream):
    # 用 PIL 图片尺寸过滤: LOGO 常方形/极小，主图常横幅大尺寸
    try:
        img = Image.open(BytesIO(img_stream))
        w, h = img.size
        # LOGO极端尺寸/正方居多、主图常横大于竖且像素较大
        if min(w, h) < 50:
            return False
        if w > h and w/h > 1.35 and w > 160 and h > 80:
            return True
        # 再宽高差不大时优先过滤掉偏方、偏小
        if w > 120 and h > 60 and abs(w-h)/max(w,h) > 0.15:
            return True
    except Exception:
        pass
    return False

def get_best_car_image(session, img_candidates):
    # 为每个图片尝试简单排除LOGO，然后用PIL过滤
    for img in img_candidates:
        url = img.get('url') or img.get('original_url') or img.get('image_url') or img.get('src')
        alt = img.get('alt','')
        if not url:
            continue
        ext = url.split('?')[0].lower().split('.')[-1]
        if ext not in ['jpg','jpeg','png','webp']:
            continue
        if is_logo_like(url, alt):
            continue
        # 下载一部分图片流做尺寸判定
        try:
            resp = session.get(url if url.startswith('http') else ('https:' + url if url.startswith('//') else url), timeout=10)
            resp.raise_for_status()
            img_stream = resp.content
            if is_car_shape_image(img_stream):
                return url
        except Exception as e:
            # 添加更详细的日志以帮助调试
            print(f"      下载图片片段失败: {url}, 错误: {e}")
            continue
    return None


def download_images(txt_path='D:/234.txt', save_dir='D:/cars-images', start_index=0):
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    session = get_session()
    with open(txt_path, 'r', encoding='utf-8') as f:
        lines = [line.strip() for line in f if line.strip()]

    print(f'读取到车型数据 {len(lines)} 条')

    if start_index > 0 and start_index < len(lines):
        lines = lines[start_index:]
        print(f'从第 {start_index + 1} 条数据开始处理，剩余 {len(lines)} 条')

    for idx, carid in enumerate(lines, start=start_index + 1):
        # 增加随机延迟，模拟人类行为
        time.sleep(random.uniform(1, 2))
        
        if carid.startswith('/'):
            detail_url = 'https://www.dongchedi.com' + carid
        else:
            detail_url = f'https://www.dongchedi.com/auto/series/{carid}'
        try:
            resp = session.get(detail_url, timeout=20)
            resp.raise_for_status()
        except Exception as e:
            print(f"[{idx}] 获取车型页面失败: {detail_url}，错误: {e}")
            continue
        
        soup = BeautifulSoup(resp.text, 'lxml')
        
        # 1. 先从 window.__INITIAL_STATE__ 中解析数据
        initial_state = None
        img_candidates = []
        name = None
        match = re.search(r'window.__INITIAL_STATE__\s*=\s*({.*?});</script>', resp.text, re.S)
        if match:
            try:
                initial_state = json.loads(match.group(1))
                series_detail = initial_state.get('autoSeriesDetail', {})
                
                # 优先从 __INITIAL_STATE__ 获取车型名称
                if series_detail.get('seriesName'):
                    name = series_detail['seriesName']
                
                # 提取图片
                for k in ['carSeriesPics', 'carSeriesMainPics', 'carImages']:
                    ls = series_detail.get(k)
                    if ls and isinstance(ls, list):
                        img_candidates.extend(ls)
                for k in ['bannerImage', 'coverImage', 'cover']:
                    val = series_detail.get(k)
                    if val and isinstance(val, str):
                        img_candidates.append({'url': val, 'alt': k})
            except Exception:
                pass

        # 如果 __INITIAL_STATE__ 中没有名称，再回退到从 title/meta 标签提取
        if not name:
            meta_title = soup.find("meta", property="og:title")
            if meta_title and meta_title.has_attr('content'):
                raw_title = meta_title["content"].strip()
                m = re.search(r'【([^】]+)】', raw_title)
                if m:
                    name = m.group(1)
                else:
                    name = raw_title.split(' ')[0]
        if not name:
            title_tag = soup.find("title")
            if title_tag:
                raw_title = title_tag.text.strip()
                m = re.search(r'【([^】]+)】', raw_title)
                if m:
                    name = m.group(1)
                else:
                    name = raw_title.split(' ')[0]
        if not name:
            name = str(carid)

        # fallback: 如果 __INITIAL_STATE__ 失败, 抓页面所有img标签src
        if not img_candidates:
            for img_tag in soup.find_all('img'):
                src = img_tag.get('src','')
                alt = img_tag.get('alt','')
                if src:
                    img_candidates.append({'url': src, 'alt': alt})

        # 核心：找最优车辆外观图
        img_url = get_best_car_image(session, img_candidates)
        if not img_url:
            print(f"[{idx}] 未找到图片: {name}, {detail_url}")
            continue
        img_ext = os.path.splitext(img_url.split('?')[0])[1]
        if not img_ext: img_ext = '.jpg'
        filename = sanitize(name) + img_ext
        save_path = os.path.join(save_dir, filename)
        if os.path.exists(save_path):
            print(f'[{idx}] 已存在: {filename}, 跳过')
            continue
        try:
            img_resp = session.get(img_url if img_url.startswith('http') else ('https:' + img_url if img_url.startswith('//') else img_url), timeout=20)
            img_resp.raise_for_status()
            with open(save_path, 'wb') as fimg:
                fimg.write(img_resp.content)
            print(f'[{idx}] 已保存: {filename}')
        except Exception as img_e:
            print(f'[{idx}] 图片下载失败: {img_url} -> {filename}, 错误: {img_e}')


def main():
    # 从第601个开始，所以start_index是600
    download_images('D:/234.txt', 'D:/cars-images', start_index=600)


if __name__ == '__main__':
    main()
