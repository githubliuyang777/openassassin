from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.middleware.auth_middleware import get_current_admin_user, get_current_user
from app.schemas.alb_log import (
    AlbLogExportRequest,
    AlbLogIpListResponse,
    AlbLogSourceCreate,
    AlbLogSourceResponse,
    AlbLogSourceUpdate,
    AlbLogTestResponse,
    AlbLogUriListResponse,
)
from app.services import alb_log_service, aws_service
from app.services.alb_log_service import AlbLogSourceNotFoundError
from app.services.aws_service import AwsError

router = APIRouter(prefix="/alb-logs", tags=["alb-logs"])


def _raise_query_error(exc: Exception):
    if isinstance(exc, AlbLogSourceNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, AwsError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.get("/regions")
def list_regions(_user: dict = Depends(get_current_user)):
    return {"regions": aws_service.list_aws_regions()}


@router.get("/sources", response_model=list[AlbLogSourceResponse])
def list_sources(
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    return alb_log_service.list_sources(db)


@router.post("/sources", response_model=AlbLogSourceResponse, status_code=status.HTTP_201_CREATED)
def create_source(
    data: AlbLogSourceCreate,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_admin_user),
):
    try:
        return alb_log_service.create_source(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.put("/sources/{source_id}", response_model=AlbLogSourceResponse)
def update_source(
    source_id: int,
    data: AlbLogSourceUpdate,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_admin_user),
):
    try:
        return alb_log_service.update_source(db, source_id, data)
    except (AlbLogSourceNotFoundError, ValueError) as exc:
        _raise_query_error(exc)


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(
    source_id: int,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_admin_user),
):
    try:
        alb_log_service.delete_source(db, source_id)
    except AlbLogSourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/sources/{source_id}/test", response_model=AlbLogTestResponse)
def test_source(
    source_id: int,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_admin_user),
):
    try:
        return alb_log_service.test_source(db, source_id)
    except (AlbLogSourceNotFoundError, ValueError, AwsError) as exc:
        _raise_query_error(exc)


@router.get("/ips", response_model=AlbLogIpListResponse)
def list_ips(
    source_id: int = Query(..., gt=0),
    start: str = Query(...),
    end: str = Query(...),
    ip: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    try:
        return alb_log_service.query_ips(db, source_id, start, end, ip, page, page_size)
    except (AlbLogSourceNotFoundError, ValueError, AwsError) as exc:
        _raise_query_error(exc)


@router.get("/ip-uris", response_model=AlbLogUriListResponse)
def list_ip_uris(
    source_id: int = Query(..., gt=0),
    start: str = Query(...),
    end: str = Query(...),
    ip: str = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    try:
        return alb_log_service.query_ip_uris(
            db, source_id, start, end, ip, page, page_size
        )
    except (AlbLogSourceNotFoundError, ValueError, AwsError) as exc:
        _raise_query_error(exc)


@router.post("/export")
def export_csv(
    body: AlbLogExportRequest,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    try:
        csv_content, filename = alb_log_service.export_csv(
            db, body.source_id, body.start, body.end, body.ip
        )
    except (AlbLogSourceNotFoundError, ValueError, AwsError) as exc:
        _raise_query_error(exc)
    return Response(
        content=csv_content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
