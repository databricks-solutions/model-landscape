"""Classifier panels: ROC/AUC, confusion matrix, precision-recall, etc."""

from model_landscape.lens.classifier.class_prediction_error import class_prediction_error
from model_landscape.lens.classifier.classification_report import classification_report
from model_landscape.lens.classifier.confusion_matrix import confusion_matrix
from model_landscape.lens.classifier.discrimination_threshold import discrimination_threshold
from model_landscape.lens.classifier.precision_recall import precision_recall
from model_landscape.lens.classifier.roc_auc import roc_auc

__all__ = [
    "class_prediction_error",
    "classification_report",
    "confusion_matrix",
    "discrimination_threshold",
    "precision_recall",
    "roc_auc",
]
