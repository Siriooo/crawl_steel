import time
import os
import json
import schedule
import glob
#import sqlite3
import mysql.connector
import random
import datetime
import re
import matplotlib.pyplot as plt
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# ============================
# 远程 MySQL 连接配置
# ============================
DB_HOST = "192.168.10.46"  # 数据库服务器 IP
DB_USER = "crawler_user"
DB_PASS = "AStrongPassword123" # 您的强密码
DB_NAME = "steel_data_prod"
DB_PORT = 3306


def get_remote_connection():
    """建立远程 MySQL 连接"""
    try:
        conn = mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASS,
            database=DB_NAME,
            port=DB_PORT
        )
        return conn
    except mysql.connector.Error as err:
        print(f"❌ [DB连接失败] 错误: {err}", flush=True)
        # 抛出异常，阻止程序在无法连接时继续运行
        raise ConnectionError("无法连接到远程数据库")


# ============================
# 0. 数据库与假数据生成
# ============================
def init_db():
    print("💾 [数据库] 正在尝试连接远程 MySQL 并初始化表...", flush=True)

    conn = None
    try:
        conn = get_remote_connection()
        cursor = conn.cursor()

        # MySQL 的表创建语句 (注意数据类型和唯一键的写法)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_prices (
                id INT AUTO_INCREMENT PRIMARY KEY,
                category VARCHAR(50),
                record_date DATE,
                item_name VARCHAR(100),
                price DECIMAL(10, 2),
                scrape_time DATETIME,
                UNIQUE KEY unique_record (category, record_date, item_name)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        ''')
        conn.commit()
        print("✅ [数据库] 远程表结构初始化完成", flush=True)
    except Exception as e:
        print(f"❌ [DB初始化失败] {e}", flush=True)
    finally:
        if conn:
            conn.close()


def save_data_to_remote_db():
    print("💾 [数据库] 正在归档今日真实数据到远程DB...", flush=True)

    conn = None
    try:
        conn = get_remote_connection()
        cursor = conn.cursor()

        json_folder = "steel_data_json"
        json_files = glob.glob(os.path.join(json_folder, "*.json"))

        # MySQL 专用：使用 %s 占位符
        sql = '''
            INSERT INTO daily_prices 
            (category, record_date, item_name, price, scrape_time)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE 
                price = VALUES(price), 
                scrape_time = VALUES(scrape_time)
        '''
        count = 0

        for file_path in json_files:
            try:
                # --- 👇 这里补全了缺失的读取逻辑 👇 ---
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                category = data.get("category", "未知")
                scrape_time = data.get("scrape_time", "")
                data_rows = data.get("data_rows", [])

                if len(data_rows) > 1:
                    record_date = data_rows[1]
                else:
                    record_date = scrape_time.split(" ")[0]
                # ----------------------------------------

                if len(data_rows) > 2:
                    for i in range(2, len(data_rows), 2):
                        if i + 1 < len(data_rows):
                            name = data_rows[i]
                            price_str = data_rows[i + 1]
                            try:
                                price = float(price_str)
                                cursor.execute(sql, (category, record_date, name, price, scrape_time))
                                count += 1
                            except ValueError:
                                pass
            except Exception as e:
                print(f"❌ [数据库] 处理 {file_path} 错误: {e}", flush=True)

        conn.commit()
        print(f"✅ [数据库] 今日数据归档完成，新增 {count} 条。", flush=True)

    except Exception as e:
        print(f"❌ [数据库] 写入远程DB错误: {e}", flush=True)
    finally:
        if conn:
            conn.close()

# ============================
# 1. 爬虫部分 (⚡️核心修复：防卡死策略)

# ============================
def run_spider():
    print("🕷️ [爬虫] 启动浏览器...", flush=True)
    save_dir = "steel_data_json"
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)

    options = webdriver.ChromeOptions()
    # 1. 基础无头配置
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")

    # 2. 加载策略
    options.page_load_strategy = 'eager'

    options.add_argument(
        'user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36')
    options.add_argument("--ignore-certificate-errors")

    # 3. 确定驱动路径
    if os.name == 'posix':
        # Linux 下强制使用我们安装好的路径
        driver_path = "/usr/local/bin/chromedriver"
    else:
        # Windows 下使用当前目录
        driver_path = "chromedriver.exe"

    print(f"🔧 [配置] 正在加载驱动: {driver_path}", flush=True)

    # 4. ⭐ 核心修复：不让 Selenium 自动查找，直接指定 Service
    if not os.path.exists(driver_path):
        print(f"❌ [错误] 找不到驱动文件: {driver_path}", flush=True)
        print("💡 请确认已运行: mv chromedriver /usr/local/bin/ && chmod +x /usr/local/bin/chromedriver", flush=True)
        return

    try:
        # 强制使用 Service 指定路径，跳过 Selenium Manager 的联网检测
        service = Service(executable_path=driver_path)
        driver = webdriver.Chrome(service=service, options=options)

        # 设置超时
        driver.set_page_load_timeout(30)

        url = "https://gt.jwell56.com/home"
        print(f"🔗 [爬虫] 访问: {url}", flush=True)

        try:
            driver.get(url)
        except Exception:
            print("⚠️ 页面加载超时 (DOM已就绪)，强制停止加载继续执行...", flush=True)
            driver.execute_script("window.stop();")

        # 等待关键元素
        try:
            WebDriverWait(driver, 15).until(EC.presence_of_element_located((By.XPATH, "//li[@data-id='1']")))
            print("✅ 页面核心元素已加载", flush=True)
        except:
            print("❌ 页面加载失败，可能无法抓取。", flush=True)

        categories_map = {"热轧": "1", "冷轧": "2", "废钢": "181"}

        for category_name, cat_id in categories_map.items():
            print(f"\n--- [爬虫] 正在处理：{category_name} (ID: {cat_id}) ---", flush=True)
            try:
                # 切换标签
                tab_xpath = f"//li[@data-id='{cat_id}']"
                tab_element = WebDriverWait(driver, 10).until(EC.element_to_be_clickable((By.XPATH, tab_xpath)))
                driver.execute_script("arguments[0].click();", tab_element)

                # 确认切换成功
                WebDriverWait(driver, 10).until(
                    lambda d: "li-active" in d.find_element(By.XPATH, tab_xpath).get_attribute("class"))
                time.sleep(2)

                # 提取数据
                data_box_xpath = '//*[@id="JW-GTZS"]/div/div[2]/div[2]'
                data_box = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.XPATH, data_box_xpath)))

                try:
                    date_text = data_box.find_element(By.CLASS_NAME, "gt-price-dete").text.strip()
                except:
                    date_text = time.strftime('%Y-%m-%d')

                raw_text = data_box.text
                lines = raw_text.split('\n')

                clean_rows = ["价格指数", date_text]
                temp_name = None

                for line in lines:
                    line = line.strip()
                    if not line or "价格指数" in line or line == date_text: continue

                    if re.match(r'^\d+', line):
                        if temp_name:
                            price_only = line.split()[0]
                            clean_rows.append(temp_name)
                            clean_rows.append(price_only)
                            print(f"   -> 抓取: {temp_name} = {price_only}", flush=True)
                            temp_name = None
                    else:
                        temp_name = line

                data_dict = {
                    "category": category_name,
                    "scrape_time": time.strftime('%Y-%m-%d %H:%M:%S'),
                    "data_rows": clean_rows
                }
                file_path = f"{save_dir}/{category_name}_数据.json"
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(data_dict, f, ensure_ascii=False, indent=4)
                print(f"✅ 保存完毕: {file_path}", flush=True)

            except Exception as e:
                print(f"❌ 处理 {category_name} 失败: {e}", flush=True)

    except Exception as e:
        print(f"❌ 浏览器启动失败: {e}", flush=True)
        # 打印更多调试信息
        import traceback
        traceback.print_exc()

    finally:
        try:
            driver.quit()
        except:
            pass
        print("🏁 爬虫结束", flush=True)


# ============================
# 2. 绘图部分 (🎨 字体修复)
# ============================
def draw_chart():
    print("\n📊 [绘图] 正在从远程数据库读取数据生成趋势图...", flush=True)
    plt.rcParams['font.sans-serif'] = ['SimHei', 'Noto Sans CJK SC', 'Source Han Sans SC', 'sans-serif']
    plt.rcParams['axes.unicode_minus'] = False

    conn = None
    try:
        # ⭐ 1. 改为连接远程 MySQL
        conn = get_remote_connection()
        cursor = conn.cursor()

        categories = ["热轧", "冷轧", "废钢"]

        for category in categories:
            try:
                # ⭐ 2. SQL 语句中的 ? 全部改为 %s
                cursor.execute('''
                    SELECT DISTINCT record_date FROM daily_prices 
                    WHERE category = %s ORDER BY record_date DESC LIMIT 5
                ''', (category,))

                dates = [row[0] for row in cursor.fetchall()]
                dates.reverse()

                if not dates: continue

                # ⭐ 3. SQL 语句中的 ? 全部改为 %s
                cursor.execute('SELECT DISTINCT item_name FROM daily_prices WHERE category = %s', (category,))
                items = [row[0] for row in cursor.fetchall()]

                plt.figure(figsize=(10, 6))
                has_data = False

                for item in items:
                    prices = []
                    valid_dates = []
                    for date in dates:
                        # ⭐ 4. SQL 语句中的 ? 全部改为 %s
                        cursor.execute('''
                            SELECT price FROM daily_prices 
                            WHERE category=%s AND item_name=%s AND record_date=%s
                        ''', (category, item, date))
                        res = cursor.fetchone()
                        if res:
                            prices.append(res[0])
                            valid_dates.append(date)

                    if len(prices) >= 1:
                        plt.plot(valid_dates, prices, marker='o', label=item)
                        plt.text(valid_dates[-1], prices[-1], f'{int(prices[-1])}', fontsize=10)
                        has_data = True

                if has_data:
                    plt.title(f"{category} - 近 5 日价格走势", fontsize=14)
                    plt.legend()
                    plt.grid(True, linestyle='--', alpha=0.5)
                    plt.tight_layout()

                    if not os.path.exists("steel_data_json"):
                        os.makedirs("steel_data_json")

                    img_name = f"steel_data_json/{category}_趋势图.png"
                    plt.savefig(img_name)
                    print(f"✅ 图表已生成: {img_name}", flush=True)
                plt.close()

            except Exception as e:
                print(f"❌ 绘图 {category} 出错: {e}", flush=True)

    except Exception as e:
        print(f"❌ [绘图] 连接数据库失败: {e}", flush=True)
    finally:
        if conn:
            conn.close()

# ============================
# 3. 任务调度
# ============================
def daily_job():
    print(f"\n⏰ 开始执行任务: {time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    run_spider()
    time.sleep(2)
    save_data_to_remote_db()
    time.sleep(2)
    draw_chart()
    print("💤 本次任务结束，等待下一次...", flush=True)


if __name__ == "__main__":
    init_db()

    print("🚀 系统启动，立即执行一次...", flush=True)
    daily_job()

    schedule.every().day.at("08:00").do(daily_job)

    while True:
        schedule.run_pending()
        time.sleep(1)