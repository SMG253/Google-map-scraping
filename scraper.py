# scraper.py
import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from webdriver_manager.chrome import ChromeDriverManager

def scrape_google_maps(query):
    options = Options()
    options.add_argument("--headless")  
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--window-size=1920,1080")

    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

    driver.get("https://www.google.com/maps")
    time.sleep(3)

    # Search box
    search_box = driver.find_element(By.ID, "searchboxinput")
    search_box.clear()
    search_box.send_keys(query)
    search_box.send_keys(Keys.ENTER)
    time.sleep(5)

    # Keep scrolling until no new results appear
    last_height = 0
    for _ in range(30):  # increase if needed
        driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.END)
        time.sleep(2)
        new_height = driver.execute_script("return document.body.scrollHeight")
        if new_height == last_height:
            break
        last_height = new_height

    results = driver.find_elements(By.CLASS_NAME, "Nv2PK")
    data = []

    for i, result in enumerate(results):
        try:
            result.click()
            time.sleep(3)

            try:
                name = driver.find_element(By.CLASS_NAME, "DUwDvf").text
            except:
                name = ""

            try:
                rating = driver.find_element(By.CLASS_NAME, "MW4etd").text
            except:
                rating = ""

            try:
                address = driver.find_element(By.CSS_SELECTOR, "button[data-item-id*='address']").text
            except:
                address = ""

            try:
                phone = driver.find_element(By.CSS_SELECTOR, "button[data-item-id*='phone']").text
            except:
                phone = ""

            try:
                website = driver.find_element(By.CSS_SELECTOR, "a[data-item-id*='authority']").get_attribute("href")
            except:
                website = ""

            data.append({
                "Name": name,
                "Rating": rating,
                "Address": address,
                "Phone": phone,
                "Website": website
            })

            # Back to results
            time.sleep(2)
            driver.find_element(By.CLASS_NAME, "VfPpkd-icon-Jh9lGc").click()
            time.sleep(2)

        except Exception as e:
            print(f"Error scraping place {i}: {e}")
            continue

    driver.quit()
    return data
