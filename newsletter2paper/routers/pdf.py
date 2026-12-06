""" 
PDF Router Module
Handles PDF generation endpoints using Go-based PDF service.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from typing import Optional, Dict, Any
from datetime import datetime, timezone
import logging
from pathlib import Path
from uuid import UUID

from services.auth import IssueAccess, require_admin, require_issue_access
from services.go_pdf_service import GoPDFService
from services import analytics_service as analytics

router = APIRouter(prefix="/pdf", tags=["pdf"])
pdf_service = GoPDFService(use_docker=True, shared_dir="/shared")


def _no_articles_detail(articles_data: Optional[dict]) -> str:
    """404 text when nothing is printable; says so when subscriber-only previews were left out."""
    skipped = (articles_data or {}).get('total_skipped', 0)
    if skipped:
        return ("No full articles found for the specified issue and date range "
                f"({skipped} subscriber-only {'post' if skipped == 1 else 'posts'} skipped)")
    return "No articles found for the specified issue and date range"


def _parse_date_param(value: Optional[str], param_name: str) -> Optional[datetime]:
    """Parse an ISO 8601 date string into a UTC-aware datetime."""
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid {param_name} format. Expected ISO 8601 (e.g. 2026-03-01 or 2026-03-01T00:00:00Z)"
        )


def _resolve_date_window(
    start_date_param: Optional[str],
    end_date_param: Optional[str],
    issue_info: dict,
    days_back: int,
) -> tuple[Optional[datetime], Optional[datetime]]:
    """
    Resolve the effective start/end dates for article fetching.

    Priority:
    1. Explicit query params (start_date / end_date)
    2. Saved custom dates on the issue (when frequency == 'custom')
    3. None / None  (caller falls back to days_back)

    Raises HTTPException 422 if start_date > end_date.
    """
    start = _parse_date_param(start_date_param, "start_date")
    end = _parse_date_param(end_date_param, "end_date")

    # Fall back to saved custom dates when no explicit params given
    if start is None and end is None and issue_info.get('frequency') == 'custom':
        raw_start = issue_info.get('custom_start_date')
        raw_end = issue_info.get('custom_end_date')
        if raw_start:
            start = _parse_date_param(raw_start, "custom_start_date")
        if raw_end:
            end = _parse_date_param(raw_end, "custom_end_date")

    if start is not None and end is not None and start > end:
        raise HTTPException(
            status_code=422,
            detail="start_date must be before end_date"
        )

    return start, end


class PDFGenerationError(Exception):
    """A render the Go service reported as failed; raised only to report it to Error tracking."""


@router.post("/generate/{issue_id}")
async def generate_pdf_for_issue(
    request: Request,
    issue_id: UUID,
    access: IssueAccess = Depends(require_issue_access),
    days_back: int = Query(7, description="Number of days to look back for articles (ignored when start_date/end_date are provided)"),
    max_articles_per_publication: int = Query(5, description="Maximum articles per publication"),
    layout_type: Optional[str] = Query(None, description="Layout type: 'newspaper' or 'essay' (overrides DB value if provided)"),
    remove_images: Optional[bool] = Query(None, description="Remove all images from PDF (overrides DB value if provided)"),
    output_filename: Optional[str] = Query(None, description="Custom output filename"),
    keep_html: bool = Query(False, description="Whether to keep intermediate HTML file"),
    verbose: bool = Query(False, description="Enable verbose logging"),
    start_date: Optional[str] = Query(None, description="ISO 8601 start date for article retrieval (e.g. 2026-03-01)"),
    end_date: Optional[str] = Query(None, description="ISO 8601 end date for article retrieval, inclusive (e.g. 2026-03-07)")
):
    """
    Generate a PDF from an issue's articles using the Go PDF service.
    Available to the issue's owner and to the holder of a guest issue's token. The PDF link
    is emailed to the issue's `target_email` only when the caller is the signed-in owner.
    
    Args:
        issue_id: UUID of the issue
        days_back: Number of days to look back for articles (used when start_date/end_date not provided)
        max_articles_per_publication: Maximum articles per publication
        layout_type: Layout type ('newspaper' or 'essay') - if not provided, uses value from DB
        remove_images: Remove all images from PDF - if not provided, uses value from DB
        output_filename: Custom output filename (without extension)
        keep_html: Whether to keep the intermediate HTML file (Go service handles this)
        verbose: Enable verbose output
        start_date: ISO 8601 start of date range for article retrieval
        end_date: ISO 8601 end of date range for article retrieval (treated as end-of-day UTC)
        
    Returns:
        dict: Result with success status, file paths, and metadata
    """
    issue_id = str(issue_id)
    try:
        user_identifier = f"user_{issue_id[:8]}"
        
        # Import RSS service here to avoid circular imports
        from services.rss_service import RSSService
        rss_service = RSSService()

        # Pre-fetch issue info to resolve custom date fallback before article fetch
        from services.database_service import DatabaseService
        db_service = DatabaseService()
        issue_result = db_service.client.table('issues').select('*').eq('id', issue_id).execute()
        if not issue_result.data:
            raise HTTPException(status_code=404, detail="Issue not found")
        issue_info_raw = issue_result.data[0]

        # Resolve effective date window (explicit params > saved custom dates > days_back)
        effective_start, effective_end = _resolve_date_window(
            start_date, end_date, issue_info_raw, days_back
        )
        
        # Fetch articles for the issue using RSS service
        articles_data = await rss_service.fetch_recent_articles_for_issue(
            issue_id,
            days_back=days_back,
            max_articles_per_publication=max_articles_per_publication,
            start_date=effective_start,
            end_date=effective_end
        )
        
        if not articles_data or articles_data['total_articles'] == 0:
            raise HTTPException(status_code=404, detail=_no_articles_detail(articles_data))
        
        issue_info = articles_data['issue']
        
        # Use layout_type from query parameter if provided, otherwise use format from DB
        effective_layout_type = layout_type if layout_type is not None else issue_info.get('format', 'newspaper')
        
        # Use remove_images from query parameter if provided, otherwise use value from DB
        effective_remove_images = remove_images if remove_images is not None else issue_info.get('remove_images', False)
        
        if verbose:
            logging.info(f"User {user_identifier} generating PDF for issue {issue_id} with layout {effective_layout_type}")
            if layout_type is not None:
                logging.info(f"Layout type overridden via query parameter: {layout_type}")
            else:
                logging.info(f"Using layout type from database: {effective_layout_type}")
            if remove_images is not None:
                logging.info(f"Remove images overridden via query parameter: {remove_images}")
            else:
                logging.info(f"Using remove_images from database: {effective_remove_images}")
            if effective_start:
                logging.info(f"Date window: {effective_start.isoformat()} → {(effective_end or 'now')}")
            else:
                logging.info(f"Date window: last {days_back} days")
        
        # Flatten articles from all publications
        all_articles = []
        for pub_id, pub_articles in articles_data['articles_by_publication'].items():
            all_articles.extend(pub_articles)
        
        if verbose:
            logging.info(f"Found {len(all_articles)} articles across {len(articles_data['articles_by_publication'])} publications")
        
        # Generate PDF using Go service
        result = await pdf_service.generate_pdf_from_issue(
            issue_id=issue_id,
            articles=all_articles,
            issue_info=issue_info,
            output_filename=output_filename,
            layout_type=effective_layout_type,
            remove_images=effective_remove_images,
            keep_html=keep_html,
            verbose=verbose
        )
        
        if not result['success']:
            if result.get('paywalled'):
                raise HTTPException(status_code=404, detail=result['error'])
            analytics.capture_exception(
                PDFGenerationError(result.get('error') or 'PDF generation failed'),
                *analytics.request_context(request, issue_id=issue_id, layout=effective_layout_type, stage='render'),
            )
            raise HTTPException(status_code=400, detail=result.get('error', 'PDF generation failed'))
        
        response = {
            "success": True,
            "message": "PDF generated successfully using Go service",
            "pdf_url": result['pdf_url'],
            "issue_info": {k: v for k, v in (result['issue_info'] or {}).items() if k != 'guest_token'},
            "articles_count": result['articles_count'],
            "layout_type": result.get('layout_type', effective_layout_type),
            "service": "go-pdf",
            "generated_by": user_identifier,
            "skipped_paywalled": articles_data.get('total_skipped', 0)
        }
        
        # Include HTML path if it was kept
        if result.get('html_path'):
            response['html_path'] = result['html_path']
            response['message'] += f" (HTML file kept at: {result['html_path']})"

        # Send email if the issue has a target_email configured
        target_email = issue_info.get('target_email')
        if access.is_owner and target_email and result.get('pdf_url') and not issue_info.get('target_email_verified_at'):
            # Only an address that confirmed (or the owner's own) gets mail; the PDF itself is unaffected.
            response['email_sent'] = False
            response['email_error'] = 'config: the delivery address has not been confirmed'
            response['email_error_kind'] = 'permanent'
        elif access.is_owner and target_email and result.get('pdf_url'):
            # Email failure must not break the PDF response; report its cause instead.
            from services.email_service import EmailService
            sent = EmailService().send(
                email_address=target_email,
                pdf_url=result['pdf_url'],
                subject=f"Your PDF is ready: {issue_info.get('title', 'Newsletter')}",
                issue_title=issue_info.get('title'),
            )
            response['email_sent'] = sent.ok
            if sent.ok:
                response['email_recipient'] = target_email
            else:
                logging.warning("Email delivery failed for issue %s: %s", issue_id, sent.error)
                response['email_error'] = sent.error
                response['email_error_kind'] = sent.error_kind

        return response
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logging.error(f"PDF generation failed: {e}", exc_info=True)
        analytics.capture_exception(e, *analytics.request_context(request, issue_id=issue_id, stage='generate'))
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")


@router.get("/download/{issue_id}")
async def download_pdf(
    issue_id: UUID,
    access: IssueAccess = Depends(require_issue_access),
    days_back: int = Query(7, description="Number of days to look back for articles"),
    max_articles_per_publication: int = Query(5, description="Maximum articles per publication"),
    layout_type: Optional[str] = Query(None, description="Layout type: 'newspaper' or 'essay' (overrides DB value if provided)"),
    remove_images: Optional[bool] = Query(None, description="Remove all images from PDF (overrides DB value if provided)"),
    output_filename: Optional[str] = Query(None, description="Custom output filename"),
    start_date: Optional[str] = Query(None, description="ISO 8601 start date for article retrieval"),
    end_date: Optional[str] = Query(None, description="ISO 8601 end date for article retrieval, inclusive")
):
    """
    Generate and download a PDF for an issue by redirecting to the Supabase storage URL.
    Available to the issue's owner and to the holder of a guest issue's token; never emails.
    """
    issue_id = str(issue_id)
    try:
        from services.rss_service import RSSService
        from services.database_service import DatabaseService
        rss_service = RSSService()

        db_service = DatabaseService()
        issue_result = db_service.client.table('issues').select('*').eq('id', issue_id).execute()
        if not issue_result.data:
            raise HTTPException(status_code=404, detail="Issue not found")
        issue_info_raw = issue_result.data[0]

        effective_start, effective_end = _resolve_date_window(
            start_date, end_date, issue_info_raw, days_back
        )

        # Fetch articles for the issue
        articles_data = await rss_service.fetch_recent_articles_for_issue(
            issue_id,
            days_back=days_back,
            max_articles_per_publication=max_articles_per_publication,
            start_date=effective_start,
            end_date=effective_end
        )
        
        if not articles_data or articles_data['total_articles'] == 0:
            raise HTTPException(status_code=404, detail=_no_articles_detail(articles_data))
        
        issue_info = articles_data['issue']
        
        # Use layout_type from query parameter if provided, otherwise use format from DB
        effective_layout_type = layout_type if layout_type is not None else issue_info.get('format', 'newspaper')
        
        # Use remove_images from query parameter if provided, otherwise use value from DB
        effective_remove_images = remove_images if remove_images is not None else issue_info.get('remove_images', False)
        
        # Flatten articles
        all_articles = []
        for pub_id, pub_articles in articles_data['articles_by_publication'].items():
            all_articles.extend(pub_articles)
        
        # Generate PDF
        result = await pdf_service.generate_pdf_from_issue(
            issue_id=issue_id,
            articles=all_articles,
            issue_info=issue_info,
            output_filename=output_filename,
            layout_type=effective_layout_type,
            remove_images=effective_remove_images,
            verbose=False
        )
        
        if not result['success']:
            raise HTTPException(status_code=400, detail=result.get('error', 'PDF generation failed'))
        
        pdf_url = result['pdf_url']
        if not pdf_url:
            raise HTTPException(status_code=404, detail="Generated PDF URL not found")
        
        # Redirect to the Supabase storage URL for direct download
        return RedirectResponse(url=pdf_url, status_code=302)
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logging.error(f"PDF download failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"PDF download failed: {str(e)}")


@router.get("/status/{issue_id}")
async def get_pdf_status(issue_id: UUID, access: IssueAccess = Depends(require_issue_access)):
    """
    Check PDF generation status for an issue.
    
    Args:
        issue_id: UUID of the issue
        
    Returns:
        dict: Status information about PDF generation capabilities
    """
    try:
        # Since PDFs are now generated on-demand and stored in Supabase storage,
        # this endpoint provides information about the generation capability
        return {
            "issue_id": str(issue_id),
            "storage_type": "supabase",
            "generation_available": True,
            "message": "PDFs are generated on-demand and stored in cloud storage",
            "endpoints": {
                "generate": f"/pdf/generate/{issue_id}",
                "download": f"/pdf/download/{issue_id}"
            }
        }
        
    except Exception as e:
        logging.error(f"PDF status check failed: {e}")
        raise HTTPException(status_code=500, detail=f"Status check failed: {str(e)}")


@router.get("/test-storage", dependencies=[Depends(require_admin)])
async def test_storage_access():
    """
    Test Supabase storage access for debugging.
    
    Returns:
        dict: Storage access test results
    """
    try:
        # Check bucket access
        bucket_info = pdf_service.storage_service.check_bucket_access()
        
        # Also test Go service connection
        go_service_test = pdf_service.test_connection()
        
        return {
            "storage_test": bucket_info,
            "go_service_test": go_service_test,
            "supabase_configured": True,
            "message": "Storage and Go service access test completed"
        }
        
    except Exception as e:
        logging.error(f"Test failed: {e}")
        return {
            "storage_test": {
                "success": False,
                "error": str(e)
            },
            "go_service_test": {
                "success": False,
                "error": str(e)
            },
            "supabase_configured": False,
            "message": f"Test failed: {str(e)}"
        }


@router.delete("/cleanup", dependencies=[Depends(require_admin)])
async def cleanup_old_files(days_old: int = Query(7, description="Delete local files older than this many days")):
    """
    Clean up old local files (HTML and any remaining PDFs).
    Note: PDFs are now stored in Supabase storage and need to be managed separately.
    
    Args:
        days_old: Delete local files older than this many days
        
    Returns:
        dict: Cleanup results
    """
    try:
        from datetime import datetime, timedelta
        
        cutoff_date = datetime.now() - timedelta(days=days_old)
        pdf_dir = pdf_service.output_dir
        
        deleted_files = []
        total_size_freed = 0
        
        # Clean up any remaining local PDF files (legacy)
        for pdf_file in pdf_dir.glob("*.pdf"):
            file_mtime = datetime.fromtimestamp(pdf_file.stat().st_mtime)
            if file_mtime < cutoff_date:
                file_size = pdf_file.stat().st_size
                pdf_file.unlink()
                deleted_files.append(pdf_file.name)
                total_size_freed += file_size
        
        # Clean up HTML files
        for html_file in pdf_dir.glob("*.html"):
            file_mtime = datetime.fromtimestamp(html_file.stat().st_mtime)
            if file_mtime < cutoff_date:
                file_size = html_file.stat().st_size
                html_file.unlink()
                deleted_files.append(html_file.name)
                total_size_freed += file_size
        
        return {
            "success": True,
            "files_deleted": len(deleted_files),
            "deleted_files": deleted_files,
            "total_size_freed_bytes": total_size_freed,
            "cutoff_date": cutoff_date.isoformat(),
            "note": "PDFs are now stored in Supabase storage. Cloud storage cleanup should be managed through Supabase console or API."
        }
        
    except Exception as e:
        logging.error(f"File cleanup failed: {e}")
        raise HTTPException(status_code=500, detail=f"Cleanup failed: {str(e)}")


@router.get("/memory/stats", dependencies=[Depends(require_admin)])
async def get_memory_stats():
    """
    Get current service status (Go service replaces memory management).
    
    Returns:
        dict: Service status information
    """
    try:
        go_status = pdf_service.test_connection()
        return {
            "success": True,
            "service": "go-pdf",
            "go_service_status": go_status,
            "message": "Using Go-based PDF generation (no Python memory management needed)"
        }
        
    except Exception as e:
        logging.error(f"Status check failed: {e}")
        raise HTTPException(status_code=500, detail=f"Status check failed: {str(e)}")
