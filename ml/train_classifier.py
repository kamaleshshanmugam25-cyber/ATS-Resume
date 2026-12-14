"""CLI script to train and evaluate the Resume Classification ML pipeline."""
import argparse
import json
from pathlib import Path

from ml.config import DATA_RAW_DIR
from ml.pipeline.classifier import train_resume_classifier


def main():
    parser = argparse.ArgumentParser(
        description="Train and compare ML models (LogReg, LinearSVM, NaiveBayes, RandomForest) for resume classification."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DATA_RAW_DIR / "Resume.csv",
        help="Path to Kaggle Resume Dataset CSV file (default: ml/data/raw/Resume.csv).",
    )
    parser.add_argument(
        "--text-col",
        default="Resume_str",
        help="Name of the column containing resume text (default: Resume_str).",
    )
    parser.add_argument(
        "--category-col",
        default="Category",
        help="Name of the column containing target category (default: Category).",
    )
    args = parser.parse_args()

    summary = train_resume_classifier(
        dataset_path=args.dataset,
        text_column=args.text_col,
        category_column=args.category_col,
    )
    print(json.dumps({
        "best_model": summary["best_model"],
        "best_accuracy": summary["best_accuracy"],
        "total_samples": summary["total_samples"],
        "num_classes": summary["num_classes"],
        "model_accuracies": {k: v["accuracy"] for k, v in summary["models"].items()},
    }, indent=2))


if __name__ == "__main__":
    main()
