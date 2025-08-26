import os
import pandas as pd

# 设置 feather 文件所在目录
DATA_DIR = "user_data/data/okx/futures"
OUTPUT_DIR = "csv_output"

# 创建输出目录
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 遍历目录下所有 feather 文件
for file in os.listdir(DATA_DIR):
    if file.endswith(".feather"):
        feather_path = os.path.join(DATA_DIR, file)
        csv_filename = file.replace(".feather", ".csv")
        csv_path = os.path.join(OUTPUT_DIR, csv_filename)

        try:
            df = pd.read_feather(feather_path)
            df.to_csv(csv_path, index=False)
            print(f"✅ 转换完成: {feather_path} -> {csv_path}")
        except Exception as e:
            print(f"❌ 转换失败: {feather_path}, 错误: {e}")
