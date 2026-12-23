from dotenv import load_dotenv
import os
from pymongo import MongoClient, ASCENDING, DESCENDING

load_dotenv()

client = MongoClient(f"mongodb+srv://{os.getenv('DB_USER')}:{os.getenv('DB_PWD')}@cbn-cluster.ehhdo6j.mongodb.net/")

shared_db = client.get_database("shared")
college_db = client.get_database("college")
minors_db = client.get_database("minors")
