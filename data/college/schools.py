# External
from bs4 import BeautifulSoup
import pandas as pd
from io import StringIO
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support.select import Select
from time import sleep
from traceback import print_exc
# Local
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from db import college_db, ASCENDING
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from utils import config, log, driver

pd.set_option("display.max_rows", None) # show all rows
pd.set_option("display.max_columns", None) # show all cols
pd.set_option("display.max_colwidth", None) # show full width of showing cols
pd.set_option("display.expand_frame_repr", False) # print cols side by side as it's supposed to be

if __name__ == "__main__":
    # Load existing data
    leagues_df = pd.DataFrame(college_db.get_collection("leagues").find().sort({"order": ASCENDING}))
    leagues_df["schools_url"] = leagues_df["schools_url"].apply(lambda x: x.format_map({"config": config}))
    divisions_df = pd.DataFrame(college_db.get_collection("divisions").find())
    schools_df = pd.DataFrame(college_db.get_collection("schools").find({"season": int(config["YEAR"])}))
    schools_df = schools_df.merge(divisions_df, how = "left", left_on = "division", right_on = "_id", suffixes = ("", "_division"))
    schools_df = schools_df.merge(leagues_df, how = "left", left_on = "league", right_on = "_id", suffixes = ("", "_league"))

    # Fetch schools from league websites
    new_schools_df = pd.DataFrame()
    driver = driver()
    for _, league in leagues_df.iterrows():
        driver.get(league["schools_url"])
        log(league["schools_url"])
        new_league_schools_df = pd.DataFrame(columns = ["name", "name_division", "state"])
        try:
            match league["name"]:
                case "National Collegiate Athletic Association":
                    def next_button(driver):
                        return WebDriverWait(driver, 10).until(
                            EC.visibility_of_element_located((By.LINK_TEXT, "Next"))
                        )
                    def last_page(driver):
                        pagination_text = WebDriverWait(driver, 10).until(
                            EC.visibility_of_element_located((By.ID, "memberListTable_info"))
                        ).text.split(" ")
                        of_index = pagination_text.index("of")
                        current = pagination_text[of_index - 1]
                        max = pagination_text[of_index + 1]
                        log(f"\t{current} / {max}")
                        return current == max
                    WebDriverWait(driver, 10).until(
                        EC.visibility_of_element_located((By.CLASS_NAME, "even"))
                    )
                    driver.execute_script("window.stop();")
                    # Table has loaded. Set the page size to 100
                    select = Select(driver.find_element(By.NAME, "memberListTable_length"))
                    select.select_by_value("100")
                    while next_button(driver) is not None:
                        soup = BeautifulSoup(driver.page_source, "html.parser")
                        schools_table = soup.find("table", {"id": "memberListTable"})
                        assert schools_table is not None
                        schools_table_body = schools_table.find("tbody")
                        assert schools_table_body is not None
                        school_rows = schools_table_body.find_all("tr")
                        for tr in school_rows:
                            tds = tr.find_all("td")
                            if len(tds) < 8:
                                continue
                            new_league_school_df = pd.DataFrame([{
                                "name": tds[0].get_text(),
                                "name_division": f"NCAA Division {len(tds[2].get_text())}",
                                "state": tds[6].get_text()
                            }])
                            new_league_schools_df = pd.concat([new_league_schools_df, new_league_school_df], ignore_index = True)
                        end = last_page(driver)
                        log(f"\t\t{len(school_rows)} schools")
                        if end:
                            break
                        next_button(driver).click()
                        sleep(2)
                case "National Junior College Athletic Association":
                    def next_button(driver):
                        return WebDriverWait(driver, 10).until(
                            EC.visibility_of_element_located((By.XPATH, "//button[normalize-space()='Next']"))
                        )
                    def last_page(driver):
                        button_text = next_button(driver).find_element(By.XPATH, "..").text
                        pagination_text = button_text.replace("Previous ", "").replace(" Next", "")
                        log(f"\t\t{pagination_text}")
                        pagination = pagination_text.split(" / ")
                        return pagination[0] == pagination[1]
                    league_divisions = divisions_df[divisions_df["league"] == league["_id"]]
                    for _, division in league_divisions.iterrows():
                        driver.get(f"{league["schools_url"]}&division=div{division["name"][-1]}")
                        WebDriverWait(driver, 10).until(
                            EC.visibility_of_element_located((By.CLASS_NAME, "sports-directory-scroll"))
                        )
                        driver.execute_script("window.stop();")
                        log(f"\t{division['name']}")
                        while next_button(driver) is not None:
                            soup = BeautifulSoup(driver.page_source, "html.parser")
                            schools_links = [a for a in soup.find_all("a") if (a.get_text() != "Stats") & ("/sports/teams/" in a["href"]) & ("/statistics?" in a["href"])]
                            for a in schools_links:
                                name = a.get_text()
                                new_league_school_df = pd.DataFrame([{
                                    "name": name,
                                    "name_division": division["name"]
                                }])
                                new_league_schools_df = pd.concat([new_league_schools_df, new_league_school_df], ignore_index = True)
                            end = last_page(driver)
                            log(f"\t\t\t{len(schools_links)} schools")
                            if end:
                                break
                            next_button(driver).click()
                            sleep(2)
                case _:
                    WebDriverWait(driver, 10).until(
                        EC.visibility_of_element_located((By.XPATH, "//table"))
                    )
                    driver.execute_script("window.stop();")
                    soup = BeautifulSoup(driver.page_source, "html.parser")
                    for table in soup.find_all("table"):
                        new_division_schools_df = pd.read_html(StringIO(str(table)))[0]
                        if isinstance(new_division_schools_df.columns, pd.MultiIndex):
                            new_division_schools_df = new_division_schools_df.droplevel(0, axis = 1)
                        new_division_schools_df = new_division_schools_df.rename({"Team": "name"}, axis = 1)
                        new_division_schools_df["name_division"] = divisions_df.loc[divisions_df["league"] == league["_id"], "name"].iat[0]
                        new_division_schools_df["state"] = new_division_schools_df["name"].apply(lambda x: x.split(" (")[1].replace(")", "").replace(".", "").upper() if " (" in x else "")
                        new_league_schools_df = pd.concat([new_league_schools_df, new_division_schools_df[["name", "name_division", "state"]]], ignore_index = True)
            log(f"\t{len(new_league_schools_df)} schools found")
            new_schools_df = pd.concat([new_schools_df, new_league_schools_df[["name", "name_division", "state"]]], ignore_index = True)
        except Exception as e:
            log("ERROR:")
            print_exc()
    new_schools_df["season"] = int(config["YEAR"])
    compare_df = schools_df.merge(new_schools_df, how = "outer", on = ["name", "name_division", "season"], suffixes = ("", "_new"), indicator = "status")
    compare_df = compare_df.loc[compare_df["status"] != "both", ["_id", "name", "name_division", "state", "state_new", "status"]]
    compare_df["status"] = compare_df["status"].apply(lambda x: "DB" if x == "left_only" else "Scraped")
    compare_df = compare_df.sort_values(by = ["name", "status"], ignore_index = True)
    log(compare_df)
    driver.quit()
