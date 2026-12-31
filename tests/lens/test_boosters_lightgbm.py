"""End-to-end smoke tests for low-level LightGBM ``Booster`` objects.

LightGBM is deliberately *not* in the ``[dev]`` extra: GHSA-fhjh-xqqj-cjf5
(CVE-2026-92786) affects every release through 4.7.0 and has no patched
version yet. Install it by hand to run these tests
(``uv pip install lightgbm``); without it the module skips.
"""

from __future__ import annotations

import pytest
from sklearn.datasets import load_breast_cancer, load_diabetes
from sklearn.model_selection import train_test_split

lgb = pytest.importorskip("lightgbm")

# Importing the panels has to come *after* importorskip so the module-level
# skip kicks in cleanly on environments without lightgbm.
from model_landscape.lens.classifier import confusion_matrix, roc_auc  # noqa: E402
from model_landscape.lens.regressor import prediction_error  # noqa: E402

# ---------------------------------------------------------------------------
# Fixtures — train Boosters once per session
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def lgb_binary_booster():
    X, y = load_breast_cancer(return_X_y=True)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, random_state=0, test_size=0.3)
    dtrain = lgb.Dataset(X_tr, label=y_tr)
    booster = lgb.train(
        {"objective": "binary", "verbose": -1},
        dtrain,
        num_boost_round=20,
    )
    return booster, X_te, y_te


@pytest.fixture(scope="session")
def lgb_regression_booster():
    X, y = load_diabetes(return_X_y=True)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, random_state=0, test_size=0.3)
    dtrain = lgb.Dataset(X_tr, label=y_tr)
    booster = lgb.train(
        {"objective": "regression", "verbose": -1},
        dtrain,
        num_boost_round=30,
    )
    return booster, X_te, y_te


# ---------------------------------------------------------------------------
# LightGBM Booster
# ---------------------------------------------------------------------------


def test_lgb_booster_roc_auc(lgb_binary_booster):
    booster, X, y = lgb_binary_booster
    fig = roc_auc(booster, X, y)
    assert len(fig.data) >= 2


def test_lgb_booster_confusion_matrix(lgb_binary_booster):
    booster, X, y = lgb_binary_booster
    fig = confusion_matrix(booster, X, y)
    cm = fig.data[0].z
    assert sum(cm[0]) + sum(cm[1]) == len(y)


def test_lgb_booster_prediction_error(lgb_regression_booster):
    booster, X, y = lgb_regression_booster
    fig = prediction_error(booster, X, y)
    assert len(fig.data) == 3
