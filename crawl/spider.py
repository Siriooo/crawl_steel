import time
import os
import json
import schedule
import glob
import sqlite3
import random
import datetime  # 用于计算日期
import matplotlib.pyplot as plt
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


# ============================
# 0. 数据库与假数据生成
# ============================
def init_db():
    conn = sqlite3.connect('steel_data.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS daily_prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT,
            record_date TEXT,
            item_name TEXT,
            price REAL,
            scrape_time TEXT,
            UNIQUE(category, record_date, item_name)
        )
    ''')
    conn.commit()
    conn.close()
    print("💾 [数据库] 初始化完成")


def insert_fake_data():
    """
    【新增功能】向数据库插入过去4天的模拟数据
    """
    print("🛠️ [测试] 正在生成前 4 天的模拟数据...")
    conn = sqlite3.connect('steel_data.db')
    cursor = conn.cursor()

    # 定义一些基础数据，模拟这几个城市的价格
    # 格式：分类 -> [(城市名, 基准价格)]
    mock_config = {
        "热轧": [("成都", 3300), ("重庆", 3310), ("昆明", 3410), ("贵阳", 3250), ("西南热轧", 3327)],
        "冷轧": [("成都", 3840), ("重庆", 3830), ("昆明", 3930), ("贵阳", 3920), ("西南冷轧", 3840)],
        "废钢": [("成都", 1930), ("重庆", 1940), ("昆明", 1975), ("贵阳", 1915)]
    }

    # 获取今天的日期
    today = datetime.date.today()

    count = 0
    # 循环生成过去 4 天的数据 (today-4 到 today-1)
    for i in range(4, 0, -1):
        fake_date = today - datetime.timedelta(days=i)
        date_str = fake_date.strftime("%Y-%m-%d")  # 格式化为 2025-11-23

        for category, items in mock_config.items():
            for city, base_price in items:
                # 随机生成一个价格波动 (-50 到 +50 之间)
                fluctuation = random.randint(-50, 50)
                fake_price = base_price + fluctuation

                # 插入数据库
                cursor.execute('''
                    INSERT OR IGNORE INTO daily_prices 
                    (category, record_date, item_name, price, scrape_time)
                    VALUES (?, ?, ?, ?, ?)
                ''', (category, date_str, city, fake_price, f"{date_str} 08:00:00"))

                if cursor.rowcount > 0:
                    count += 1

    conn.commit()
    conn.close()
    if count > 0:
        print(f"✅ [测试] 成功插入了 {count} 条模拟历史数据！")
    else:
        print("ℹ️ [测试] 模拟数据已存在，跳过插入。")


def save_json_to_sqlite():
    print("💾 [数据库] 正在归档今日真实数据...")
    conn = sqlite3.connect('steel_data.db')
    cursor = conn.cursor()

    json_folder = "steel_data_json"
    json_files = glob.glob(os.path.join(json_folder, "*.json"))

    count = 0
    for file_path in json_files:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            category = data.get("category", "未知")
            scrape_time = data.get("scrape_time", "")
            raw_rows = data.get("data_rows", [])

            record_date = scrape_time.split(" ")[0]
            if len(raw_rows) > 1 and "202" in raw_rows[1]:
                record_date = raw_rows[1].strip()

            if len(raw_rows) > 2:
                for i in range(2, len(raw_rows), 2):
                    if i + 1 < len(raw_rows):
                        name = raw_rows[i]
                        price_str = raw_rows[i + 1]
                        try:
                            price = float(price_str.split()[0])
                            cursor.execute('''
                                INSERT OR IGNORE INTO daily_prices 
                                (category, record_date, item_name, price, scrape_time)
                                VALUES (?, ?, ?, ?, ?)
                            ''', (category, record_date, name, price, scrape_time))
                            if cursor.rowcount > 0:
                                count += 1
                        except ValueError:
                            pass
        except Exception as e:
            print(f"❌ [数据库] 错误: {e}")

    conn.commit()
    conn.close()
    print(f"✅ [数据库] 今日数据归档完成，新增 {count} 条。")


# ============================
# 1. 爬虫部分
# ============================
def run_spider():
    print("🕷️ [爬虫] 启动浏览器获取今日最新数据...")
    save_dir = "steel_data_json"
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)

    options = webdriver.ChromeOptions()
    options.add_argument("--headless")  # 必须开启无头模式
    options.add_argument("--no-sandbox")  # 允许在非特权容器中运行，避免 root 权限报错
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-dev-shm-usage")  # 防止内存不足崩溃

    # 驱动路径直接指向系统路径
    driver_path = "/usr/local/bin/chromedriver"

    if not os.path.exists(driver_path):
        print("❌ [爬虫] 没找到 chromedriver.exe！")
        return

    service = Service(executable_path=driver_path)
    driver = webdriver.Chrome(service=service, options=options)

    try:
        url = "https://gt.jwell56.com/home"
        print(f"🔗 [爬虫] 访问: {url}")
        driver.get(url)
        time.sleep(5)

        categories = ["热轧", "冷轧", "废钢"]

        for category in categories:
            print(f"\n--- [爬虫] 抓取：{category} ---")
            try:
                # 点击大分类
                tab_xpath = f"//div[contains(text(), '{category}') and not(contains(@class, 'chart'))]"
                tab_element = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, tab_xpath))
                )
                driver.execute_script("arguments[0].click();", tab_element)
                time.sleep(2)

                # 点击过滤条件
                target_xpath = '//*[@id="quoteIndexVariety"]/li[1]'
                try:
                    custom_btn = WebDriverWait(driver, 5).until(
                        EC.presence_of_element_located((By.XPATH, target_xpath))
                    )
                    driver.execute_script("arguments[0].click();", custom_btn)
                    time.sleep(3)
                except Exception:
                    pass

                    # 提取数据
                data_xpath = '//*[@id="JW-GTZS"]/div/div[2]/div[2]'
                data_element = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, data_xpath))
                )
                raw_content = data_element.text

                data_dict = {
                    "category": category,
                    "scrape_time": time.strftime('%Y-%m-%d %H:%M:%S'),
                    "data_rows": raw_content.split('\n')
                }
                file_path = f"{save_dir}/{category}_数据.json"
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(data_dict, f, ensure_ascii=False, indent=4)
                print(f"✅ [爬虫] 保存JSON: {file_path}")

            except Exception as e:
                print(f"❌ [爬虫] 出错: {e}")

    except Exception as e:
        print(f"❌ [爬虫] 运行出错: {e}")

    finally:
        try:
            driver.quit()
        except Exception:
            pass
        print("🏁 [爬虫] 浏览器已关闭")


# ============================
# 2. 绘图部分 (画折线图)
# ============================
def draw_chart():
    print("\n📊 [绘图] 正在生成 5 日走势折线图...")
    plt.rcParams['font.sans-serif'] = ['Noto Sans CJK SC']
    plt.rcParams['axes.unicode_minus'] = False

    conn = sqlite3.connect('steel_data.db')
    cursor = conn.cursor()

    categories = ["热轧", "冷轧", "废钢"]

    for category in categories:
        try:
            # 1. 找出该分类下最近的5个日期
            cursor.execute('''
                SELECT DISTINCT record_date 
                FROM daily_prices 
                WHERE category = ? 
                ORDER BY record_date DESC 
                LIMIT 5
            ''', (category,))

            dates_result = cursor.fetchall()
            if not dates_result:
                print(f"⚠️ [绘图] {category} 无数据，跳过。")
                continue

            # 日期从小到大排序
            dates = [row[0] for row in dates_result]
            dates.reverse()

            print(f"   -> {category} 的绘图日期: {dates}")

            # 2. 找出该分类下所有的城市
            cursor.execute('''
                SELECT DISTINCT item_name 
                FROM daily_prices 
                WHERE category = ?
            ''', (category,))
            items = [row[0] for row in cursor.fetchall()]

            # 3. 画图
            plt.figure(figsize=(10, 6))
            has_data = False

            for item in items:
                prices = []
                valid_dates = []

                for date in dates:
                    cursor.execute('''
                        SELECT price FROM daily_prices 
                        WHERE category = ? AND item_name = ? AND record_date = ?
                    ''', (category, item, date))
                    res = cursor.fetchone()

                    if res:
                        prices.append(res[0])
                        valid_dates.append(date)

                if len(prices) > 1:  # 至少有2个点才能连成线
                    plt.plot(valid_dates, prices, marker='o', label=item, linewidth=2)
                    # 标出最后一个点的价格
                    plt.text(valid_dates[-1], prices[-1], f'{int(prices[-1])}', fontsize=10)
                    has_data = True
                elif len(prices) == 1:
                    plt.plot(valid_dates, prices, marker='o', label=item)
                    has_data = True

            if has_data:
                plt.title(f"{category} - 近 5 日价格走势", fontsize=14)
                plt.xlabel("日期")
                plt.ylabel("价格 (元/吨)")
                plt.legend()
                plt.grid(True, linestyle='--', alpha=0.5)
                plt.tight_layout()

                save_dir = "steel_data_json"
                img_name = f"{save_dir}/{category}_趋势图.png"
                plt.savefig(img_name)
                plt.close()
                print(f"✅ [绘图] 生成成功: {img_name}")
            else:
                plt.close()

        except Exception as e:
            print(f"❌ [绘图] 处理 {category} 出错: {e}")

    conn.close()


# ============================
# 3. 任务调度
# ============================
def daily_job():
    print(f"\n⏰ 任务开始！当前时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    run_spider()  # 1. 抓今日真数据
    time.sleep(2)
    save_json_to_sqlite()  # 2. 存库
    time.sleep(2)
    draw_chart()  # 3. 画前4天假数据+今天真数据的合体图
    print("💤 任务完成，继续挂机...")


if __name__ == "__main__":

    init_db()

    # 【第一步】先造前4天的假数据！
    insert_fake_data()

    print("🚀 程序启动，立刻执行全套任务...")
    daily_job()

    # 开启定时
    schedule.every().day.at("08:00").do(daily_job)

    print("\n⏳ 挂机中... (你可以去 steel_data_json 文件夹看漂亮的折线图了！)")
    while True:
        schedule.run_pending()
        time.sleep(1)