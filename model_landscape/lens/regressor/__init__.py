"""Regressor panels: prediction error, residuals, alpha selection."""

from model_landscape.lens.regressor.alpha_selection import alpha_selection
from model_landscape.lens.regressor.prediction_error import prediction_error
from model_landscape.lens.regressor.residuals import residuals

__all__ = ["alpha_selection", "prediction_error", "residuals"]
