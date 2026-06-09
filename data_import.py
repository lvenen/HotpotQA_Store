import argparse
import ast
import json
import os
from typing import Any, Dict, Iterable, List

import pyarrow.parquet as pq
from pymongo import ASCENDING, MongoClient, ReplaceOne

from config import MONGO_COLLECTION, MONGO_DB, MONGO_URI, RAW_DATA_DIR


PARQUET_FILES = {
    "dev": "dev.parquet",
    "test": "test.parquet",
    "train": "train.parquet",
}


def parse_nested(value: Any) -> Any:
    if value is None:
        return []
    if isinstance(value, (list, tuple, dict)):
        return value
    if not isinstance(value, str) or not value.strip():
        return []
    for parser in (json.loads, ast.literal_eval):
        try:
            return parser(value)
        except (ValueError, SyntaxError, TypeError, json.JSONDecodeError):
            continue
    return value


def normalize_context(raw_context: Any) -> List[Dict[str, Any]]:
    parsed = parse_nested(raw_context)
    docs = []
    if not isinstance(parsed, list):
        return docs
    for item in parsed:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        title = str(item[0])
        sentences = item[1] if isinstance(item[1], list) else [str(item[1])]
        docs.append({"title": title, "sentences": [str(sentence) for sentence in sentences]})
    return docs


def flatten_context(context: List[Dict[str, Any]]) -> str:
    chunks = []
    for doc in context:
        chunks.append(doc["title"])
        chunks.extend(doc["sentences"])
    return " ".join(chunks)


def infer_hop_count(supporting_facts: Any, evidences: Any) -> int:
    support = parse_nested(supporting_facts)
    evidence = parse_nested(evidences)
    if isinstance(evidence, list) and evidence:
        return max(1, len(evidence))
    if isinstance(support, list) and support:
        titles = {
            str(item[0])
            for item in support
            if isinstance(item, (list, tuple)) and len(item) >= 1
        }
        return max(1, len(titles))
    return 0


def build_document(row: Dict[str, Any], split: str) -> Dict[str, Any]:
    context = normalize_context(row.get("context"))
    supporting_facts = parse_nested(row.get("supporting_facts"))
    evidences = parse_nested(row.get("evidences"))
    context_titles = [doc["title"] for doc in context]
    question = str(row.get("question") or "")
    answer = str(row.get("answer") or "")
    qtype = str(row.get("type") or "unknown")

    return {
        "_id": f"{split}:{row.get('_id')}",
        "qa_id": str(row.get("_id")),
        "split": split,
        "type": qtype,
        "question": question,
        "answer": answer,
        "context": context,
        "context_titles": context_titles,
        "context_text": flatten_context(context),
        "supporting_facts": supporting_facts,
        "evidences": evidences,
        "hop_count": infer_hop_count(supporting_facts, evidences),
        "entity_count": len(context_titles),
        "answer_length": len(answer.split()),
    }


def iter_documents(path: str, split: str, batch_size: int) -> Iterable[Dict[str, Any]]:
    parquet_file = pq.ParquetFile(path)
    for batch in parquet_file.iter_batches(batch_size=batch_size):
        for row in batch.to_pylist():
            yield build_document(row, split)


def create_indexes(collection) -> None:
    collection.create_index([("split", ASCENDING), ("type", ASCENDING)])
    collection.create_index([("qa_id", ASCENDING)])
    collection.create_index([("type", ASCENDING)])
    collection.create_index([("hop_count", ASCENDING)])
    collection.create_index(
        [
            ("question", "text"),
            ("answer", "text"),
            ("context_titles", "text"),
            ("context_text", "text"),
        ],
        default_language="english",
        weights={"question": 10, "answer": 5, "context_titles": 4, "context_text": 1},
        name="qa_text_index",
    )


def import_dataset(drop: bool, batch_size: int) -> None:
    client = MongoClient(MONGO_URI)
    db = client[MONGO_DB]
    collection = db[MONGO_COLLECTION]

    if drop:
        collection.drop()

    total = 0
    for split, filename in PARQUET_FILES.items():
        path = os.path.join(RAW_DATA_DIR, filename)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Missing required data file: {path}")

        pending = []
        split_count = 0
        for doc in iter_documents(path, split, batch_size):
            pending.append(ReplaceOne({"_id": doc["_id"]}, doc, upsert=True))
            if len(pending) >= batch_size:
                collection.bulk_write(pending, ordered=False)
                split_count += len(pending)
                total += len(pending)
                print(f"{split}: imported {split_count} documents")
                pending = []
        if pending:
            collection.bulk_write(pending, ordered=False)
            split_count += len(pending)
            total += len(pending)
        print(f"{split}: done, {split_count} documents")

    print("Creating MongoDB indexes...")
    create_indexes(collection)
    print(f"Import complete. Total documents in collection: {collection.count_documents({})}")
    print(f"Documents processed this run: {total}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import 2WikiMultihopQA parquet files into MongoDB.")
    parser.add_argument("--drop", action="store_true", help="Drop the target collection before importing.")
    parser.add_argument("--batch-size", type=int, default=1000, help="Parquet and MongoDB bulk batch size.")
    args = parser.parse_args()
    import_dataset(drop=args.drop, batch_size=args.batch_size)


if __name__ == "__main__":
    main()
