import pandas as pd
import os

def merge_and_transpose_excel_sheets(input_path, output_path):
    """
    Reads an Excel file, transposes each sheet, and merges them into a single sheet in a new file.

    In each source sheet, it's assumed:
    - Column A contains parameter names (e.g., '厂商', '能源类型').
    - Row 1 contains entity names (e.g., car models), which become the column headers.
    - Cell A1 is the header for the parameters (e.g., '车型'), which becomes the index name.

    The output will have:
    - A single sheet with all data.
    - Row 1 contains parameter names as headers.
    - Each subsequent row represents an entity (car model) with its corresponding parameter values.
    """
    try:
        if not os.path.exists(input_path):
            print(f"错误：找不到输入文件 '{input_path}'")
            return

        xls = pd.ExcelFile(input_path)
        all_transposed_sheets = []
        sheets_with_duplicates_count = 0

        print(f"正在从 '{input_path}' 读取数据...")
        for sheet_name in xls.sheet_names:
            try:
                # Read the sheet. The actual header is on the second row (index 1).
                # The first row with numbers (0, 1, 2...) is skipped.
                df = pd.read_excel(xls, sheet_name=sheet_name, header=1)

                # Get the name of the first column, which contains parameters.
                # After reading with header=1, the first column's name is the content of cell A2, likely '车型'.
                param_col_name = df.columns[0]

                # Handle potential empty or all-NaN parameter columns
                if df[param_col_name].isnull().all():
                    print(f"  - 警告: 工作表 '{sheet_name}' 的参数列为空，已跳过。")
                    continue
                df[param_col_name] = df[param_col_name].fillna('Unnamed_Param')

                # Check if there are any duplicate parameters and make them unique.
                if df[param_col_name].duplicated().any():
                    sheets_with_duplicates_count += 1
                    # Generate a series of cumulative counts for each parameter name.
                    counts = df.groupby(param_col_name).cumcount()
                    
                    # We only want to modify the names of the duplicates (where count > 0).
                    mask = counts > 0
                    
                    # For the duplicates, append a suffix like '_1', '_2' to make them unique.
                    df.loc[mask, param_col_name] = df.loc[mask, param_col_name].astype(str) + '_' + counts[mask].astype(str)
                
                # Now that the parameter names are unique, set them as the index.
                df.set_index(param_col_name, inplace=True)

                # Transpose the DataFrame so that car models become rows
                # and parameters become columns.
                df_transposed = df.T
                
                # The index now contains the car models. Let's make it a regular column.
                # The name of the index is derived from the top-left cell (A1) of the original sheet.
                if df.index.name:
                    df_transposed.reset_index(inplace=True)
                    df_transposed.rename(columns={'index': df.index.name}, inplace=True)
                else:
                    # Fallback if the top-left cell was empty
                    df_transposed.reset_index(inplace=True)
                    df_transposed.rename(columns={'index': '车型'}, inplace=True)


                all_transposed_sheets.append(df_transposed)
                print(f"  - 已处理工作表: '{sheet_name}'")
            except Exception as e:
                print(f"  - 处理工作表 '{sheet_name}' 时出错: {e}")
                continue

        if not all_transposed_sheets:
            print("未能处理任何工作表，程序退出。")
            return

        # Concatenate all transposed DataFrames into one
        final_df = pd.concat(all_transposed_sheets, ignore_index=True)

        # Save the final DataFrame to a new Excel file
        final_df.to_excel(output_path, index=False, engine='openpyxl')
        print(f"\n处理完成！已将 {len(all_transposed_sheets)} 个工作表的数据合并并转置。")
        if sheets_with_duplicates_count > 0:
            print(f"注意：在 {sheets_with_duplicates_count} 个工作表中检测到并自动处理了重复的参数名。")
        print(f"结果已保存至 '{output_path}'")

    except Exception as e:
        print(f"发生未知错误: {e}")

if __name__ == '__main__':
    # Assuming the script and the Excel file are in the same directory.
    input_file = '234.xlsx'
    output_file = 'cars_data_combined.xlsx'
    merge_and_transpose_excel_sheets(input_file, output_file)
