import os
from collections import Counter
from typing import Any, Dict, List

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from pymongo import MongoClient
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

from auth import authenticate_user, create_user, get_user_by_id, init_user_db, login_required
from config import DEFAULT_LIMIT, MAX_LIMIT, MONGO_COLLECTION, MONGO_DB, MONGO_URI


app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "multihop-qa-local-secret")
client = MongoClient(MONGO_URI)
collection = client[MONGO_DB][MONGO_COLLECTION]
init_user_db()


@app.context_processor
def inject_user():
    user_id = session.get("user_id")
    return {"current_user": get_user_by_id(user_id) if user_id else None}


def clean_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    if not doc:
        return {}
    cleaned = dict(doc)
    cleaned["id"] = cleaned.pop("_id")
    cleaned.pop("context_text", None)
    return cleaned


def parse_limit(default: int = DEFAULT_LIMIT) -> int:
    try:
        limit = int(request.args.get("limit", default))
    except (TypeError, ValueError):
        limit = default
    return max(1, min(limit, MAX_LIMIT))


def build_filter() -> Dict[str, Any]:
    query: Dict[str, Any] = {}
    split = request.args.get("split", "").strip()
    qtype = request.args.get("type", "").strip()
    if split:
        query["split"] = split
    if qtype:
        query["type"] = qtype
    return query


def text_search(query_text: str, base_filter: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
    mongo_query = dict(base_filter)
    if query_text:
        mongo_query["$text"] = {"$search": query_text}
        cursor = (
            collection.find(mongo_query, {"score": {"$meta": "textScore"}, "context_text": 0})
            .sort([("score", {"$meta": "textScore"})])
            .limit(limit)
        )
    else:
        cursor = collection.find(mongo_query, {"context_text": 0}).limit(limit)
    return [clean_doc(doc) for doc in cursor]


@app.get("/")
@login_required
def index():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("index"))
    error = ""
    if request.method == "POST":
        user = authenticate_user(request.form.get("username", ""), request.form.get("password", ""))
        if user:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(request.args.get("next") or url_for("index"))
        error = "用户名或密码错误"
    return render_template("login.html", error=error)


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("index"))
    error = ""
    if request.method == "POST":
        error = create_user(
            request.form.get("username", ""),
            request.form.get("email", ""),
            request.form.get("password", ""),
        ) or ""
        if not error:
            user = authenticate_user(request.form.get("username", ""), request.form.get("password", ""))
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("index"))
    return render_template("register.html", error=error)


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/api/health")
@login_required
def health():
    return jsonify(
        {
            "ok": True,
            "database": MONGO_DB,
            "collection": MONGO_COLLECTION,
            "documents": collection.count_documents({}),
        }
    )


@app.get("/api/search")
@login_required
def search():
    query_text = request.args.get("q", "").strip()
    results = text_search(query_text, build_filter(), parse_limit())
    return jsonify({"query": query_text, "count": len(results), "results": results})


@app.get("/api/question/<doc_id>")
@login_required
def question_detail(doc_id: str):
    doc = collection.find_one({"_id": doc_id}, {"context_text": 0})
    if not doc:
        return jsonify({"error": "Question not found"}), 404
    return jsonify(clean_doc(doc))


@app.post("/api/question")
@login_required
def create_question():
    payload = request.get_json(force=True)
    qa_id = payload.get("qa_id") or payload.get("id")
    split = payload.get("split", "custom")
    if not qa_id:
        return jsonify({"error": "qa_id is required"}), 400
    doc_id = f"{split}:{qa_id}"
    doc = {
        "_id": doc_id,
        "qa_id": qa_id,
        "split": split,
        "type": payload.get("type", "custom"),
        "question": payload.get("question", ""),
        "answer": payload.get("answer", ""),
        "context": payload.get("context", []),
        "context_titles": payload.get("context_titles", []),
        "context_text": payload.get("context_text", ""),
        "supporting_facts": payload.get("supporting_facts", []),
        "evidences": payload.get("evidences", []),
        "hop_count": payload.get("hop_count", 0),
        "entity_count": payload.get("entity_count", 0),
        "answer_length": len(str(payload.get("answer", "")).split()),
    }
    collection.replace_one({"_id": doc_id}, doc, upsert=True)
    return jsonify({"ok": True, "id": doc_id})


@app.put("/api/question/<doc_id>")
@login_required
def update_question(doc_id: str):
    payload = request.get_json(force=True)
    allowed = {
        "type",
        "question",
        "answer",
        "context",
        "context_titles",
        "context_text",
        "supporting_facts",
        "evidences",
        "hop_count",
        "entity_count",
    }
    update = {key: value for key, value in payload.items() if key in allowed}
    if "answer" in update:
        update["answer_length"] = len(str(update["answer"]).split())
    result = collection.update_one({"_id": doc_id}, {"$set": update})
    return jsonify({"ok": result.matched_count == 1, "modified": result.modified_count})


@app.delete("/api/question/<doc_id>")
@login_required
def delete_question(doc_id: str):
    result = collection.delete_one({"_id": doc_id})
    return jsonify({"ok": result.deleted_count == 1})


