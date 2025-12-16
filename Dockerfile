# 基于 CentOS Stream 9 官方镜像
FROM quay.io/centos/centos:stream9

# 1. 设置阿里云源 (加速下载)
RUN sed -e 's|^mirrorlist=|#mirrorlist=|g' \
    -e 's|^#baseurl=http://mirror.centos.org|baseurl=https://mirrors.aliyun.com|g' \
    -i.bak \
    /etc/yum.repos.d/centos*.repo

# 2. 安装基础工具、Python、中文字体、Chrome
RUN dnf install -y \
    wget unzip python3-pip python3-devel gcc git \
    langpacks-zh_CN google-noto-sans-cjk-ttc-fonts \
    https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm \
    && dnf clean all

# 3. 安装 ChromeDriver (注意：这里简化处理，直接下载最新版，生产环境建议固定版本)
# 这一步如果不成功，建议在外部下载好通过 COPY 指令拷进去
RUN wget -O /tmp/chromedriver.zip https://storage.googleapis.com/chrome-for-testing-public/131.0.6778.85/linux64/chromedriver-linux64.zip \
    && unzip /tmp/chromedriver.zip -d /tmp/ \
    && mv /tmp/chromedriver-linux64/chromedriver /usr/local/bin/ \
    && chmod +x /usr/local/bin/chromedriver

# 4. 设置工作目录
WORKDIR /app

# 5. 复制您的代码到镜像里
COPY . /app

# 6. 安装 Python 依赖 (使用清华源)
RUN pip3 install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    schedule selenium matplotlib

# 7. 解决 Matplotlib 中文乱码配置 (自动寻找字体路径可能有点复杂，这里依靠环境变量)
ENV LANG zh_CN.UTF-8

# 8. 启动命令
CMD ["python3", "spider.py"]
