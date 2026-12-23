# External
from bs4 import BeautifulSoup
import pandas as pd
from io import StringIO
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException
import re
from bson import ObjectId
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse
from typing import cast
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
pd.set_option("display.expand_frame_repr", False) # print cols side by side as it"s supposed to be

def format_player_class(string: str):
    # Output Freshman, Sophomore, Junior or Senior
    grad_year_map = {
        int(config["YEAR_SHORT"]): "Senior",
        (int(config["YEAR_SHORT"]) + 1): "Junior",
        (int(config["YEAR_SHORT"]) + 2): "Sophomore",
        (int(config["YEAR_SHORT"]) + 3): "Freshman",
        (int(config["YEAR_SHORT"]) + 4): "Freshman",
        (int(config["YEAR_SHORT"]) + 5): "Freshman"
    }
    grad_year_map = {f"'{k}": v for k, v in grad_year_map.items()}
    if string in grad_year_map.keys():
        return grad_year_map[string]
    if ("j" in string) | ("3" in string):
        return "Junior"
    elif ("so" in string) | (string == "s") | ("2" in string):
        return "Sophomore"
    elif ("sen" in string) | ("sr" in string) | ("gr" in string) | ("4" in string) | ("5" in string) | ("6" in string):
        return "Senior"
    elif ("f" in string) | ("1" in string) | ("hs" in string) | (string == "rs.") | (string == "rs"):
        return "Freshman"
    return ""

def format_player_name(name_string: str):
    if name_string == name_string.upper(): # All caps... Set to proper case
        name_string = " ".join([name_part[0].upper() + name_part[1:].lower() for name_part in name_string.split()])
    full_name_string =  " ".join(name_string.split(",")[::-1]).strip() # Format as "First Last"
    full_name_string = re.sub(r"\s*\d+", "", full_name_string) # Remove digits, e.g. First Last 0

    # Account for tables that have name as First Last First Last
    half_length = int(len(full_name_string) / 2)
    if half_length % 2 == 1:
        half_length = half_length - 1
    if full_name_string[:half_length].strip() == full_name_string[half_length:].strip():
        full_name_string = full_name_string[:half_length].strip() 

    full_name_string_split = full_name_string.split(None, 1)
    if len(full_name_string_split) == 2:
        first_name, last_name = full_name_string_split
    else:
        first_name, last_name = " ", full_name_string
    return first_name, last_name

def format_player_position(string: str):
    position_set = set()
    # Pitcher
    if ("P" in string) & ("STOP" not in string) & ("PLAY" not in string):
        position_set.add("P")
    # Catcher
    if ("C" in string) & ("CF" not in string) & ("CI" not in string) & ("PITCHER" not in string):
        position_set.add("C")
    # Infield
    if ("IN" in string) | ("IF" in string):
        position_set.add("INF")
    else: # 1B, 2B, 3B
        for base in range(1, 4):
            if str(base) in string:
                position_set.add(f"{base}B")
        if "FIRST" in string:
            position_set.add("1B")
        if "SECOND" in string:
            position_set.add("2B")
        if "THIRD" in string:
            position_set.add("3B")
        if ("SS" in string) | ("SHORT" in string):
            position_set.add("SS")
    # Outfield
    if ("OF" in string) | ("OUT" in string):
        position_set.add("OF")
    else:
        for outfield in ["LF", "CF", "RF"]:
            if outfield in string:
                position_set.add(outfield)
    # Designated Hitter & Utility
    if ("DH" in string) | ("DES" in string):
        position_set.add("DH")
    if ("UT" in string) & ("OUT" not in string):
        position_set.add("UTIL")
    return position_set

def format_player_handedness(character: str):
    out = ""
    if character.upper() == "R":
        out = "R"
    elif character.upper() == "L":
        out = "L"
    elif character.upper() in ["B", "S"]:
        out = "B"
    return out

