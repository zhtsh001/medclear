from __future__ import annotations

import os
import secrets
from datetime import date
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, url_for
from dotenv import load_dotenv

from services.audit_bridge import (
    AuditServiceError,
    load_result_json,
    run_final_audit,
    run_initial_audit,
)
from services.case_registry import create_case, ensure_case, get_case, list_cases, update_case
from services.private_profile_store import (
    PrivateProfileStoreError,
    load_private_profile,
    save_private_profile,
)
from services.student_profile_extractor import (
    StudentProfileExtractionError,
    calculate_age,
    extract_student_profile,
)

ROOT_DIR = Path(__file__).resolve().parent
INITIAL_UPLOAD_DIR = ROOT_DIR / "Immunization_Records"

load_dotenv(ROOT_DIR / ".env")

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024


def _is_pdf_upload(filename: str | None) -> bool:
    return bool(filename and filename.lower().endswith(".pdf"))


def _has_pdf_signature(uploaded_file) -> bool:
    signature = uploaded_file.stream.read(5)
    uploaded_file.stream.seek(0)
    return signature == b"%PDF-"


@app.route("/")
def index():
    return render_template("index.html")


@app.get("/student")
def student_home():
    return render_template("student_home.html", role="student")


@app.get("/school")
def school_dashboard():
    cases = list_cases()
    summary = {
        "total": len(cases),
        "pending": sum(case["school_review_status"] == "pending" for case in cases),
        "approved": sum(case["school_review_status"] == "approved" for case in cases),
        "follow_up": sum(
            case["school_review_status"] == "action_required" for case in cases
        ),
    }
    return render_template(
        "school_dashboard.html",
        cases=cases,
        summary=summary,
        role="school",
    )


@app.post("/cases/new")
def new_case():
    case = create_case()
    flash(f"Created new case: Record{case['record_id']}", "success")
    return redirect(url_for("student_case", record_id=case["record_id"]))


@app.post("/cases/open")
def open_case():
    raw_record_id = (request.form.get("record_id") or "").strip()

    try:
        record_id = int(raw_record_id)
    except ValueError:
        flash("Please enter a valid record number.", "error")
        return redirect(url_for("student_home"))

    case = get_case(record_id)
    if case is None:
        flash("That case does not exist yet. Create a new one first.", "error")
        return redirect(url_for("student_home"))

    return redirect(url_for("student_case", record_id=record_id))


@app.get("/cases/<int:record_id>")
def view_case(record_id: int):
    return redirect(url_for("student_case", record_id=record_id))


def _load_live_results(case):
    is_verified = case.get("profile_detection_status") == "verified"
    initial_result = (
        load_result_json(case.get("initial_result_path"))
        if is_verified and case.get("initial_result_source") == "live"
        else None
    )
    final_result = (
        load_result_json(case.get("final_result_path"))
        if is_verified and case.get("final_result_source") == "live"
        else None
    )
    return initial_result, final_result


@app.get("/student/cases/<int:record_id>")
def student_case(record_id: int):
    case = get_case(record_id)
    if case is None:
        flash("That case was not found.", "error")
        return redirect(url_for("student_home"))

    initial_result, final_result = _load_live_results(case)
    return render_template(
        "student_case.html",
        case=case,
        initial_result=initial_result,
        final_result=final_result,
        active_result=final_result or initial_result,
        role="student",
    )


@app.get("/school/cases/<int:record_id>")
def school_case(record_id: int):
    case = get_case(record_id)
    if case is None:
        flash("That case was not found.", "error")
        return redirect(url_for("school_dashboard"))

    initial_result, final_result = _load_live_results(case)
    return render_template(
        "school_case.html",
        case=case,
        initial_result=initial_result,
        final_result=final_result,
        active_result=final_result or initial_result,
        role="school",
    )


@app.post("/school/cases/<int:record_id>/decision")
def school_decision(record_id: int):
    case = get_case(record_id)
    decision = request.form.get("decision")

    if case is None:
        flash("That case was not found.", "error")
        return redirect(url_for("school_dashboard"))

    if decision not in {"approved", "action_required"}:
        flash("Please select a valid review decision.", "error")
        return redirect(url_for("school_case", record_id=record_id))

    if not case.get("has_initial_result") and not case.get("has_final_result"):
        flash("A live AI audit result is required before school review.", "error")
        return redirect(url_for("school_case", record_id=record_id))

    update_case(
        record_id,
        school_review_status=decision,
        school_review_stage="final" if case.get("has_final_result") else "initial",
        school_reviewed_at=date.today().isoformat(),
    )
    message = (
        "Case approved for clearance."
        if decision == "approved"
        else "Follow-up requested from student."
    )
    flash(message, "success")
    return redirect(url_for("school_case", record_id=record_id))


