from datetime import datetime, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..domain import INCIDENT_TAXONOMY, IncidentStatus
from ..config import settings


def resolve_borough(db: Session, latitude: float, longitude: float) -> str:
    point = func.ST_SetSRID(func.ST_Point(longitude, latitude), 4326)
    authority = db.scalar(select(models.Authority).where(
        models.Authority.boundary.is_not(None),
        func.ST_Covers(models.Authority.boundary, point),
    ).limit(1))
    if authority:
        return authority.borough
    if longitude < -0.15:
        return "Camden"
    if longitude < -0.08:
        return "Westminster"
    return "City of London"


def create_report(db: Session, incident: models.Incident) -> models.Report:
    existing = db.scalar(select(models.Report).where(models.Report.incident_id == incident.id))
    if existing:
        return existing
    borough = resolve_borough(db, incident.latitude, incident.longitude)
    authority = db.scalar(
        select(models.Authority)
        .where(models.Authority.borough == borough)
        .order_by(models.Authority.ons_code.is_(None), models.Authority.id)
    )
    if authority is None:
        authority = models.Authority(
            name=f"{borough} Council (demo)", borough=borough,
            categories=list(INCIDENT_TAXONOMY), contact_email="operator@example.test"
        )
        db.add(authority)
        db.flush()
    report = models.Report(
        incident_id=incident.id,
        authority_id=authority.id,
        status="DRAFT",
        payload={
            "category": incident.category,
            "subcategory": incident.subcategory,
            "location": {"latitude": incident.latitude, "longitude": incident.longitude},
            "evidence_hash": incident.incident_hash,
            "description": f"Community-verified {incident.title.lower()}",
        },
    )
    db.add(report)
    return report


def submit_report(db: Session, incident: models.Incident, report: models.Report) -> None:
    external_reference: str
    if settings.reporting_mode == "open311":
        endpoint = settings.reporting_endpoint_url
        if not endpoint:
            raise RuntimeError("REPORTING_ENDPOINT_URL is required for Open311")
        response = httpx.post(endpoint, data={
            "api_key": settings.reporting_api_key or "",
            "service_code": incident.subcategory,
            "lat": incident.latitude,
            "long": incident.longitude,
            "description": report.payload["description"],
            "media_url": incident.evidence_frame.image_url,
        }, timeout=30)
        response.raise_for_status()
        payload = response.json()
        item = payload[0] if isinstance(payload, list) else payload
        external_reference = str(item.get("service_request_id") or item.get("id"))
        if not external_reference or external_reference == "None":
            raise RuntimeError("Open311 response did not contain a service_request_id")
    elif settings.reporting_mode == "webhook":
        if not settings.reporting_endpoint_url:
            raise RuntimeError("REPORTING_ENDPOINT_URL is required for webhook reporting")
        headers = {"Authorization": f"Bearer {settings.reporting_api_key}"} if settings.reporting_api_key else {}
        response = httpx.post(settings.reporting_endpoint_url, json=report.payload, headers=headers, timeout=30)
        response.raise_for_status()
        external_reference = str(response.json().get("reference"))
    else:
        external_reference = f"DEMO-{incident.id:06d}"
    report.status = "SUBMITTED"
    report.submitted_at = datetime.now(timezone.utc)
    report.external_reference = external_reference
    incident.status = IncidentStatus.REPORTED.value
    db.add(models.IncidentStatusHistory(incident_id=incident.id, status=IncidentStatus.REPORTED.value))
