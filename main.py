import os

os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from datasets import load_dataset

dataset = load_dataset(
    "hotpotqa/hotpot_qa",
    "distractor"
)

print(dataset)
train = dataset["train"]

train.to_json(
    "hotpotqa.json",
    orient="records"
)