def format_player_hometown(string: str):
    city_strings = {
        "Quebec": ["montreal", "saint-hilaire"],
        "Manitoba": ["winnipeg"]
    }

    province_strings = {
        "Alberta": ["alberta", ", alta.", ", ab", "a.b.", ",ab", ", alb"],
        "British Columbia": ["british columbia", "b.c", " bc", ",bc"],
        "Manitoba": ["manitoba", ", mb", ", man.", ",mb"],
        "New Brunswick": ["new brunswick", ", nb", "n.b.", ",nb"],
        "Newfoundland & Labrador": ["newfoundland", "nfld", ", nl", ",nl"],
        "Nova Scotia": ["nova scotia", ", ns", "n.s.", ",ns"],
        "Ontario": [", ontario", ", on", ",on", "(ont)", ", o.n."],
        "Prince Edward Island": ["prince edward island", "p.e.i."],
        "Quebec": ["quebec", "q.c.", ", qu", ", que.", ", qb", ", qc", ",qu", ",qb", ",qc"],
        "Saskatchewan": ["saskatchewan", ", sask", ", sk", "s.k.", ",sk"]
    }

    country_strings = {
        "Canada": ["canada", ", can"]
    }

    canada_strings = list(sum(city_strings.values(), []))
    canada_strings.extend(sum(province_strings.values(), []))
    canada_strings.extend(sum(country_strings.values(), []))

    hometown_conversion_dict = {
        "ab": "Alberta",
        "bc": "British Columbia",
        "mb": "Manitoba",
        "nb": "New Brunswick",
        "nl": "Newfoundland & Labrador",
        "ns": "Nova Scotia",
        "on": "Ontario",
        "ont": "Ontario",
        "ont.": "Ontario",
        "pei": "Prince Edward Island",
        "qc": "Quebec",
        "qu": "Quebec",
        "sk": "Saskatchewan"
    }
    for province, prov_strings in province_strings.items():
        for province_string in prov_strings:
            hometown_conversion_dict[re.sub(r"[^a-zA-Z]+", "", province_string)] = province

    ignore_strings = [
        "canada col",
        "west canada valley",
        "la canada",
        "australia",
        "mexico",
        "abac",
        "newfoundland, pa",
        "canada, minn",
        "new brunswick, n",
        "a.b. miller",
        ", nsw",
        "las vegas, nb",
        "ontario, california",
        ", queens",
        "bc high",
        "new brunswick,",
        "bca",
        "seoul, sk",
        "alkmaar, nl",
        "bc post grad"
    ]
    city, province = "", ""
    if bool(any(canada_string.lower() in string.lower() for canada_string in canada_strings)) & (not any(ignore_string in string.lower() for ignore_string in ignore_strings)):
        string2 = re.sub(r"\s*\(*(?:Canada|CANADA|Can.|CN|CAN|CA)\)*\.*", "", string) # Remove references to Canada

        parentheses_search = re.search(r"\(([^)]+)", string2) # Search for text within parentheses
        if parentheses_search != None:
            if parentheses_search.group(1).count(",") == 1:
                string2 = parentheses_search.group(1) # Text within parentheses is city/province
            else:
                string2 = string2.split("(")[0].strip() # Text within parentheses is not helpful

        formatted = False
        for province_name, province_abbreviations in province_strings.items():
            for province_abbreviation in [province_name] + province_abbreviations:
                if province_abbreviation.lower() in string2.lower():
                    # Ex. ", on" in "burlington, on / nelson hs" or "nelson hs / burlington, on"
                    city = re.split(province_abbreviation, string2, flags=re.IGNORECASE)[0].split("/")[-1]
                    province = province_name
                    formatted = True
        if not formatted: # Province likely not listed, just get city
            city = string2.split(",")[0]
        city = re.sub(r"[^\w\-\s\.]", "", city).strip() # remove unwanted characters from city
        city = city.replace("Hometown ", "")
        if city == city.upper(): # convert from all-caps to proper case, if necessary
            city = " ".join([city_part[0].upper() + city_part[1:].lower() for city_part in city.split()])

        log(f"   \"{string}\" parsed to ---> City: \"{city}\" | Province: \"{province}\"")
    return city, province

