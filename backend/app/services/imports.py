"""Bounded CSV preview/commit with single-use factory/user tokens."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from app.api.v1.persistence_models import (
    ImportCommitResult,
    ImportIssue,
    ImportPreviewRequest,
    ImportPreviewResult,
    MachineWrite,
    OrderWrite,
    ProductWrite,
    SkillWrite,
    WorkerWrite,
)
from app.core.errors import AppError

ImportType = Literal["machines", "skills", "workers", "products", "orders"]
MAX_IMPORT_ROWS = 5_000
TEMPLATE_HEADERS: dict[ImportType, tuple[str, ...]] = {
    "skills": ("code", "name", "description", "active"),
    "machines": (
        "code",
        "name",
        "machine_type",
        "calendar_name",
        "hourly_cost_paise",
        "default_setup_minutes",
        "active",
    ),
    "workers": (
        "code",
        "display_name",
        "calendar_name",
        "regular_capacity_minutes",
        "max_overtime_minutes",
        "hourly_cost_paise",
        "ergonomic_exposure_limit",
        "active",
    ),
    "products": ("code", "name", "family_code", "active"),
    "orders": (
        "code",
        "product_code",
        "quantity",
        "release_at",
        "material_ready_at",
        "due_at",
        "priority",
        "late_penalty_paise_per_minute",
    ),
}

# One filled example row per type, column-aligned to TEMPLATE_HEADERS, with values that satisfy
# every constraint in the *Write models. Downloaded templates ship this row so users see the exact
# expected formats (uppercase codes, tz-aware ISO-8601 order dates, integer paise costs). The
# skills/products rows are self-contained; machines/workers/orders reference a calendar/product
# that must already exist in the factory, so they are meant to be edited before importing.
TEMPLATE_EXAMPLES: dict[ImportType, tuple[str, ...]] = {
    "skills": ("WELD", "Manual Welding", "Certified MIG/TIG welding", "true"),
    "machines": ("M-01", "Bandsaw 1", "BAND SAW", "General Shift", "15000", "10", "true"),
    "workers": ("W-01", "Asha Rao", "General Shift", "480", "60", "9000", "100", "true"),
    "products": ("P-100", "Steel Bracket", "BRACKETS", "true"),
    "orders": (
        "ORD-1001",
        "P-100",
        "50",
        "2026-09-01T08:00:00+05:30",
        "2026-09-01T08:00:00+05:30",
        "2026-09-05T17:00:00+05:30",
        "3",
        "100",
    ),
}


def csv_template(import_type: ImportType) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow(TEMPLATE_HEADERS[import_type])
    writer.writerow(TEMPLATE_EXAMPLES[import_type])
    return b"\xef\xbb\xbf" + stream.getvalue().encode("utf-8")


def _parse_bool(value: str, *, default: bool = True) -> bool:
    normalized = value.strip().lower()
    if not normalized:
        return default
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise ValueError("Expected true or false.")


def _integer(value: str, *, default: int = 0) -> int:
    return int(value.strip()) if value.strip() else default


def _reference_id(
    connection: Connection,
    factory_id: UUID,
    table: str,
    code_column: str,
    code: str,
    *,
    case_insensitive: bool = False,
) -> UUID:
    # Codes (e.g. product_code) are stored uppercase, so an uppercased equality match resolves them.
    # Calendars are referenced by their free-form name, which is not uppercased on write, so that
    # lookup must compare case-insensitively to resolve names like "General Shift".
    comparison = f"upper({code_column}) = :code" if case_insensitive else f"{code_column} = :code"
    result = connection.execute(
        text(
            f"select id from public.{table} where factory_id = :factory_id "
            f"and {comparison} and active"
        ),
        {"factory_id": factory_id, "code": code.strip().upper()},
    ).scalar_one_or_none()
    if result is None:
        raise LookupError(f"Reference {code!r} was not found.")
    return UUID(str(result))


def _normalize_row(
    connection: Connection,
    factory_id: UUID,
    import_type: ImportType,
    row: dict[str, str],
) -> dict[str, Any]:
    if import_type == "skills":
        return SkillWrite(
            code=row["code"].strip().upper(),
            name=row["name"].strip(),
            description=row.get("description", "").strip() or None,
            active=_parse_bool(row.get("active", "")),
        ).model_dump(mode="json")
    if import_type == "machines":
        calendar_id = _reference_id(
            connection,
            factory_id,
            "resource_calendars",
            "name",
            row["calendar_name"],
            case_insensitive=True,
        )
        return MachineWrite(
            code=row["code"].strip().upper(),
            name=row["name"].strip(),
            machine_type=row["machine_type"].strip().upper(),
            calendar_id=calendar_id,
            hourly_cost_paise=_integer(row.get("hourly_cost_paise", "")),
            default_setup_minutes=_integer(row.get("default_setup_minutes", "")),
            active=_parse_bool(row.get("active", "")),
        ).model_dump(mode="json")
    if import_type == "workers":
        calendar_id = _reference_id(
            connection,
            factory_id,
            "resource_calendars",
            "name",
            row["calendar_name"],
            case_insensitive=True,
        )
        return WorkerWrite(
            code=row["code"].strip().upper(),
            display_name=row["display_name"].strip(),
            calendar_id=calendar_id,
            regular_capacity_minutes=_integer(row["regular_capacity_minutes"]),
            max_overtime_minutes=_integer(row.get("max_overtime_minutes", "")),
            hourly_cost_paise=_integer(row.get("hourly_cost_paise", "")),
            ergonomic_exposure_limit=_integer(row["ergonomic_exposure_limit"]),
            active=_parse_bool(row.get("active", "")),
        ).model_dump(mode="json")
    if import_type == "products":
        return ProductWrite(
            code=row["code"].strip().upper(),
            name=row["name"].strip(),
            family_code=row.get("family_code", "").strip().upper() or None,
            active=_parse_bool(row.get("active", "")),
        ).model_dump(mode="json")
    product_id = _reference_id(
        connection, factory_id, "products", "product_code", row["product_code"]
    )
    return OrderWrite(
        code=row["code"].strip().upper(),
        product_id=product_id,
        quantity=_integer(row["quantity"]),
        release_at=row["release_at"].strip(),
        material_ready_at=row["material_ready_at"].strip(),
        due_at=row["due_at"].strip(),
        priority=_integer(row.get("priority", ""), default=3),
        late_penalty_paise_per_minute=_integer(row.get("late_penalty_paise_per_minute", "")),
    ).model_dump(mode="json")


def preview_import(
    engine: Engine,
    factory_id: UUID,
    user_id: UUID,
    request: ImportPreviewRequest,
) -> ImportPreviewResult:
    raw = request.csv_text.removeprefix("\ufeff")
    file_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    reader = csv.DictReader(io.StringIO(raw, newline=""))
    expected = set(TEMPLATE_HEADERS[request.import_type])
    supplied = set(reader.fieldnames or ())
    missing = sorted(expected - supplied)
    if missing:
        raise AppError(
            "INVALID_CSV_HEADER",
            "The CSV is missing required columns.",
            422,
            {"missing": missing},
        )
    rows = list(reader)
    if not rows:
        raise AppError("EMPTY_IMPORT", "The CSV has no data rows.", 422)
    if len(rows) > MAX_IMPORT_ROWS:
        raise AppError("IMPORT_TOO_LARGE", "The CSV exceeds the 5,000 row limit.", 413)
    normalized: list[dict[str, Any]] = []
    issues: list[ImportIssue] = []
    seen_codes: set[str] = set()
    with engine.begin() as connection:
        for row_number, row in enumerate(rows, start=2):
            code = (row.get("code") or "").strip().upper()
            if code in seen_codes:
                issues.append(
                    ImportIssue(
                        row=row_number,
                        column="code",
                        code="DUPLICATE_IN_FILE",
                        message="The code appears more than once in this file.",
                    )
                )
                continue
            seen_codes.add(code)
            try:
                normalized.append(_normalize_row(connection, factory_id, request.import_type, row))
            except (KeyError, ValueError, LookupError, ValidationError) as exc:
                issues.append(
                    ImportIssue(
                        row=row_number,
                        column="row",
                        code="ROW_INVALID",
                        message=str(exc)[:300],
                    )
                )
        token = uuid4()
        connection.execute(
            text(
                """
                insert into public.import_previews (
                    id, factory_id, user_id, import_type, mode, file_hash,
                    normalized_rows, validation_errors, expires_at
                ) values (
                    :id, :factory_id, :user_id, :import_type, :mode, :file_hash,
                    cast(:rows as jsonb), cast(:errors as jsonb), :expires_at
                )
                """
            ),
            {
                "id": token,
                "factory_id": factory_id,
                "user_id": user_id,
                "import_type": request.import_type,
                "mode": request.mode,
                "file_hash": file_hash,
                "rows": json.dumps(normalized, sort_keys=True, separators=(",", ":")),
                "errors": json.dumps(
                    [item.model_dump(mode="json", by_alias=True) for item in issues],
                    sort_keys=True,
                    separators=(",", ":"),
                ),
                "expires_at": datetime.now(UTC) + timedelta(minutes=15),
            },
        )
    return ImportPreviewResult(
        import_token=token,
        import_type=request.import_type,
        valid=not issues,
        rows=len(rows),
        valid_rows=len(normalized),
        error_rows=len(issues),
        errors=issues,
    )


def _insert_row(
    connection: Connection,
    factory_id: UUID,
    import_type: ImportType,
    row: dict[str, Any],
    mode: str,
) -> tuple[int, int]:
    conflict = "do nothing" if mode == "create_only" else "do update set "
    if import_type == "skills":
        if mode == "upsert":
            conflict += (
                "name = excluded.name, description = excluded.description, active = excluded.active"
            )
        result = connection.execute(
            text(
                """
                insert into public.skills (factory_id, code, name, description, active)
                values (:factory_id, :code, :name, :description, :active)
                on conflict (factory_id, code) """
                + conflict
                + " returning (xmax = 0) as created"
            ),
            {"factory_id": factory_id, **row},
        ).scalar_one_or_none()
    elif import_type == "machines":
        if mode == "upsert":
            conflict += (
                "name = excluded.name, machine_type = excluded.machine_type, "
                "calendar_id = excluded.calendar_id, "
                "hourly_cost_paise = excluded.hourly_cost_paise, "
                "default_setup_minutes = excluded.default_setup_minutes, active = excluded.active"
            )
        result = connection.execute(
            text(
                """
                insert into public.machines (
                    factory_id, machine_code, name, machine_type, calendar_id,
                    hourly_cost_paise, default_setup_minutes, active
                ) values (
                    :factory_id, :code, :name, :machine_type, :calendar_id,
                    :hourly_cost_paise, :default_setup_minutes, :active
                ) on conflict (factory_id, machine_code) """
                + conflict
                + " returning (xmax = 0) as created"
            ),
            {"factory_id": factory_id, **row},
        ).scalar_one_or_none()
    elif import_type == "workers":
        if mode == "upsert":
            conflict += (
                "display_name = excluded.display_name, calendar_id = excluded.calendar_id, "
                "regular_capacity_minutes_per_day = excluded.regular_capacity_minutes_per_day, "
                "max_overtime_minutes_per_day = excluded.max_overtime_minutes_per_day, "
                "hourly_cost_paise = excluded.hourly_cost_paise, "
                "risk_exposure_limit_per_day = excluded.risk_exposure_limit_per_day, "
                "active = excluded.active"
            )
        parameters = {
            "factory_id": factory_id,
            "code": row["code"],
            "display_name": row["display_name"],
            "calendar_id": row["calendar_id"],
            "regular_capacity_minutes_per_day": row["regular_capacity_minutes"],
            "max_overtime_minutes_per_day": row["max_overtime_minutes"],
            "hourly_cost_paise": row["hourly_cost_paise"],
            "risk_exposure_limit_per_day": row["ergonomic_exposure_limit"],
            "active": row["active"],
        }
        result = connection.execute(
            text(
                """
                insert into public.workers (
                    factory_id, worker_code, display_name, calendar_id,
                    regular_capacity_minutes_per_day, max_overtime_minutes_per_day,
                    hourly_cost_paise, risk_exposure_limit_per_day, active
                ) values (
                    :factory_id, :code, :display_name, :calendar_id,
                    :regular_capacity_minutes_per_day, :max_overtime_minutes_per_day,
                    :hourly_cost_paise, :risk_exposure_limit_per_day, :active
                ) on conflict (factory_id, worker_code) """
                + conflict
                + " returning (xmax = 0) as created"
            ),
            parameters,
        ).scalar_one_or_none()
    elif import_type == "products":
        if mode == "upsert":
            conflict += (
                "name = excluded.name, family_code = excluded.family_code, active = excluded.active"
            )
        result = connection.execute(
            text(
                """
                insert into public.products (factory_id, product_code, name, family_code, active)
                values (:factory_id, :code, :name, :family_code, :active)
                on conflict (factory_id, product_code) """
                + conflict
                + " returning (xmax = 0) as created"
            ),
            {"factory_id": factory_id, **row},
        ).scalar_one_or_none()
    else:
        product = connection.execute(
            text(
                "select route_version from public.products "
                "where factory_id = :factory_id and id = :product_id and active"
            ),
            {"factory_id": factory_id, "product_id": row["product_id"]},
        ).scalar_one_or_none()
        if product is None:
            raise AppError("REFERENCE_NOT_FOUND", "An order product is no longer available.", 422)
        if mode == "upsert":
            conflict += (
                "quantity = excluded.quantity, release_at = excluded.release_at, "
                "material_ready_at = excluded.material_ready_at, due_at = excluded.due_at, "
                "priority = excluded.priority, "
                "late_penalty_paise_per_minute = excluded.late_penalty_paise_per_minute"
            )
        result = connection.execute(
            text(
                """
                insert into public.orders (
                    factory_id, order_code, product_id, quantity, release_at,
                    material_ready_at, due_at, priority, late_penalty_paise_per_minute,
                    status, routing_version_snapshot, routing_snapshot
                ) values (
                    :factory_id, :code, :product_id, :quantity, :release_at,
                    :material_ready_at, :due_at, :priority, :late_penalty_paise_per_minute,
                    'DRAFT', :route_version, '{}'::jsonb
                ) on conflict (factory_id, order_code) """
                + conflict
                + " returning (xmax = 0) as created"
            ),
            {"factory_id": factory_id, "route_version": product, **row},
        ).scalar_one_or_none()
    if result is None:
        return 0, 0
    return (1, 0) if result else (0, 1)


def commit_import(
    engine: Engine,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    token: UUID,
) -> ImportCommitResult:
    try:
        with engine.begin() as connection:
            preview = (
                connection.execute(
                    text(
                        """
                    select import_type, mode, file_hash, normalized_rows, validation_errors,
                           expires_at, consumed_at
                    from public.import_previews
                    where id = :id and factory_id = :factory_id and user_id = :user_id
                    for update
                    """
                    ),
                    {"id": token, "factory_id": factory_id, "user_id": user_id},
                )
                .mappings()
                .one_or_none()
            )
            if preview is None:
                raise AppError("IMPORT_TOKEN_INVALID", "Import preview token was not found.", 404)
            if preview["consumed_at"] is not None:
                raise AppError("IMPORT_TOKEN_USED", "Import preview token was already used.", 409)
            if preview["expires_at"] <= datetime.now(UTC):
                raise AppError("IMPORT_TOKEN_EXPIRED", "Import preview token has expired.", 409)
            if preview["validation_errors"]:
                raise AppError("IMPORT_HAS_ERRORS", "Fix preview errors before committing.", 422)
            import_type: ImportType = preview["import_type"]
            created = 0
            updated = 0
            for row in preview["normalized_rows"]:
                added, changed = _insert_row(
                    connection, factory_id, import_type, row, preview["mode"]
                )
                created += added
                updated += changed
            connection.execute(
                text("update public.import_previews set consumed_at = now() where id = :id"),
                {"id": token},
            )
            connection.execute(
                text(
                    """
                    insert into public.audit_logs (
                        factory_id, user_id, action, entity_type, entity_id, request_id, summary
                    ) values (
                        :factory_id, :user_id, 'IMPORT_COMMITTED', 'import', :id, :request_id,
                        jsonb_build_object(
                            'type', cast(:type as text), 'fileHash', cast(:file_hash as text),
                            'created', cast(:created as integer),
                            'updated', cast(:updated as integer)
                        )
                    )
                    """
                ),
                {
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "id": token,
                    "request_id": request_id,
                    "type": import_type,
                    "file_hash": preview["file_hash"],
                    "created": created,
                    "updated": updated,
                },
            )
    except IntegrityError as exc:
        raise AppError(
            "IMPORT_CONFLICT",
            "The import conflicts with current data; no rows were committed.",
            409,
        ) from exc
    total = len(preview["normalized_rows"])
    return ImportCommitResult(
        created=created,
        updated=updated,
        unchanged=total - created - updated,
        skipped=0,
    )
