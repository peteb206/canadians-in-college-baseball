# External
from bson.objectid import ObjectId
# Local
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from db import college_db
from utils import config, request_headers, driver

if __name__ == "__main__":
    driver = driver()
    for league in college_db.get_collection("leagues").find():
        match league["name"]:
            case "National Collegiate Athletic Association":
                req = driver.get(league["schools_url"], headers = request_headers)
                new_schools = req.json()
                print(new_schools)
                for division in college_db.get_collection("divisions").find({"league": ObjectId(league["_id"])}):
                    schools = college_db.get_collection("schools").find({"division": ObjectId(league["_id"])})
    driver.quit()
