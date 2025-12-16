import json
import os
import matplotlib.pyplot as plt
import glob

# === 配置：解决中文乱码问题 ===
plt.rcParams['font.sans-serif'] = ['Noto Sans CJK SC']  # 用来正常显示中文标签
plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号


def draw_from_json():
    # 1. 找到所有的 JSON 文件
    json_folder = "steel_data_json"
    json_files = glob.glob(os.path.join(json_folder, "*.json"))

    if not json_files:
        print("❌ 没找到 JSON 文件，请先运行 spider.py 抓取数据！")
        return

    print(f"找到 {len(json_files)} 个数据文件，开始绘图...")

    for file_path in json_files:
        try:
            # 2. 读取数据
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            category = data.get("category", "未知分类")
            raw_rows = data.get("data_rows", [])

            # 3. 解析数据（把文字变成数字）
            names = []
            prices = []

            # 跳过第一行（通常是标题：品名 材质 价格...）
            for row in raw_rows[1:]:
                parts = row.split()  # 按空格切分
                if len(parts) >= 3:  # 确保这一行至少有3列
                    # 组合名字：比如 "热轧板卷(Q235B)"
                    name = f"{parts[0]}\n({parts[1]})"
                    price_str = parts[2]

                    try:
                        price = float(price_str)  # 转成数字
                        names.append(name)
                        prices.append(price)
                    except ValueError:
                        continue  # 如果价格不是数字就跳过

            if not names:
                print(f"⚠️ {category} 文件里没有有效数据，跳过。")
                continue

            # 4. 开始画柱状图
            plt.figure(figsize=(10, 6))  # 设置画布大小 (宽, 高)

            # 画柱子
            bars = plt.bar(names, prices, color='skyblue', width=0.5)

            # 在柱子上方标出具体价格
            for bar in bars:
                height = bar.get_height()
                plt.text(bar.get_x() + bar.get_width() / 2, height,
                         f'{int(height)}', ha='center', va='bottom', fontsize=10)

            # 设置标题和标签
            plt.title(f"{category} 价格走势图 ({data['scrape_time']})", fontsize=16)
            plt.xlabel("品名/材质", fontsize=12)
            plt.ylabel("价格 (元/吨)", fontsize=12)

            # 调整一下底部的空间，防止名字太长被遮住
            plt.tight_layout()

            # 5. 保存图片
            # 图片保存到和 JSON 同一个文件夹
            img_name = file_path.replace(".json", ".png")
            plt.savefig(img_name)
            print(f"✅ 图表已生成：{img_name}")

            # 如果你想画完直接弹出来看，可以把下面这行注释取消
            # plt.show()

            # 关闭画布，准备画下一张
            plt.close()

        except Exception as e:
            print(f"❌ 处理 {file_path} 时出错: {e}")


if __name__ == "__main__":
    draw_from_json()