"""Canonical topics + concept mapping for cross-student leaderboards

Revision ID: 0012_canonical_topics
Revises: 0011_user_avatar
"""

from __future__ import annotations

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0012_canonical_topics"
down_revision = "0011_user_avatar"
branch_labels = None
depends_on = None


def _topics_seed() -> list[dict]:
    """Seed rows; embeddings filled at runtime by ensure_canonical_topic_embeddings."""
    rows: list[tuple[str, str, str]] = [
        ("knn", "K-Nearest Neighbors", "Instance-based classification and regression using the k closest training examples in feature space."),
        ("linear-regression", "Linear Regression", "Modeling a linear relationship between features and a continuous target variable."),
        ("logistic-regression", "Logistic Regression", "Classification using a logistic (sigmoid) link for binary or multinomial outcomes."),
        ("decision-trees", "Decision Trees", "Tree-structured models that split on features for classification or regression."),
        ("random-forest", "Random Forest", "Ensemble of decision trees trained with bagging and feature randomness."),
        ("svm", "Support Vector Machines", "Maximum-margin classifiers using kernels to separate classes."),
        ("naive-bayes", "Naive Bayes", "Probabilistic classifiers assuming conditional independence of features given the class."),
        ("gradient-boosting", "Gradient Boosting", "Sequential ensemble that fits weak learners to negative gradients of a loss."),
        ("neural-networks", "Neural Networks", "Layers of connected units with nonlinear activations for representation learning."),
        ("cross-validation", "Cross-Validation", "Resampling to estimate model performance and reduce overfitting to a single split."),
        ("overfitting", "Overfitting", "When a model fits training noise and generalizes poorly to new data."),
        ("precision-recall", "Precision and Recall", "Classification metrics for positive class quality and coverage."),
        ("k-means", "K-Means Clustering", "Partitioning data into k clusters by minimizing within-cluster variance."),
        ("pca", "Principal Component Analysis", "Linear dimensionality reduction via orthogonal axes of maximum variance."),
        ("regularization", "Regularization", "Penalties (e.g. L1/L2) to constrain model complexity and improve generalization."),
        ("gradient-descent", "Gradient Descent", "Optimization by stepping opposite to the gradient of a loss function."),
        ("confusion-matrix", "Confusion Matrix", "Tabular summary of predicted vs actual class counts."),
        ("roc-auc", "ROC and AUC", "Receiver operating characteristic curve and area under it for classifier ranking."),
        ("hyperparameter-tuning", "Hyperparameter Tuning", "Selecting model settings via search and validation."),
        ("feature-engineering", "Feature Engineering", "Constructing and transforming inputs to improve model performance."),
    ]
    out = []
    for slug, title, desc in rows:
        out.append(
            {
                "id": uuid.uuid4(),
                "slug": slug,
                "title": title,
                "description": desc,
                "embedding": None,
            }
        )
    return out


def upgrade() -> None:
    op.create_table(
        "canonical_topics",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "embedding",
            postgresql.ARRAY(sa.Float(precision=53)),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_canonical_topics_slug"),
    )
    op.create_index("ix_canonical_topics_slug", "canonical_topics", ["slug"])

    topics_tbl = sa.table(
        "canonical_topics",
        sa.column("id", postgresql.UUID),
        sa.column("slug", sa.String),
        sa.column("title", sa.String),
        sa.column("description", sa.Text),
        sa.column("embedding", postgresql.ARRAY(sa.Float)),
    )
    op.bulk_insert(topics_tbl, _topics_seed())

    op.add_column(
        "concepts",
        sa.Column(
            "canonical_topic_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.add_column(
        "concepts",
        sa.Column("canonical_match_score", sa.Float(precision=53), nullable=True),
    )
    op.create_foreign_key(
        "fk_concepts_canonical_topic_id",
        "concepts",
        "canonical_topics",
        ["canonical_topic_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_concepts_canonical_topic_id", "concepts", ["canonical_topic_id"])


def downgrade() -> None:
    op.drop_index("ix_concepts_canonical_topic_id", table_name="concepts")
    op.drop_constraint("fk_concepts_canonical_topic_id", "concepts", type_="foreignkey")
    op.drop_column("concepts", "canonical_match_score")
    op.drop_column("concepts", "canonical_topic_id")

    op.drop_index("ix_canonical_topics_slug", table_name="canonical_topics")
    op.drop_table("canonical_topics")
