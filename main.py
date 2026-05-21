#!/usr/bin/env python3
"""中国裁判文书网自动登录脚本 - 图片匹配验证码"""

import os
import sys
import time
from pathlib import Path

import imagehash
from PIL import Image
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

# 配置
BASE_DIR = Path(__file__).resolve().parent
LOGIN_URL = "https://wenshu.court.gov.cn/website/wenshu/181010CARHS5BS3C/index.html?open=login"
CAPTCHA_DIR = BASE_DIR / "captchas"
CAPTCHA_CACHE = BASE_DIR / ".captcha_hashes.pkl"

# 多种可能的选择器
USERNAME_SELECTORS = [
    'input[name="username"]',
    'input[placeholder="手机号码"]',
    'input[placeholder="手机号"]',
    'input[type="text"][class*="phone"]',
    '.phone-number-input',
    'input[type="text"]:nth-of-type(1)',
]

PASSWORD_SELECTORS = [
    'input[name="password"]',
    'input[placeholder="密码"]',
    'input[type="password"]',
    '.password',
]

CAPTCHA_INPUT_SELECTORS = [
    'input[name="captcha"]',
    'input[placeholder="验证码"]',
    'input[type="text"][class*="captcha"]',
    '.answer',
    'input[type="text"]:nth-of-type(2)',
]

CAPTCHA_IMG_SELECTORS = [
    'img[class*="captcha"]',
    'img[class*="verify"]',
    'img[class*="code"]',
    'img[src*="captcha"]',
    'img[src*="verify"]',
    'img[src*="code"]',
    '.captcha-img img',
    '.verify-code img',
]

LOGIN_BTN_SELECTORS = [
    'button[type="submit"]',
    'button[class*="login"]',
    'button[class*="btn"]',
    '.login-btn',
    '.submit-btn',
    'input[type="submit"]',
    '[class*="login-button"]',
    'button:has-text("登录")',
]


def load_env():
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        print("错误: 未找到 .env 文件，请复制 .env.example 为 .env 并填写账号密码")
        sys.exit(1)
    load_dotenv(env_path)
    phone = os.getenv("PHONE_NUMBER", "").strip()
    password = os.getenv("PASSWORD", "").strip()
    if not phone or not password:
        print("错误: .env 文件中 PHONE_NUMBER 或 PASSWORD 为空")
        sys.exit(1)
    return phone, password


def load_captcha_dataset():
    """加载 captchas/ 目录下的图片，计算感知哈希"""
    if not CAPTCHA_DIR.is_dir():
        print(f"错误: 未找到验证码图片目录 {CAPTCHA_DIR}/")
        print("请将验证码图片放入 captchas/ 目录，文件名即为验证码值，如 Ujuj.png")
        sys.exit(1)

    supported = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
    dataset = {}
    for path in CAPTCHA_DIR.iterdir():
        if path.suffix.lower() in supported:
            value = path.stem  # 文件名（不含扩展名）作为验证码值
            img = Image.open(path).convert("L")  # 转灰度
            phash = imagehash.phash(img)
            dataset[phash] = value
            print(f"  已加载: {path.name} -> {value}")

    if not dataset:
        print("错误: captchas/ 目录中没有找到有效的图片文件")
        sys.exit(1)
    return dataset


def match_captcha(screenshot_path, dataset, threshold=10):
    """将截图与数据集中的图片对比，返回最匹配的验证码值"""
    try:
        img = Image.open(screenshot_path).convert("L")
    except Exception as e:
        print(f"  截图读取失败: {e}")
        return None

    current_hash = imagehash.phash(img)

    best_match = None
    best_distance = float("inf")

    for known_hash, value in dataset.items():
        distance = current_hash - known_hash
        if distance < best_distance:
            best_distance = distance
            best_match = value

    if best_distance > threshold:
        print(f"  警告: 最佳匹配距离={best_distance}，超过阈值{threshold}，可能不准确")

    print(f"  匹配结果: {best_match} (差异度={best_distance})")
    return best_match


def find_element(page, selectors, name):
    for selector in selectors:
        try:
            el = page.query_selector(selector)
            if el and el.is_visible():
                return el
        except Exception:
            continue
    return None