if __name__ == "__main__":
    # Load existing data
    leagues_df = pd.DataFrame(college_db.get_collection("leagues").find().sort({"order": ASCENDING}))
    divisions_df = pd.DataFrame(college_db.get_collection("divisions").find())
    schools_df = pd.DataFrame(college_db.get_collection("schools").find({
        "season": int(config["YEAR"]),
        "roster_url": {
            "$ne": None,
            "$regex": "^.*[^#]$"
        },
        "$or": [
            {"last_roster_check": None},
            {"last_roster_check": {"$lt": datetime.now(timezone.utc) - timedelta(days = 2)}}
        ]
    }))
    schools_df["roster_url"] = schools_df["roster_url"].apply(lambda x: x.format_map({"config": config}) if isinstance(x, str) else x)
    schools_df = schools_df.merge(divisions_df, how = "left", left_on = "division", right_on = "_id", suffixes = ("", "_division"))
    schools_df = schools_df.merge(leagues_df, how = "left", left_on = "league", right_on = "_id", suffixes = ("", "_league"))
    schools_df = schools_df.sample(frac = 1, ignore_index = True)
    schools_df = schools_df.sort_values("last_roster_check", na_position = "first", ignore_index = True)
    log(f"Checking {len(schools_df.index)} schools' rosters")

    # Fetch players from school websites
    driver = driver()
    for i, school in schools_df.iterrows():
        current_datetime = datetime.now(timezone.utc)
        players = list()
        driver.get(school["roster_url"])
        try:
            WebDriverWait(driver, 10).until(
                lambda d: d.execute_script("return document.readyState") == "complete"
            )
        except TimeoutException:
            driver.execute_script("window.stop();")
        log("-" * 80)
        log(f"{int(cast(int, i)) + 1})")
        log(school["roster_url"])
        redirect = driver.current_url != school["roster_url"]
        if redirect:
            log(f"   -> {driver.current_url}") # redirected
        # Parse page
        html = driver.page_source
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.find_all("div", {"class": "s-person-card"})
        if len(players) == 0:
            for person_div in cards:
                player_page, last_name, first_name, positions, year, throws, city, province = "", "", "", set(), "", "", "", ""
                # Name
                name_div = person_div.find("div", {"class": "s-person-details__personal"})
                if name_div is not None:
                    a = name_div.find("a")
                    if a is not None:
                        first_name, last_name = format_player_name(a.text)
                    # Player Page
                    if (first_name != "") and (last_name != ""):
                        a = name_div.find("a")
                        if a is not None:
                            url_parse = urlparse(school["roster_url"])
                            player_page = f"{url_parse.scheme}://{url_parse.netloc}{a['href']}"
                if last_name == "": continue # No way this is a player
                details_div = person_div.find("div", {"class": "s-person-details__bio-stats"})
                if details_div is not None:
                    for i, span in enumerate(details_div.find_all("span", {"class": "s-person-details__bio-stats-item"})):
                        # Position
                        if i == 0:
                            positions = format_player_position(span.text.upper().replace("POSITION", ""))
                            if "RHP" in span.text.upper():
                                throws = "R"
                            elif "LHP" in span.text.upper():
                                throws = "L"
                        # Class
                        elif i == 1:
                            year = format_player_class(span.text.lower())
                hometown_div = person_div.find("div", {"class": "s-person-card__content__location"})
                if hometown_div is not None:
                    for span in hometown_div.find_all("span", {"class": "s-person-card__content__person__location-item"}):
                        if span.find("svg", {"class": "s-icon-location"}) is not None:
                            city, province = format_player_hometown(span.text)
                            break
                if (first_name != "") and (last_name != ""):
                    players.append({
                        "last_name": last_name,
                        "first_name": first_name,
                        "positions": list(positions),
                        "year": year,
                        "throws": throws,
                        "city": city,
                        "province": province,
                        "player_page": player_page
                    })
        if len(players) == 0:
            cards = soup.find_all("div", {"class": "sidearm-roster-player-container"})
            for person_div in cards:
                player_page, last_name, first_name, positions, year, throws, city, province = "", "", "", set(), "", "", "", ""
                # Name
                name_div = person_div.find("div", {"class": "sidearm-roster-player-name"})
                if name_div is not None:
                    for h in ["h3", "h2"]:
                        name_h = person_div.find(h)
                        if name_h is not None:
                            a = name_h.find("a")
                            if a is not None:
                                first_name, last_name = format_player_name(a.text)
                                break
                            else:
                                span = name_h.find("span")
                                if span:
                                    first_name, last_name = format_player_name(span.text)
                                    break
                    # Player Page
                    if (first_name != "") and (last_name != ""):
                        a = name_div.find("a")
                        if a is not None:
                            url_parse = urlparse(school["roster_url"])
                            player_page = f"{url_parse.scheme}://{url_parse.netloc}{a['href']}"
                # Position
                position_div = person_div.find("div", {"class": "sidearm-roster-player-position"})
                if position_div is not None:
                    position_span = position_div.find("span")
                    if position_span is not None:
                        positions = format_player_position(position_span.text)
                        if "RHP" in position_span.text.upper():
                            throws = "R"
                        elif "LHP" in position_span.text.upper():
                            throws = "L"
                # Year
                year_span = person_div.find("span", {"class": "sidearm-roster-player-academic-year"})
                if year_span is not None:
                    year = format_player_class(year_span.text.lower())
                # Hometown
                hometown_span = person_div.find("span", {"class": "sidearm-roster-player-hometown"})
                if hometown_span is not None:
                    city, province = format_player_hometown(hometown_span.text)
                if (first_name != "") and (last_name != ""):
                    players.append({
                        "last_name": last_name,
                        "first_name": first_name,
                        "positions": list(positions),
                        "year": year,
                        "throws": throws,
                        "city": city,
                        "province": province,
                        "player_page": player_page
                    })
        if (len(players) == 0) & (soup.find("table") is not None):
            dfs = pd.read_html(StringIO(html))
            df = pd.DataFrame()
            url_split = school["roster_url"].split("#")
            if len(url_split) > 1:
                index_str = url_split[-1]
                if index_str.isdigit():
                    df = dfs[int(index_str)]
            else:
                for df_ in dfs:
                    if len(df_.index) > max(len(df.index), 8): # Assuming a baseball roster should have 9+ players
                        df = df_
            # Format columns
            if (len(df.columns) > 0) and ([str(col) for col in df.columns] == [str(i) for i in range(len(df.columns))]):
                new_header = df.iloc[0] # grab the first row for the header
                df = df[1:].copy() # take the data less the header row
                df.columns = new_header # set the header row as the df header
            # Standardize columns / properly align column names, if applicable
            cols = [str(col).lower() for col in df.columns]
            if (len(cols) > 0) and (cols[-1] == f"unnamed: {len(cols) - 1}"):
                cols = ["ignore"] + cols[:-1]
            df.columns = cols
            while list(df.columns).count("nan") > 1:
                new_header = [str(col).lower() for col in df.iloc[0]] # grab the first row for the header
                df = df[1:].copy() # take the data less the header row
                df.columns = new_header # set the header row as the df header
            df = df.dropna(axis = 0, how = "all") # remove rows with all NaN
            for dictionary in df.to_dict(orient = "records"):
                player_page, last_name, first_name, positions, year, throws, city, province = "", "", "", set(), "", "", "", ""
                for key, value in dictionary.items():
                    key = str(key)
                    value_str = str(value).split(":")[-1].strip()
                    if value_str.lower() not in ["", "nan"]:
                        # Year
                        if (year == "") & ((key.startswith("cl") | key.startswith("y") | key.startswith("e") | key.startswith("ci.") | ("year" in key) | (key in ["athletic", "academic"]))):
                            year = format_player_class(value_str.lower())
                        # Name
                        elif ("first" in key) & ("last" not in key):
                            first_name = value_str
                        elif (key == "last") | (("last" in key) & ("nam" in key) & ("first" not in key)):
                            last_name = value_str
                        elif ("name" in key) | ("full" in key) | (key == "player") | (key == "student athlete"):
                            if ((key == "name") & ("name.1" in dictionary.keys())) | ((key == "name.1") & ("name" in dictionary.keys())):
                                first_name, last_name = dictionary["name"], dictionary["name.1"]
                            else:
                                first_name, last_name = format_player_name(value_str)
                        # Player Page
                        if (player_page == "") and (first_name != "") and (last_name != ""):
                            pattern = re.compile(rf".*{first_name}\s+{last_name}.*", re.IGNORECASE)
                            a = [a for a in soup.find_all("a") if pattern.search(a.get_text())]
                            if len(a) != 0:
                                url_parse = urlparse(school["roster_url"])
                                player_page = f"{url_parse.scheme}://{url_parse.netloc}{a[0]['href']}"
                        # Positions
                        elif key.startswith("po"):
                            positions = format_player_position(value_str.upper())
                            if "RHP" in value_str.upper():
                                throws = "R"
                            elif "LHP" in value_str.upper():
                                throws = "L"
                        # Throws
                        elif (throws == "") & (key.startswith("b")) & (not key.startswith("bi")) & ("t" in key):
                            throws = format_player_handedness(value_str[-1])
                        elif (throws == "") & ((key == "t") | key.startswith("throw") | key.startswith("t/")):
                            throws = format_player_handedness(value_str[0])
                        # Hometown
                        elif (key == "province") & ("hometown/high school" in dictionary.keys()):
                            value_str = dictionary["hometown/high school"].replace(" /", f", {value_str}").split(":")[-1]
                            city, province = format_player_hometown(value_str)
                        elif (province == "") & (key != "connect"): # elif ("home" in key) | ("province" in key):
                            city, province = format_player_hometown(value_str)
                if (first_name != "") and (last_name != ""):
                    players.append({
                        "last_name": last_name,
                        "first_name": first_name,
                        "positions": list(positions),
                        "year": year,
                        "throws": throws,
                        "city": city,
                        "province": province,
                        "player_page": player_page
                    })
        log(f"{len(players)} players found")
        if redirect:
            continue
        if len(players) < 10:
            continue
        existing_players = college_db.get_collection("players").find({"school": ObjectId(school["_id"])}).to_list()
        for player in players:
            if player["player_page"] == "":
                player["player_page"] = f"{school['roster_url']}#{player['first_name']}-{player['last_name']}#"
            if len([p for p in existing_players if p["player_page"] == player["player_page"]]) == 0:
                # New player
                player["school"] = ObjectId(school["_id"])
                player["added"] = current_datetime
                player["last_confirmed_on_roster"] = current_datetime
                college_db.get_collection("players").insert_one(player)
                existing_players.append(player)
            else:
                # Already had this player saved
                college_db.get_collection("players").update_one(
                    {"school": ObjectId(school["_id"]), "player_page": player["player_page"]},
                    {"$set": {"last_confirmed_on_roster": current_datetime}}
                )
        college_db.get_collection("schools").update_one(
            {"_id": ObjectId(school["_id"])},
            {"$set": {"last_roster_check": current_datetime}}
        )
