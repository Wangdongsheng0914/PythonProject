import pandas as pd
import os
import re

def filter_data_by_images(excel_path, image_dir, output_path):
    """
    Filters an Excel file to keep only rows for which a corresponding image exists in a directory.

    The matching is done by checking if the '车型' (car model) column in the Excel file
    contains the base name of any image file in the specified directory.

    Args:
        excel_path (str): Path to the input Excel file ('cars_data_final.xlsx').
        image_dir (str): Path to the directory containing car images.
        output_path (str): Path to save the filtered Excel file.
    """
    try:
        # Step 1: Check if input files and directories exist
        if not os.path.exists(excel_path):
            print(f"错误：找不到Excel文件 '{excel_path}'")
            return
        if not os.path.isdir(image_dir):
            print(f"错误：找不到图片目录 '{image_dir}'")
            return

        # Step 2: Get the list of base model names from image files
        print(f"正在从 '{image_dir}' 扫描图片文件...")
        image_files = os.listdir(image_dir)
        # Extract base name by removing the extension
        image_base_names = {os.path.splitext(f)[0] for f in image_files}

        if not image_base_names:
            print("错误：图片目录为空，无法进行匹配。")
            return
        
        print(f"发现 {len(image_base_names)} 个车型的图片。")

        # Step 3: Read the Excel file
        print(f"正在读取Excel文件 '{excel_path}'...")
        df = pd.read_excel(excel_path)
        initial_row_count = len(df)
        print(f"Excel文件包含 {initial_row_count} 行数据。")

        # Step 4: Filter the DataFrame
        # We will create a single regex pattern that looks for any of the base names.
        # This is much more efficient than looping.
        # We also escape any special regex characters in the names for safety.
        print("正在根据图片匹配数据行...")
        pattern = '|'.join([re.escape(name) for name in image_base_names])
        
        # Ensure the '车型' column is treated as string to use .str accessor
        mask = df['车型'].astype(str).str.contains(pattern, na=False)
        
        df_filtered = df[mask]
        final_row_count = len(df_filtered)

        # Step 5: Save the result
        df_filtered.to_excel(output_path, index=False, engine='openpyxl')
        
        print("\n处理完成！")
        print(f"原始行数: {initial_row_count}")
        print(f"保留行数: {final_row_count}")
        print(f"已删除 {initial_row_count - final_row_count} 行没有对应图片的数据。")
        print(f"结果已保存至 '{output_path}'")

    except Exception as e:
        print(f"处理过程中发生错误: {e}")

if __name__ == '__main__':
    input_excel_file = 'cars_data_final.xlsx'
    image_directory = 'D:/cars-images'  # Corrected the typo from cars-image to cars-images
    output_excel_file = 'cars-with-images.xlsx'
    
    filter_data_by_images(input_excel_file, image_directory, output_excel_file)
