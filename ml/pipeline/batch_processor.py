"""Lightweight asynchronous batch processor for HR Bulk Resume Upload."""
import logging
import threading
import uuid
from pathlib import Path

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connections
from django.utils import timezone

from apps.applications.models import Application, ApplicationNote, BulkResumeItem, BulkUploadBatch
from apps.notifications.models import Notification
from ml.pipeline.analyzer import analyze_resume
from ml.pipeline.duplicate_detector import compute_sha256_file
from ml.pipeline.extractor import ResumeExtractionError

logger = logging.getLogger(__name__)
User = get_user_model()


def _get_or_create_bulk_candidate(entities: dict, item: BulkResumeItem) -> User:
    """Resolve or create a candidate user account for a bulk-uploaded resume."""
    email = (entities.get("email") or "").strip().lower()
    if not email:
        # Deterministic unique placeholder when email could not be extracted
        short_id = uuid.uuid4().hex[:10]
        email = f"candidate-{short_id}@bulk-import.local"

    existing = User.objects.filter(email__iexact=email).first()
    if existing:
        return existing

    full_name = (entities.get("name") or "").strip()
    parts = full_name.split() if full_name else []
    first_name = parts[0][:150] if parts else Path(item.original_filename).stem[:150]
    last_name = " ".join(parts[1:])[:150] if len(parts) > 1 else ""

    base_username = (email.split("@")[0] or "candidate")[:20]
    username = f"{base_username}_{uuid.uuid4().hex[:6]}"

    user = User(
        username=username,
        email=email,
        first_name=first_name,
        last_name=last_name,
        phone=(entities.get("phone") or "")[:30],
        role=User.Role.CANDIDATE,
        is_active=True,
    )
    user.set_unusable_password()
    user.save()
    return user


def process_bulk_item(item_id: int) -> None:
    """Process a single BulkResumeItem independently."""
    item = BulkResumeItem.objects.select_related("batch", "batch__job", "batch__recruiter").get(id=item_id)
    batch = item.batch
    job = batch.job

    item.processing_status = BulkResumeItem.ProcessingStatus.PROCESSING
    item.save(update_fields=["processing_status"])

    try:
        if not item.file:
            raise ResumeExtractionError("No file attached to batch item.")

        file_path = item.file.path
        file_hash = item.file_hash or compute_sha256_file(file_path)
        item.file_hash = file_hash

        # Duplicate check against existing applications for this job
        if Application.objects.filter(job=job, resume_hash=file_hash).exists():
            item.processing_status = BulkResumeItem.ProcessingStatus.DUPLICATE
            item.error_message = "Duplicate resume detected (matching SHA-256 hash for this job)."
            item.processed_at = timezone.now()
            item.save(update_fields=["file_hash", "processing_status", "error_message", "processed_at"])
            return

        analysis = analyze_resume(
            file_path=file_path,
            job_description=job.description,
            required_skills=job.required_skills if isinstance(job.required_skills, list) else [],
            min_experience=job.min_experience,
            required_education=job.required_education,
        )

        entities = analysis["extracted_entities"]
        candidate = _get_or_create_bulk_candidate(entities, item)

        try:
            application = Application.objects.create(
                job=job,
                candidate=candidate,
                resume=item.file.name,
                resume_hash=file_hash,
                status=Application.Status.APPLIED,
                ats_score=analysis["ats_score"],
                predicted_category=analysis["predicted_category"],
                category_confidence=analysis["category_confidence"],
                score_breakdown=analysis["score_breakdown"],
                matched_skills=analysis["matched_skills"],
                missing_skills=analysis["missing_skills"],
                extracted_entities=entities,
                suggestions=analysis["suggestions"],
                is_bulk_imported=True,
            )
        except IntegrityError:
            item.processing_status = BulkResumeItem.ProcessingStatus.DUPLICATE
            item.error_message = "Candidate has already applied to this job."
            item.processed_at = timezone.now()
            item.save(update_fields=["file_hash", "processing_status", "error_message", "processed_at"])
            return

        ApplicationNote.objects.create(
            application=application,
            author=batch.recruiter,
            note=f"Imported via Bulk Upload Batch #{batch.id} ({item.original_filename}).",
            is_activity=True,
        )

        item.application = application
        item.processing_status = BulkResumeItem.ProcessingStatus.COMPLETED
        item.processed_at = timezone.now()
        item.save(update_fields=["file_hash", "application", "processing_status", "processed_at"])

    except Exception as exc:
        logger.warning("Bulk item #%s (%s) failed: %s", item.id, item.original_filename, exc)
        item.processing_status = BulkResumeItem.ProcessingStatus.FAILED
        item.error_message = str(exc)[:500]
        item.processed_at = timezone.now()
        item.save(update_fields=["processing_status", "error_message", "processed_at"])


def process_bulk_batch(batch_id: int) -> None:
    """Process all pending items in a BulkUploadBatch sequentially and independently."""
    try:
        batch = BulkUploadBatch.objects.select_related("job", "recruiter").get(id=batch_id)
        batch.status = BulkUploadBatch.Status.PROCESSING
        batch.save(update_fields=["status"])

        pending_ids = list(
            batch.items.filter(processing_status=BulkResumeItem.ProcessingStatus.PENDING)
            .values_list("id", flat=True)
        )

        for item_id in pending_ids:
            process_bulk_item(item_id)
            # Refresh batch counters after each item for live progress polling
            batch.successful_files = batch.items.filter(
                processing_status=BulkResumeItem.ProcessingStatus.COMPLETED
            ).count()
            batch.failed_files = batch.items.filter(
                processing_status=BulkResumeItem.ProcessingStatus.FAILED
            ).count()
            batch.duplicate_files = batch.items.filter(
                processing_status=BulkResumeItem.ProcessingStatus.DUPLICATE
            ).count()
            batch.save(update_fields=["successful_files", "failed_files", "duplicate_files"])

        if batch.successful_files == 0 and batch.failed_files > 0:
            batch.status = BulkUploadBatch.Status.FAILED
        elif batch.failed_files > 0 or batch.duplicate_files > 0:
            batch.status = BulkUploadBatch.Status.PARTIAL
        else:
            batch.status = BulkUploadBatch.Status.COMPLETED
        batch.completed_at = timezone.now()
        batch.save(update_fields=["status", "completed_at"])

        Notification.objects.create(
            recipient=batch.recruiter,
            title=f"Bulk Upload Completed: {batch.job.title}",
            message=(
                f"Processed {batch.total_files} resumes: "
                f"{batch.successful_files} succeeded, "
                f"{batch.duplicate_files} duplicates, "
                f"{batch.failed_files} failed."
            ),
            notification_type=Notification.NotificationType.BULK_COMPLETED,
            link=f"/applications/bulk/{batch.id}/",
        )
    finally:
        connections.close_all()


def launch_bulk_batch_async(batch_id: int) -> threading.Thread:
    """Launch batch processing in a daemon background thread."""
    thread = threading.Thread(
        target=process_bulk_batch,
        args=(batch_id,),
        daemon=True,
        name=f"bulk-batch-{batch_id}",
    )
    thread.start()
    return thread
