from __future__ import annotations

import argparse

from model_landscape.services.control_plane import build_repository
from model_landscape.services.incident_alerts import IncidentAlertConfig, sync_incident_alert


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create control-plane catalog, schema, and tables")
    parser.add_argument("--catalog", required=False)
    parser.add_argument("--schema", required=False)
    parser.add_argument("--warehouse-id", required=False)
    parser.add_argument("--create-catalog", action="store_true")
    parser.add_argument(
        "--skip-incident-alert",
        action="store_true",
        help="Do not create or update the Databricks SQL alert for unacknowledged incidents.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    repository = build_repository(
        warehouse_id=args.warehouse_id or "",
        catalog=args.catalog,
        schema=args.schema,
    )
    repository.ensure_control_plane(create_catalog=args.create_catalog)
    print(
        "setup-control-plane complete: "
        f"{repository.table_names.catalog}.{repository.table_names.schema}"
    )
    if not args.skip_incident_alert:
        result = sync_incident_alert(
            repository.table_names,
            IncidentAlertConfig.from_settings(warehouse_id=args.warehouse_id or ""),
            repository=repository,
        )
        print(f"incident-alert {result.status}: {result.message}")
    return 0


if __name__ == "__main__":
    main()
