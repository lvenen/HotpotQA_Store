import os


MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "multihop_qa")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION", "two_wiki_qa")

RAW_DATA_DIR = os.getenv("RAW_DATA_DIR", os.path.join("data", "raw"))
DEFAULT_LIMIT = int(os.getenv("DEFAULT_LIMIT", "20"))
MAX_LIMIT = int(os.getenv("MAX_LIMIT", "100"))
