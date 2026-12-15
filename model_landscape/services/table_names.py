from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TableNames:
    catalog: str
    schema: str

    @property
    def namespace(self) -> str:
        return f"{self.catalog}.{self.schema}"

    @property
    def monitor_configs(self) -> str:
        return f"{self.namespace}.monitor_configs"

    @property
    def drift_metrics(self) -> str:
        return f"{self.namespace}.drift_metrics"

    @property
    def quality_metrics(self) -> str:
        return f"{self.namespace}.quality_metrics"

    @property
    def quality_history(self) -> str:
        return f"{self.namespace}.quality_history"

    @property
    def daily_quality_profiles(self) -> str:
        return f"{self.namespace}.daily_quality_profiles"

    @property
    def daily_class_quality_profiles(self) -> str:
        return f"{self.namespace}.daily_class_quality_profiles"

    @property
    def daily_feature_profiles(self) -> str:
        return f"{self.namespace}.daily_feature_profiles"

    @property
    def daily_class_feature_profiles(self) -> str:
        return f"{self.namespace}.daily_class_feature_profiles"

    @property
    def daily_performance_profiles(self) -> str:
        return f"{self.namespace}.daily_performance_profiles"

    @property
    def daily_label_metrics(self) -> str:
        return f"{self.namespace}.daily_label_metrics"

    @property
    def performance_bin_specs(self) -> str:
        return f"{self.namespace}.performance_bin_specs"

    @property
    def performance_metrics(self) -> str:
        return f"{self.namespace}.performance_metrics"

    @property
    def incidents(self) -> str:
        return f"{self.namespace}.incidents"

    @property
    def incident_history(self) -> str:
        return f"{self.namespace}.incident_history"

    @property
    def incident_actions(self) -> str:
        return f"{self.namespace}.incident_actions"

    @property
    def unacknowledged_incidents_view(self) -> str:
        return f"{self.namespace}.unacknowledged_incidents"

    @property
    def refresh_runs(self) -> str:
        return f"{self.namespace}.refresh_runs"

    @property
    def comparison_windows(self) -> str:
        return f"{self.namespace}.comparison_windows"

    @property
    def monitor_runtime_state(self) -> str:
        return f"{self.namespace}.monitor_runtime_state"
