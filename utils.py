from data.db import shared_db
from datetime import datetime
from pprint import pprint
import pandas as pd
from selenium import webdriver

config = dict()
for kv in shared_db.get_collection("config").find({}, {"_id": 0}).sort("sort_order", -1):
    config[kv["key"]] = eval(kv["value"])

def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-4]
    if isinstance(message, str):
        print(f'{timestamp} - {message}')
    elif isinstance(message, dict):
        print(f'{timestamp} -')
        pprint.pprint(message, indent = 4, sort_dicts = False)
    elif isinstance(message, pd.DataFrame):
        print(f'{timestamp} -')
        print(message)

request_headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://google.com",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "cross-site",
}

def driver():
    chrome_options = webdriver.ChromeOptions()
    # chrome_options.add_argument("--headless=new") # Run without a GUI
    chrome_options.add_argument("--no-sandbox") # Required in Docker/container environments
    chrome_options.add_argument("--disable-dev-shm-usage") # Prevents memory crashes in containers
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.set_capability('unhandledPromptBehavior', 'accept')
    chrome_options.set_capability('goog:loggingPrefs', {'performance': 'ALL'})
    chrome_options.page_load_strategy = "none"
    driver = webdriver.Chrome(options = chrome_options)
    driver.minimize_window()
    return driver
