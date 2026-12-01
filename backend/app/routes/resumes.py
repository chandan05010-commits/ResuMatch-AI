import os
import magic
import uuid as uuid_lib
import logging
from io import BytesIO
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    UploadFile,
    File,
    Query,
)
from fastapi.responses import StreamingResponse, FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from uuid import UUID
from pypdf import PdfReader
from datetime import datetime, timedelta
from jose import jwt, JWTError
from app.config import settings

from app.database.session import get_db
from app.auth.dependencies import get_current_user, get_current_user_optional
from app.models.user import User
from app.models.resume import Resume
from app.schemas.resume import (
    ResumeResponse,
    ResumeUploadResponse,
)
from app.schemas.auth import MessageResponse
from app.services.storage import get_storage_service, StorageService

logger = logging.getLogger(__name__)


router = APIRouter(tags=["resumes"])


ALLOWED_MIME_TYPES = ["application/pdf"]
ALLOWED_EXTENSIONS = [".pdf"]
MAGIC_BYTES_PDF = b"%PDF"


def _create_preview_token(resume_id: str, user_id: str) -> str:
    """Create a short-lived token for PDF preview access."""
    expire = datetime.utcnow() + timedelta(minutes=10)  # 10 minutes for iframe loading
    to_encode = {
        "sub": resume_id,
        "user_id": user_id,
        "type": "preview",
        "exp": expire,
    }
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def verify_preview_token(token: str) -> dict | None:
    """Verify a preview token and return its payload."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "preview":
            return None
        return payload
    except JWTError:
        return None


async def validate_pdf_file(file: UploadFile) -> tuple[bool, str, bytes]:
    """Validate PDF file and return its content."""

    filename = file.filename or ""
    ext = os.path.splitext(filename)[1].lower()

    # Check extension
    if ext not in ALLOWED_EXTENSIONS:
        return False, "Invalid file extension. Only PDF files are allowed.", b""

    # Check browser-provided MIME type
    if file.content_type not in ALLOWED_MIME_TYPES:
        return False, "Invalid MIME type. Only PDF files are allowed.", b""

    # Read file
    content = await file.read()

    # Check size
    if len(content) > settings.max_upload_size_bytes:
        return (
            False,
            f"File size exceeds {settings.max_upload_size_mb}MB limit.",
            b"",
        )

    # Check minimum size
    if len(content) < len(MAGIC_BYTES_PDF):
        return False, "Invalid PDF file.", b""

    # Check PDF magic bytes
    if not content.startswith(MAGIC_BYTES_PDF):
        return False, "Invalid PDF file. Magic bytes don't match.", b""

    # Check actual MIME type
    try:
        mime = magic.from_buffer(content, mime=True)
    except Exception:
        return False, "Unable to validate PDF file.", b""

    if mime != "application/pdf":
        return False, "File content is not a valid PDF.", b""

    return True, "", content


def generate_safe_filename(original_filename: str) -> str:
    """Generate a random safe filename."""

    ext = os.path.splitext(original_filename)[1].lower()
    random_name = uuid_lib.uuid4().hex

    return f"{random_name}{ext}"


def extract_pdf_text(content: bytes) -> tuple[str, dict]:
    """
    Extract text from PDF bytes.
    
    Returns:
        tuple: (extracted_text, metadata)
        metadata contains: page_count, has_images, avg_chars_per_page, 
                           is_likely_scanned, extraction_warnings
    """

    try:
        reader = PdfReader(BytesIO(content))

        pages_text = []
        total_chars = 0
        page_count = len(reader.pages)
        has_images = False
        extraction_warnings = []

        for i, page in enumerate(reader.pages):
            try:
                text = page.extract_text() or ""
                pages_text.append(text.strip())
                total_chars += len(text.strip())
                
                # Check for images on page
                if '/XObject' in page.get('/Resources', {}):
                    xobjects = page['/Resources']['/XObject'].get_object()
                    for obj in xobjects.values():
                        if obj.get('/Subtype') == '/Image':
                            has_images = True
                            break
                
            except Exception as e:
                extraction_warnings.append(f"Page {i+1}: {str(e)}")
                pages_text.append("")

        full_text = "\n\n".join(pages_text).strip()
        avg_chars_per_page = total_chars / max(page_count, 1)
        
        # Heuristic: if very few characters per page but has images, likely scanned
        is_likely_scanned = has_images and avg_chars_per_page < 50 and page_count > 0

        metadata = {
            "page_count": page_count,
            "has_images": has_images,
            "avg_chars_per_page": round(avg_chars_per_page, 1),
            "is_likely_scanned": is_likely_scanned,
            "extraction_warnings": extraction_warnings,
            "total_chars": total_chars,
        }

        return full_text, metadata

    except Exception as exc:
        raise ValueError("Unable to read or parse the PDF file.") from exc


@router.post(
    "/upload",
    response_model=ResumeUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_resume(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    storage: StorageService = Depends(get_storage_service),
):
    # Validate PDF
    is_valid, error_msg, content = await validate_pdf_file(file)

    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error_msg,
        )

    # Extract resume text
    try:
        extracted_text, extraction_metadata = extract_pdf_text(content)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    if not extracted_text:
        # Check if it's likely a scanned PDF
        if extraction_metadata.get("is_likely_scanned"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "This appears to be a scanned/image-only PDF with no extractable text. "
                    "OCR (Optical Character Recognition) is required to extract text from scanned documents. "
                    "Please upload a text-based PDF or use an OCR tool to convert your scanned PDF first."
                ),
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "No readable text was found in this PDF. "
                    "Please upload a text-based PDF instead of a scanned image PDF."
                ),
            )

    # Log extraction metadata for debugging
    if extraction_metadata.get("extraction_warnings"):
        logger.warning(f"PDF extraction warnings: {extraction_metadata['extraction_warnings']}")
    if extraction_metadata.get("is_likely_scanned"):
        logger.info(f"PDF appears to be scanned: {extraction_metadata}")

    # Generate safe filename
    original_filename = file.filename or "resume.pdf"

    # Determine storage path (local fallback)
    safe_filename = generate_safe_filename(original_filename)
    user_upload_dir = os.path.join(settings.upload_dir, str(current_user.id))
    os.makedirs(user_upload_dir, exist_ok=True)
    storage_path = os.path.join(user_upload_dir, safe_filename)

    # Save PDF locally as fallback
    try:
        with open(storage_path, "wb") as f:
            f.write(content)
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save resume file.",
        ) from exc

    # Upload to Cloudflare R2 if configured
    r2_key = None
    r2_public_url = None
    if storage.is_enabled():
        try:
            r2_key, r2_public_url = storage.upload_file(
                file_content=content,
                user_id=str(current_user.id),
                filename=original_filename,
                content_type=file.content_type or "application/pdf",
            )
            logger.info(f"Resume uploaded to R2: {r2_key}")
        except Exception as e:
            logger.warning(f"R2 upload failed, using local storage: {e}")

    # Create database record
    resume = Resume(
        user_id=current_user.id,
        filename=original_filename,
        file_size=len(content),
        content_type=file.content_type or "application/pdf",
        storage_path=storage_path,
        r2_key=r2_key,
        r2_public_url=r2_public_url,
        extracted_text=extracted_text,
        extraction_metadata=extraction_metadata,
    )

    try:
        db.add(resume)
        await db.commit()
        await db.refresh(resume)

    except Exception as exc:
        # Remove local file if database operation fails
        try:
            if os.path.exists(storage_path):
                os.remove(storage_path)
        except OSError:
            pass

        # Try to delete from R2 if uploaded
        if r2_key and storage.is_enabled():
            try:
                storage.delete_file(r2_key)
            except Exception:
                pass

        await db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save resume information.",
        ) from exc

    return ResumeUploadResponse(
        id=resume.id,
        filename=resume.filename,
        file_size=resume.file_size,
        message="Resume uploaded successfully",
    )


@router.get("", response_model=List[ResumeResponse])
async def list_resumes(
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if page < 1:
        page = 1

    if page_size < 1:
        page_size = 20

    page_size = min(page_size, 100)

    offset = (page - 1) * page_size

    result = await db.execute(
        select(Resume)
        .where(Resume.user_id == current_user.id)
        .order_by(Resume.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )

    return result.scalars().all()


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(
    resume_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Resume).where(
            Resume.id == resume_id,
            Resume.user_id == current_user.id,
        )
    )

    resume = result.scalar_one_or_none()

    if not resume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found",
        )

    return resume


@router.post("/{resume_id}/preview-token")
async def create_preview_token(
    resume_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generate a short-lived token for PDF preview (for iframe embedding)."""
    result = await db.execute(
        select(Resume).where(
            Resume.id == resume_id,
            Resume.user_id == current_user.id,
        )
    )

    resume = result.scalar_one_or_none()

    if not resume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found",
        )

    token = _create_preview_token(str(resume.id), str(current_user.id))
    return {"token": token, "expires_in": 600}  # 10 minutes