@app.get("/api/ask")
@login_required
def ask():
    query_text = request.args.get("q", "").strip()
    if not query_text:
        return jsonify({"error": "q is required"}), 400

    candidates = text_search(query_text, build_filter(), min(parse_limit(10), 10))
    best = candidates[0] if candidates else None
    evidence_path = []
    if best:
        support_titles = {
            item[0]
            for item in best.get("supporting_facts", [])
            if isinstance(item, list) and item
        }
        for doc in best.get("context", []):
            if doc.get("title") in support_titles:
                evidence_path.append(doc)

    return jsonify(
        {
            "query": query_text,
            "answer": best.get("answer") if best else None,
            "matched_question": best.get("question") if best else None,
            "evidence_path": evidence_path,
            "candidates": candidates,
        }
    )


@app.get("/api/stats")
@login_required
def stats():
    total = collection.count_documents({})
    by_split = list(collection.aggregate([{"$group": {"_id": "$split", "count": {"$sum": 1}}}, {"$sort": {"_id": 1}}]))
    by_type = list(collection.aggregate([{"$group": {"_id": "$type", "count": {"$sum": 1}}}, {"$sort": {"count": -1}}]))
    hop_counts = list(collection.aggregate([{"$group": {"_id": "$hop_count", "count": {"$sum": 1}}}, {"$sort": {"_id": 1}}]))
    top_answers = list(collection.aggregate([{"$group": {"_id": "$answer", "count": {"$sum": 1}}}, {"$sort": {"count": -1}}, {"$limit": 12}]))
    return jsonify(
        {
            "total": total,
            "by_split": by_split,
            "by_type": by_type,
            "hop_counts": hop_counts,
            "top_answers": top_answers,
        }
    )


@app.get("/api/dashboard")
@login_required
def dashboard():
    split_type = list(
        collection.aggregate(
            [
                {"$group": {"_id": {"split": "$split", "type": "$type"}, "count": {"$sum": 1}}},
                {"$sort": {"_id.split": 1, "_id.type": 1}},
            ]
        )
    )
    answer_lengths = list(
        collection.aggregate(
            [
                {
                    "$bucket": {
                        "groupBy": "$answer_length",
                        "boundaries": [0, 1, 2, 4, 8, 16, 32, 1000],
                        "default": "1000+",
                        "output": {"count": {"$sum": 1}},
                    }
                }
            ]
        )
    )
    entity_counts = list(
        collection.aggregate(
            [
                {
                    "$bucket": {
                        "groupBy": "$entity_count",
                        "boundaries": [0, 5, 10, 15, 20, 30, 100],
                        "default": "100+",
                        "output": {"count": {"$sum": 1}},
                    }
                }
            ]
        )
    )
    sample = list(
        collection.aggregate(
            [
                {"$sample": {"size": 700}},
                {
                    "$project": {
                        "split": 1,
                        "type": 1,
                        "answer_length": 1,
                        "entity_count": 1,
                        "hop_count": 1,
                    }
                },
            ]
        )
    )
    return jsonify(
        {
            "split_type": split_type,
            "answer_lengths": answer_lengths,
            "entity_counts": entity_counts,
            "sample": [clean_doc(doc) for doc in sample],
        }
    )


@app.get("/api/clusters")
@login_required
def clusters():
    sample_size = min(parse_limit(500), 1000)
    docs = list(
        collection.aggregate(
            [
                {"$sample": {"size": sample_size}},
                {"$project": {"question": 1, "answer": 1, "type": 1, "split": 1}},
            ]
        )
    )
    if len(docs) < 8:
        return jsonify({"clusters": [], "points": []})

    texts = [f"{doc.get('question', '')} {doc.get('answer', '')}" for doc in docs]
    vectorizer = TfidfVectorizer(max_features=1200, stop_words="english")
    matrix = vectorizer.fit_transform(texts)
    cluster_count = max(2, min(6, len(docs) // 25))
    model = KMeans(n_clusters=cluster_count, random_state=42, n_init=10)
    labels = model.fit_predict(matrix)
    coords = TruncatedSVD(n_components=2, random_state=42).fit_transform(matrix)
    terms = vectorizer.get_feature_names_out()

    points = []
    for doc, label, coord in zip(docs, labels, coords):
        points.append(
            {
                "id": doc["_id"],
                "x": float(coord[0]),
                "y": float(coord[1]),
                "cluster": int(label),
                "type": doc.get("type", "unknown"),
                "split": doc.get("split", "unknown"),
                "question": doc.get("question", ""),
                "answer": doc.get("answer", ""),
            }
        )

    cluster_summaries = []
    for label in sorted(set(labels)):
        members = [point for point in points if point["cluster"] == int(label)]
        type_counts = Counter(point["type"] for point in members)
        center = model.cluster_centers_[int(label)]
        keyword_indexes = center.argsort()[-6:][::-1]
        cluster_summaries.append(
            {
                "cluster": int(label),
                "count": len(members),
                "main_type": type_counts.most_common(1)[0][0],
                "types": dict(type_counts),
                "keywords": [str(terms[index]) for index in keyword_indexes if center[index] > 0],
            }
        )

    return jsonify({"clusters": cluster_summaries, "points": points})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
