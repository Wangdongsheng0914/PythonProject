import pandas as pd
import os

def filter_excel_columns(input_path, output_path, columns_to_keep):
    """
    Reads an Excel file, keeps only the specified columns, and saves the result to a new file.

    Args:
        input_path (str): The path to the input Excel file.
        output_path (str): The path to save the new Excel file.
        columns_to_keep (list): A list of column names to keep.
    """
    try:
        if not os.path.exists(input_path):
            print(f"错误：找不到输入文件 '{input_path}'")
            return

        print(f"正在从 '{input_path}' 读取数据...")
        df = pd.read_excel(input_path)
        
        # Verify that all requested columns exist in the DataFrame
        actual_columns_to_keep = [col for col in columns_to_keep if col in df.columns]
        missing_columns = [col for col in columns_to_keep if col not in df.columns]

        if not actual_columns_to_keep:
            print(f"错误：指定的列均不存在于文件中。请检查列名。")
            return
            
        if missing_columns:
            print(f"警告：以下指定的列在文件中不存在，将被忽略: {', '.join(missing_columns)}")

        # Create a new DataFrame with only the desired columns
        df_filtered = df[actual_columns_to_keep]

        # Save the filtered DataFrame to the new Excel file
        df_filtered.to_excel(output_path, index=False, engine='openpyxl')
        
        print("\n处理完成！")
        print(f"保留的列: {', '.join(actual_columns_to_keep)}")
        print(f"结果已保存至 '{output_path}'")

    except Exception as e:
        print(f"处理过程中发生错误: {e}")

if __name__ == '__main__':
    input_file = 'cars_data_combined.xlsx'
    output_file = 'cars_data_final.xlsx'
    
    # Specify the exact column names you want to keep
    columns_to_retain = [
        '车型',                      # 第一列
        '厂商',                      # 第三列
        '纯电续航里程(km)工信部',     # 第八列
        '充电时间(小时)'             # 第十列
    ]
    
    filter_excel_columns(input_file, output_file, columns_to_retain)