@router.get("/{resume_id}/preview")
async def preview_resume(
    resume_id: UUID,
    token: str | None = Query(None, description="Short-lived preview token"),
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
    storage: StorageService = Depends(get_storage_service),
):
    """Serve the original uploaded PDF for preview.
    
    Can be authenticated via:
    - Standard Bearer token (current_user dependency)
    - Short-lived preview token via query parameter (for iframe access)
    """
    logger.info(f"[PREVIEW] Request for resume_id={resume_id}, token_present={bool(token)}")
    resume_user_id = None
    if token:
        logger.info(f"[PREVIEW] Verifying preview token...")
        payload = verify_preview_token(token)
        if not payload:
            logger.warning(f"[PREVIEW] Invalid or expired preview token")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired preview token",
            )
        resume_user_id = UUID(payload.get("user_id"))
        logger.info(f"[PREVIEW] Token valid, user_id={resume_user_id}")
    else:
        # Fall back to standard auth
        logger.info(f"[PREVIEW] Using bearer auth, current_user={current_user.id if current_user else None}")
        if not current_user:
            logger.warning(f"[PREVIEW] No current user, unauthorized")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
            )
        resume_user_id = current_user.id

    try:
        logger.info(f"[PREVIEW] Querying database for resume_id={resume_id}, user_id={resume_user_id}")
        result = await db.execute(
            select(Resume).where(
                Resume.id == resume_id,
                Resume.user_id == resume_user_id,
            )
        )

        resume = result.scalar_one_or_none()

        if not resume:
            logger.warning(f"[PREVIEW] Resume not found in database")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resume not found",
            )

        logger.info(f"[PREVIEW] Found resume: id={resume.id}, filename={resume.filename}, r2_key={resume.r2_key}")

        # Try to serve from R2 if available
        if storage.is_enabled() and resume.r2_key:
            try:
                file_content = storage.download_file(resume.r2_key)
                logger.info(f"[PREVIEW] Serving PDF from R2: {resume.r2_key}")
                return StreamingResponse(
                    BytesIO(file_content),
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": f'inline; filename="{resume.filename}"',
                        "Cache-Control": "no-cache, no-store, must-revalidate",
                    },
                )
            except Exception as e:
                logger.warning(f"[PREVIEW] R2 download failed, falling back to local: {e}")

        # Fallback to local storage
        if not os.path.exists(resume.storage_path):
            logger.warning(f"[PREVIEW] File not found on disk: {resume.storage_path}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resume file not found on disk",
            )

        logger.info(f"[PREVIEW] Serving PDF from local storage")
        return FileResponse(
            resume.storage_path,
            media_type="application/pdf",
            filename=resume.filename,
            headers={
                "Content-Disposition": f'inline; filename="{resume.filename}"',
                "Cache-Control": "no-cache, no-store, must-revalidate",
            },
        )
    except HTTPException:
        # Re-raise HTTP exceptions (like 404) without converting to 500
        raise
    except Exception as e:
        logger.exception(f"[PREVIEW] Unexpected error: {e}")
        import traceback
        logger.error(f"[PREVIEW] Full traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to load PDF preview: {str(e)}"
        )


@router.delete("/{resume_id}", response_model=MessageResponse)
async def delete_resume(
    resume_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    storage: StorageService = Depends(get_storage_service),
):
    result = await db.execute(
        select(Resume).where(
            Resume.id == resume_id,
            Resume.user_id == current_user.id,
        )
    )

    resume = result.scalar_one_or_none()

    if not resume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found",
        )

    # Delete from R2 if available
    if storage.is_enabled() and resume.r2_key:
        try:
            storage.delete_file(resume.r2_key)
            logger.info(f"Deleted resume from R2: {resume.r2_key}")
        except Exception as e:
            logger.warning(f"R2 delete failed: {e}")

    # Delete local file
    try:
        if os.path.exists(resume.storage_path):
            os.remove(resume.storage_path)
    except OSError:
        pass

    # Delete database record
    await db.delete(resume)
    await db.commit()

    return MessageResponse(
        message="Resume deleted successfully"
    )