# 中国裁判文书网自动登录

使用 Playwright 和图像感知哈希匹配，自动登录中国裁判文书网。

## 原理

1. 脚本自动截图页面上的验证码图片
2. 使用 **感知哈希（Perceptual Hash）** 与本地验证码数据集对比
3. 找到最匹配的图片，填入对应值并提交登录

## 安装

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

## 配置

### 1. 账号密码

```bash
cp .env.example .env
```

编辑 `.env` 文件：
```
PHONE_NUMBER=你的手机号
PASSWORD=你的密码
```

### 2. 验证码数据集

将验证码图片放入 `captchas/` 目录，**文件名即为验证码的值**：

```
captchas/
├── Ujuj.png
├── MPQP.png
├── CdHD.png
├── q33K.png
├── HopK.png
├── 2zz9.png
├── d3mf.png
├── xjsg.png
└── hofa.png
```

支持 `.png`、`.jpg`、`.jpeg`、`.bmp`、`.webp` 格式。

## 运行

```bash
# 可视模式（推荐，方便调试）
python main.py

# 调试模式（打印页面元素信息）
python main.py --debug

# 无头模式（后台运行）
python main.py --headless
```

## 工作流程

1. 打开登录页面，等待 iframe 加载完成
2. 填写手机号和密码
3. 截图验证码图片 → 感知哈希匹配 → 填入值 → 提交
4. 登录失败自动刷新验证码，继续尝试
5. 登录成功后保持浏览器打开