@app.post("/cases/<int:record_id>/initial-upload")
def upload_initial(record_id: int):
    case = ensure_case(record_id)
    uploaded_file = request.files.get("initial_pdf")

    if case.get("initial_pdf_path"):
        flash("This case already has an initial record. Create a new case to upload another record.", "error")
        return redirect(url_for("view_case", record_id=record_id))

    if (
        not uploaded_file
        or not _is_pdf_upload(uploaded_file.filename)
        or not _has_pdf_signature(uploaded_file)
    ):
        flash("Please upload a PDF file for the initial record.", "error")
        return redirect(url_for("view_case", record_id=record_id))

    INITIAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    initial_path = INITIAL_UPLOAD_DIR / f"Record{record_id}.pdf"
    uploaded_file.save(initial_path)

    update_case(
        record_id,
        age=None,
        initial_pdf_path=initial_path.relative_to(ROOT_DIR).as_posix(),
        profile_detection_status="processing",
        profile_detection_method=None,
        profile_detection_confidence=None,
        profile_error=None,
        initial_error=None,
    )

    try:
        profile = extract_student_profile(initial_path)
        save_private_profile(record_id, profile.date_of_birth)
    except StudentProfileExtractionError as exc:
        update_case(
            record_id,
            age=None,
            profile_detection_status="failed",
            profile_detection_method=None,
            profile_detection_confidence=None,
            profile_error=StudentProfileExtractionError.user_message,
        )
        app.logger.warning(
            "Profile detection failed for Record%s (%s)", record_id, type(exc).__name__
        )
        flash(StudentProfileExtractionError.user_message, "error")
        return redirect(url_for("view_case", record_id=record_id))
    except PrivateProfileStoreError as exc:
        update_case(
            record_id,
            age=None,
            profile_detection_status="failed",
            profile_detection_method=None,
            profile_detection_confidence=None,
            profile_error="Secure profile storage unavailable",
        )
        app.logger.error(
            "Private profile storage failed for Record%s (%s)", record_id, type(exc).__name__
        )
        flash("安全配置不可用，审核已停止", "error")
        return redirect(url_for("view_case", record_id=record_id))

    update_case(
        record_id,
        age=profile.student_age,
        initial_pdf_path=initial_path.relative_to(ROOT_DIR).as_posix(),
        profile_detection_status=profile.detection_status,
        profile_detection_method=profile.detection_method,
        profile_detection_confidence=profile.detection_confidence,
        profile_error=None,
    )

    try:
        audit_meta = run_initial_audit(
            record_id,
            profile.student_age,
        )
    except AuditServiceError as exc:
        update_case(record_id, initial_error="Audit service unavailable")
        app.logger.warning("Initial audit failed for Record%s (%s)", record_id, type(exc).__name__)
        flash("审核服务暂时不可用，请稍后重试", "error")
        return redirect(url_for("view_case", record_id=record_id))

    update_case(
        record_id,
        initial_result_path=audit_meta["output_path"],
        initial_result_source="live",
        initial_error=None,
        school_review_status="pending",
        school_review_stage="initial",
        school_reviewed_at=None,
    )
    flash(f"Initial audit finished for Record{record_id}.", "success")

    return redirect(url_for("view_case", record_id=record_id))


@app.post("/cases/<int:record_id>/supplement-upload")
def upload_supplement(record_id: int):
    case = ensure_case(record_id)
    uploaded_file = request.files.get("supplement_pdf")

    if not case.get("has_initial_result"):
        flash("Please complete the initial audit first.", "error")
        return redirect(url_for("view_case", record_id=record_id))

    if case.get("profile_detection_status") != "verified":
        flash(StudentProfileExtractionError.user_message, "error")
        return redirect(url_for("view_case", record_id=record_id))

    if (
        not uploaded_file
        or not _is_pdf_upload(uploaded_file.filename)
        or not _has_pdf_signature(uploaded_file)
    ):
        flash("Please upload a PDF file for the supplementary material.", "error")
        return redirect(url_for("view_case", record_id=record_id))

    try:
        private_profile = load_private_profile(record_id)
        if not private_profile:
            raise PrivateProfileStoreError("Verified DOB is unavailable.")
        date_of_birth = private_profile["date_of_birth"]
        student_age = calculate_age(date.fromisoformat(date_of_birth), date.today())
    except (PrivateProfileStoreError, ValueError, KeyError) as exc:
        app.logger.warning(
            "Private profile unavailable for Record%s (%s)", record_id, type(exc).__name__
        )
        flash("已验证的学生信息不可用，请创建新 Case 并重新上传初始材料", "error")
        return redirect(url_for("view_case", record_id=record_id))

    INITIAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    supplement_path = INITIAL_UPLOAD_DIR / f"Supplementary_Materials{record_id}.pdf"
    uploaded_file.save(supplement_path)

    update_case(
        record_id,
        age=student_age,
        supplement_pdf_path=supplement_path.relative_to(ROOT_DIR).as_posix(),
        final_error=None,
    )

    try:
        audit_meta = run_final_audit(record_id, student_age)
    except AuditServiceError as exc:
        update_case(record_id, final_error="Audit service unavailable")
        app.logger.warning("Final audit failed for Record%s (%s)", record_id, type(exc).__name__)
        flash("审核服务暂时不可用，请稍后重试", "error")
        return redirect(url_for("view_case", record_id=record_id))

    update_case(
        record_id,
        age=student_age,
        supplement_pdf_path=supplement_path.relative_to(ROOT_DIR).as_posix(),
        final_result_path=audit_meta["output_path"],
        final_result_source="live",
        final_error=None,
        school_review_status="pending",
        school_review_stage="final",
        school_reviewed_at=None,
    )

    flash(f"Final audit finished for Record{record_id}.", "success")

    return redirect(url_for("view_case", record_id=record_id))


if __name__ == "__main__":
    app.run(host="127.0.0.1", debug=False)
