import re
from copy import deepcopy
from types import SimpleNamespace

from bson import ObjectId


def matches(document, query):
    for key, expected in query.items():
        if key == "$and" and not all(matches(document, item) for item in expected):
            return False
        if key == "$or" and not any(matches(document, item) for item in expected):
            return False
        if key.startswith("$"):
            continue
        value = document.get(key)
        if isinstance(expected, dict):
            for operator, operand in expected.items():
                if operator == "$ne" and value == operand:
                    return False
                if operator == "$regex":
                    flags = re.IGNORECASE if expected.get("$options") == "i" else 0
                    if value is None or re.search(operand, str(value), flags) is None:
                        return False
                if operator == "$gte" and (value is None or value < operand):
                    return False
                if operator == "$lt" and (value is None or value >= operand):
                    return False
        elif value != expected:
            return False
    return True


class Cursor:
    def __init__(self, documents):
        self.documents = documents

    def sort(self, key, direction=1):
        self.documents.sort(
            key=lambda item: (item.get(key) is None, item.get(key)),
            reverse=direction < 0,
        )
        return self

    def limit(self, count):
        self.documents = self.documents[:count]
        return self

    def __iter__(self):
        return iter(self.documents)


class Collection:
    def __init__(self):
        self.documents = []

    def create_index(self, *_args, **_kwargs):
        return None

    def find_one(self, query):
        return next((deepcopy(item) for item in self.documents if matches(item, query)), None)

    def find(self, query=None):
        query = query or {}
        return Cursor([deepcopy(item) for item in self.documents if matches(item, query)])

    def count_documents(self, query):
        return sum(matches(item, query) for item in self.documents)

    def insert_one(self, document):
        stored = deepcopy(document)
        stored.setdefault("_id", ObjectId())
        self.documents.append(stored)
        return SimpleNamespace(inserted_id=stored["_id"])

    def update_one(self, query, update, upsert=False):
        for document in self.documents:
            if matches(document, query):
                document.update(deepcopy(update.get("$set", {})))
                return SimpleNamespace(matched_count=1, modified_count=1)
        if upsert:
            document = {key: value for key, value in query.items() if not key.startswith("$")}
            document.update(deepcopy(update.get("$set", {})))
            self.insert_one(document)
            return SimpleNamespace(matched_count=0, modified_count=0)
        return SimpleNamespace(matched_count=0, modified_count=0)

    def delete_one(self, query):
        for index, document in enumerate(self.documents):
            if matches(document, query):
                del self.documents[index]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)


class Database:
    def __init__(self):
        self.collections = {}

    def __getitem__(self, name):
        return self.collections.setdefault(name, Collection())

    def __getattr__(self, name):
        return self[name]


class Client:
    def __init__(self, *_args, **_kwargs):
        self.database = Database()
        self.admin = SimpleNamespace(command=lambda _name: {"ok": 1})

    def __getitem__(self, _name):
        return self.database

    def close(self):
        return None
