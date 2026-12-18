"""Small, reproducible EDA report used by the training command."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from src.data import NUMERIC_FEATURES, TARGET


def create_eda_plots(frame: pd.DataFrame, output_dir: str | Path) -> None:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")

    plt.figure(figsize=(6, 4))
    ax = sns.countplot(data=frame, x=TARGET, hue=TARGET, legend=False, palette="Set2")
    ax.set(title="Readmission class distribution", xlabel="Readmitted", ylabel="Patients")
    plt.tight_layout()
    plt.savefig(output / "class_distribution.png", dpi=160)
    plt.close()

    plt.figure(figsize=(9, 7))
    corr = frame[NUMERIC_FEATURES + [TARGET]].corr(numeric_only=True)
    sns.heatmap(corr, cmap="vlag", center=0, annot=True, fmt=".2f")
    plt.title("Numeric feature correlations")
    plt.tight_layout()
    plt.savefig(output / "correlation_heatmap.png", dpi=160)
    plt.close()

    plt.figure(figsize=(8, 4))
    sns.boxplot(data=frame, x=TARGET, y="age", hue=TARGET, legend=False, palette="Set2")
    plt.title("Age by readmission class")
    plt.tight_layout()
    plt.savefig(output / "age_by_readmission.png", dpi=160)
    plt.close()

    rates = (
        frame.groupby("num_inpatient_visits", observed=True)[TARGET]
        .mean()
        .reset_index()
    )
    plt.figure(figsize=(8, 4))
    sns.barplot(data=rates, x="num_inpatient_visits", y=TARGET, color="#4C78A8")
    plt.title("Readmission rate by prior inpatient visits")
    plt.ylabel("Readmission rate")
    plt.tight_layout()
    plt.savefig(output / "rate_by_inpatient_visits.png", dpi=160)
    plt.close()