def login(phone, password, captcha_dataset, headless=False, debug=False):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
        page = context.new_page()
        page.on("console", lambda msg: print(f"  [Console] {msg.text}") if debug else None)

        print(f"\n[1/5] 正在打开登录页面...")
        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(5000)

        # 等待 iframe 加载
        frame = None
        for attempt in range(10):
            frame = page.frame(name="contentIframe")
            if frame and frame.url and frame.url != "about:blank":
                print(f"  已切换到 iframe")
                break
            page.wait_for_timeout(2000)

        if not frame:
            print("错误: 找不到 iframe")
            for f in page.frames:
                print(f"  Frame: name={f.name!r}, url={f.url}")
            browser.close()
            sys.exit(1)

        print(f"\n[2/5] 正在填写账号密码...")
        username_el = find_element(frame, USERNAME_SELECTORS, "手机号输入框")
        password_el = find_element(frame, PASSWORD_SELECTORS, "密码输入框")

        if not username_el or not password_el:
            print("错误: 找不到账号或密码输入框")
            if debug:
                inputs = frame.query_selector_all("input")
                for inp in inputs:
                    attrs = {a: inp.get_attribute(a) for a in ["name", "type", "placeholder", "class"] if inp.get_attribute(a)}
                    print(f"  {attrs}")
            browser.close()
            sys.exit(1)

        username_el.fill(phone)
        password_el.fill(password)
        print("  已填写账号密码")

        print(f"\n[3/5] 开始识别并登录...")
        max_attempts = 20
        for attempt in range(1, max_attempts + 1):
            # 1. 截图验证码图片
            captcha_img_el = find_element(frame, CAPTCHA_IMG_SELECTORS, "验证码图片")
            if not captcha_img_el:
                # 尝试点击验证码输入框旁边的图片元素
                print("  警告: 找不到验证码图片元素")
                if debug:
                    images = frame.query_selector_all("img")
                    for img in images:
                        src = img.get_attribute("src")
                        cls = img.get_attribute("class")
                        print(f"  img: src={src}, class={cls}")
                browser.close()
                sys.exit(1)

            screenshot_path = BASE_DIR / f"_captcha_current.png"
            captcha_img_el.screenshot(path=str(screenshot_path))

            # 2. 匹配验证码
            value = match_captcha(screenshot_path, captcha_dataset)
            if not value:
                print(f"  [{attempt}] 无法识别验证码，跳过")
                continue

            print(f"  [{attempt}] 识别到验证码: {value}")

            # 3. 填写并提交
            captcha_input = find_element(frame, CAPTCHA_INPUT_SELECTORS, "验证码输入框")
            if not captcha_input:
                print("  找不到验证码输入框，跳过")
                continue

            captcha_input.fill(value)
            frame.wait_for_timeout(300)

            login_btn = find_element(frame, LOGIN_BTN_SELECTORS, "登录按钮")
            if login_btn:
                login_btn.click()
            else:
                captcha_input.press("Enter")

            frame.wait_for_timeout(3000)

            # 4. 检查结果
            current_url = page.url
            if "login" not in current_url:
                print(f"\n[4/5] 登录成功！验证码: {value}")
                print(f"当前页面: {current_url}")
                print(f"[5/5] 保持浏览器打开，按 Ctrl+C 退出...")
                try:
                    while True:
                        time.sleep(1)
                except KeyboardInterrupt:
                    pass
                browser.close()
                return

            # 检查错误提示
            error_selectors = [
                '.error', '.alert', '.message', '.toast',
                '[class*="error"]', '[class*="alert"]',
                '[class*="message"]', '[class*="toast"]',
                '[class*="tip"]', '[class*="notice"]',
                '.layui-layer-content', '.el-message', '.ant-message',
            ]
            error_text = ""
            for sel in error_selectors:
                try:
                    for el in frame.query_selector_all(sel):
                        if el.is_visible():
                            text = el.inner_text().strip()
                            if text:
                                error_text = text
                                break
                    if error_text:
                        break
                except Exception:
                    continue

            if error_text:
                print(f"  提示: {error_text} (将刷新验证码继续尝试)")
            else:
                print(f"  登录失败，验证码已刷新，继续尝试...")

            # 等待验证码自动刷新（或者点击图片手动刷新）
            frame.wait_for_timeout(2000)

        print("\n已达到最大尝试次数，登录失败")
        print("保持浏览器打开以便调试，按 Ctrl+C 退出...")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        browser.close()


def main():
    headless = "--headless" in sys.argv
    debug = "--debug" in sys.argv
    mode = "无头模式" if headless else "可视模式"
    if debug:
        mode += " + 调试模式"
    print(f"启动{mode}自动登录...")

    phone, password = load_env()
    print(f"账号: {phone}")

    print(f"\n加载验证码数据集 ({len(list(CAPTCHA_DIR.glob('*.png')) + list(CAPTCHA_DIR.glob('*.jpg'))) if CAPTCHA_DIR.is_dir() else 0} 张图片)...")
    captcha_dataset = load_captcha_dataset()
    print(f"已加载 {len(captcha_dataset)} 个验证码")

    login(phone, password, captcha_dataset, headless=headless, debug=debug)


if __name__ == "__main__":
    main()
