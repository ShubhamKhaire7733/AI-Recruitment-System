"""Job Description CRUD routes + Resume Analysis pipeline."""

from flask import Blueprint, request, jsonify, current_app
from datetime import datetime, timezone
from bson import ObjectId
import os
import io
import re
import zipfile
import tempfile
import concurrent.futures
import pdfplumber
from werkzeug.utils import secure_filename

from database import Database
from middleware.auth import token_required

# --- Import the scoring engine ---
from functional_modules.pre_interview.resume_scoring import score_resume_semantic
from functional_modules.pre_interview.ai_detection import detect_ai_generated

jobs_bp = Blueprint("jobs", __name__, url_prefix="/api/jobs")


# ─── Helper: serialize ObjectId ───
def _serialize_job(job):
    """Convert MongoDB job doc to JSON-safe dict."""
    job["_id"] = str(job["_id"])
    job["created_by"] = str(job["created_by"])
    return job


def _serialize_candidate(c):
    """Convert a candidate doc for JSON."""
    c["_id"] = str(c["_id"])
    c["job_id"] = str(c["job_id"])
    return c


# ═══════════════════════════════════
#  JOB CRUD
# ═══════════════════════════════════

@jobs_bp.route("", methods=["POST"])
@token_required
def create_job(current_user):
    """Create a new job description."""
    try:
        data = request.get_json(silent=True)
        if not data:
            return jsonify({"message": "Invalid JSON body"}), 400

        title = data.get("title", "").strip()
        if not title:
            return jsonify({"message": "Job title is required"}), 400

        job = {
            "title": title,
            "description": data.get("description", "").strip(),
            "required_skills": [s.strip() for s in data.get("required_skills", []) if s.strip()],
            "required_years": data.get("required_years"),          # int or null
            "required_degree": data.get("required_degree"),        # str or null
            "preferred_field": data.get("preferred_field"),         # str or null
            "status": "open",
            "candidate_count": 0,
            "created_by": current_user["_id"],
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }

        db = Database.get_db()
        result = db.jobs.insert_one(job)

        job["_id"] = str(result.inserted_id)
        job["created_by"] = str(job["created_by"])

        return jsonify({"message": "Job created", "job": job}), 201

    except Exception:
        current_app.logger.exception("Create job error")
        return jsonify({"message": "Failed to create job"}), 500


@jobs_bp.route("", methods=["GET"])
@token_required
def list_jobs(current_user):
    """List all jobs created by the current user."""
    try:
        db = Database.get_db()
        jobs = list(db.jobs.find({"created_by": current_user["_id"]}).sort("created_at", -1))
        return jsonify({"jobs": [_serialize_job(j) for j in jobs]}), 200
    except Exception:
        current_app.logger.exception("List jobs error")
        return jsonify({"message": "Failed to list jobs"}), 500


@jobs_bp.route("/<job_id>", methods=["GET"])
@token_required
def get_job(current_user, job_id):
    """Get a single job with its candidates."""
    try:
        db = Database.get_db()
        job = db.jobs.find_one({"_id": ObjectId(job_id), "created_by": current_user["_id"]})
        if not job:
            return jsonify({"message": "Job not found"}), 404

        # Fetch candidates for this job
        candidates = list(
            db.candidates.find({"job_id": ObjectId(job_id)}).sort("rank", 1)
        )

        return jsonify({
            "job": _serialize_job(job),
            "candidates": [_serialize_candidate(c) for c in candidates],
        }), 200

    except Exception:
        current_app.logger.exception("Get job error")
        return jsonify({"message": "Failed to get job"}), 500


@jobs_bp.route("/<job_id>", methods=["DELETE"])
@token_required
def delete_job(current_user, job_id):
    """Delete a job and its candidates."""
    try:
        db = Database.get_db()
        result = db.jobs.delete_one({"_id": ObjectId(job_id), "created_by": current_user["_id"]})
        if result.deleted_count == 0:
            return jsonify({"message": "Job not found"}), 404

        db.candidates.delete_many({"job_id": ObjectId(job_id)})
        return jsonify({"message": "Job deleted"}), 200

    except Exception:
        current_app.logger.exception("Delete job error")
        return jsonify({"message": "Failed to delete job"}), 500


# ═══════════════════════════════════
#  RESUME ANALYSIS PIPELINE
# ═══════════════════════════════════

@jobs_bp.route("/<job_id>/analyze", methods=["POST"])
@token_required
def analyze_resumes(current_user, job_id):
    """
    Upload a ZIP of resumes → score each against the Job Description.
    Saves candidates to DB and returns ranked results.
    """
    try:
        db = Database.get_db()

        # ── Validate job ──
        job = db.jobs.find_one({"_id": ObjectId(job_id), "created_by": current_user["_id"]})
        if not job:
            return jsonify({"message": "Job not found"}), 404

        # ── Validate file ──
        if "file" not in request.files:
            return jsonify({"message": "No file part"}), 400

        uploaded = request.files["file"]
        if uploaded.filename == "":
            return jsonify({"message": "No selected file"}), 400

        filename = secure_filename(uploaded.filename)
        if not filename.lower().endswith(".zip"):
            return jsonify({"message": "Only .zip files allowed"}), 400

        # ── Extract PDFs from ZIP ──
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = os.path.join(tmpdir, filename)
            uploaded.save(zip_path)

            try:
                with zipfile.ZipFile(zip_path, "r") as z:
                    z.extractall(tmpdir)
            except zipfile.BadZipFile:
                return jsonify({"message": "Invalid zip file"}), 400

            pdf_paths = []
            for root, _, files in os.walk(tmpdir):
                for f in files:
                    if f.lower().endswith(".pdf"):
                        pdf_paths.append(os.path.join(root, f))

            if not pdf_paths:
                return jsonify({"message": "No PDF files found in the zip"}), 400

            print(f"\n📄 Analyzing {len(pdf_paths)} resumes for job: {job['title']}")

            # ── Build JD text for semantic matching ──
            jd_text = f"{job['title']}. {job.get('description', '')}. Required skills: {', '.join(job.get('required_skills', []))}"

            # ── Score each resume ──
            def _extract_email_from_text(text):
                """Extract the first valid email address from resume text."""
                if not text:
                    return None
                # Match standard email patterns, ignore common false-positives
                matches = re.findall(
                    r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}',
                    text
                )
                # Filter out common non-personal emails
                skip = {'example.com', 'email.com', 'domain.com', 'test.com', 'your'}
                for m in matches:
                    m_lower = m.lower()
                    if not any(s in m_lower for s in skip):
                        return m
                return matches[0] if matches else None

            def score_one(pdf_path):
                """Score a single PDF resume."""
                fname = os.path.basename(pdf_path)
                try:
                    with open(pdf_path, "rb") as f:
                        file_bytes = io.BytesIO(f.read())

                    result = score_resume_semantic(
                        resume_file=file_bytes,
                        filename=fname,
                        jd_skills=job.get("required_skills", []),
                        jd_text=jd_text,
                        required_years=job.get("required_years"),
                        required_degree=job.get("required_degree"),
                        preferred_field=job.get("preferred_field"),
                        use_semantic=True,
                    )
                    result["filename"] = fname

                    # ── AI Detection ──
                    try:
                        resume_text = result.get("_extracted_text", "")
                        if not resume_text:
                            # Re-extract text for AI detection
                            file_bytes.seek(0)
                            import pdfplumber as _pdf
                            with _pdf.open(file_bytes) as pdf:
                                resume_text = "\n".join(
                                    p.extract_text() or "" for p in pdf.pages
                                )
                        ai_result = detect_ai_generated(resume_text)
                        result["ai_detection"] = ai_result
                        # Apply AI penalty to total score
                        result["total_score"] = max(
                            0, result.get("total_score", 0) + ai_result.get("penalty", 0)
                        )
                    except Exception as ai_err:
                        print(f"  [WARN] AI detection skipped for {fname}: {ai_err}")
                        result["ai_detection"] = {"ai_score": 0, "classification": "skipped", "penalty": 0}

                    # ── Extract candidate email from resume text ──
                    try:
                        resume_text = result.get("_extracted_text", "")
                        if not resume_text:
                            file_bytes.seek(0)
                            import pdfplumber as _pdf
                            with _pdf.open(file_bytes) as pdf:
                                resume_text = "\n".join(
                                    p.extract_text() or "" for p in pdf.pages
                                )
                        result["candidate_email"] = _extract_email_from_text(resume_text)
                    except Exception:
                        result["candidate_email"] = None

                    return result

                except Exception as e:
                    print(f"  [FAIL] Error scoring {fname}: {e}")
                    return {"filename": fname, "error": str(e), "total_score": 0}

            # Run concurrently
            results = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(pdf_paths))) as ex:
                for r in ex.map(score_one, pdf_paths):
                    results.append(r)

            # Sort by total_score desc and assign ranks
            results.sort(key=lambda x: x.get("total_score", 0), reverse=True)
            for i, r in enumerate(results, 1):
                r["rank"] = i

            # ── Save candidates to DB ──
            # Clear previous candidates for this job
            db.candidates.delete_many({"job_id": ObjectId(job_id)})

            candidate_docs = []
            for r in results:
                doc = {
                    "job_id": ObjectId(job_id),
                    "filename": r.get("filename", "unknown"),
                    "candidate_email": r.get("candidate_email"),
                    "total_score": r.get("total_score", 0),
                    "base_score": r.get("base_score", 0),
                    "rank": r.get("rank", 0),
                    "recommendation": r.get("recommendation", {}),
                    "ai_detection": r.get("ai_detection", {}),
                    "skills": r.get("skills", {}),
                    "experience": r.get("experience", {}),
                    "education": r.get("education", {}),
                    "achievements": r.get("achievements", {}),
                    "semantic_fit": r.get("semantic_fit", {}),
                    "summary": r.get("summary", {}),
                    "error": r.get("error"),
                    "analyzed_at": datetime.now(timezone.utc),
                }
                candidate_docs.append(doc)

            if candidate_docs:
                db.candidates.insert_many(candidate_docs)

            # Update job candidate count
            db.jobs.update_one(
                {"_id": ObjectId(job_id)},
                {"$set": {
                    "candidate_count": len(candidate_docs),
                    "last_analyzed_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc),
                }}
            )

            print(f"  [OK] Scored {len(results)} candidates. Top score: {results[0]['total_score'] if results else 'N/A'}")

            # ── Return only the summary data (not the full insights) ──
            safe_results = []
            for r in results:
                safe_results.append({
                    "filename": r.get("filename"),
                    "candidate_email": r.get("candidate_email"),
                    "rank": r.get("rank"),
                    "total_score": r.get("total_score", 0),
                    "base_score": r.get("base_score", 0),
                    "recommendation": r.get("recommendation", {}),
                    "summary": r.get("summary", {}),
                    "ai_detection": r.get("ai_detection", {}),
                    "error": r.get("error"),
                })

            return jsonify({
                "message": f"Analyzed {len(results)} resumes",
                "job_id": job_id,
                "candidates": safe_results,
            }), 200

    except Exception:
        current_app.logger.exception("Analyze resumes error")
        return jsonify({"message": "Resume analysis failed"}), 500


# ═══════════════════════════════════
#  QUESTION GENERATION
# ═══════════════════════════════════

# Import question generator
from functional_modules.interview.question_generator import generate_questions


@jobs_bp.route("/<job_id>/candidates/<candidate_id>/questions", methods=["POST"])
@token_required
def gen_questions(current_user, job_id, candidate_id):
    """Generate interview questions for a specific candidate."""
    try:
        db = Database.get_db()

        # Validate job ownership
        job = db.jobs.find_one({"_id": ObjectId(job_id), "created_by": current_user["_id"]})
        if not job:
            return jsonify({"message": "Job not found"}), 404

        # Get candidate
        candidate = db.candidates.find_one({"_id": ObjectId(candidate_id), "job_id": ObjectId(job_id)})
        if not candidate:
            return jsonify({"message": "Candidate not found"}), 404

        # Build resume text from stored data
        resume_text = candidate.get("_extracted_text", "")
        if not resume_text:
            summary = candidate.get("summary", {})
            resume_text = f"""
Candidate: {candidate.get('filename', 'Unknown')}
Skills: {', '.join(candidate.get('skills', {}).get('matched', []))}
Experience: {candidate.get('experience', {}).get('years_of_experience', 'N/A')} years
Education: {candidate.get('education', {}).get('degree_level', 'N/A')}
"""

        jd_text = f"{job['title']}. {job.get('description', '')}. Required skills: {', '.join(job.get('required_skills', []))}"

        num = request.get_json(silent=True) or {}
        num_questions = num.get("num_questions", 5)

        result = generate_questions(
            resume_text=resume_text,
            jd_text=jd_text,
            skills=job.get("required_skills", []),
            num_questions=num_questions,
        )

        # Save questions to candidate document
        db.candidates.update_one(
            {"_id": ObjectId(candidate_id)},
            {"$set": {
                "questions": result["questions"],
                "questions_source": result["source"],
                "questions_generated_at": datetime.now(timezone.utc),
            }}
        )

        return jsonify({
            "message": f"Generated {len(result['questions'])} questions",
            "questions": result["questions"],
            "source": result["source"],
        }), 200

    except Exception:
        current_app.logger.exception("Question generation error")
        return jsonify({"message": "Failed to generate questions"}), 500


@jobs_bp.route("/<job_id>/candidates/<candidate_id>/questions", methods=["GET"])
@token_required
def get_questions(current_user, job_id, candidate_id):
    """Get stored questions for a candidate."""
    try:
        db = Database.get_db()

        job = db.jobs.find_one({"_id": ObjectId(job_id), "created_by": current_user["_id"]})
        if not job:
            return jsonify({"message": "Job not found"}), 404

        candidate = db.candidates.find_one({"_id": ObjectId(candidate_id), "job_id": ObjectId(job_id)})
        if not candidate:
            return jsonify({"message": "Candidate not found"}), 404

        questions = candidate.get("questions", [])
        return jsonify({
            "questions": questions,
            "source": candidate.get("questions_source", "none"),
        }), 200

    except Exception:
        current_app.logger.exception("Get questions error")
        return jsonify({"message": "Failed to get questions"}), 500


# ═══════════════════════════════════
#  POST-INTERVIEW RANKING
# ═══════════════════════════════════

from functional_modules.post_interview.ranking import rank_candidates


@jobs_bp.route("/<job_id>/rank", methods=["POST"])
@token_required
def rank_job_candidates(current_user, job_id):
    """Re-rank all candidates for a job using hybrid scoring (resume + interview)."""
    try:
        db = Database.get_db()

        job = db.jobs.find_one({"_id": ObjectId(job_id), "created_by": current_user["_id"]})
        if not job:
            return jsonify({"message": "Job not found"}), 404

        candidates = list(db.candidates.find({"job_id": ObjectId(job_id)}))
        if not candidates:
            return jsonify({"message": "No candidates to rank"}), 404

        ranked = rank_candidates(candidates)

        # Update DB with new hybrid scores and ranks
        for r in ranked:
            db.candidates.update_one(
                {"_id": r["_id"]},
                {"$set": {
                    "hybrid_score": r["hybrid_score"],
                    "hybrid_components": r["components"],
                    "final_rank": r["final_rank"],
                }}
            )

        # Serialize for response
        for r in ranked:
            r["_id"] = str(r["_id"])

        return jsonify({
            "message": f"Ranked {len(ranked)} candidates",
            "rankings": ranked,
        }), 200

    except Exception:
        current_app.logger.exception("Ranking error")
        return jsonify({"message": "Failed to rank candidates"}), 500


# ═══════════════════════════════════
#  DASHBOARD AGGREGATION
# ═══════════════════════════════════

@jobs_bp.route("/dashboard-stats", methods=["GET"])
@token_required
def dashboard_stats(current_user):
    """
    Single aggregation endpoint for the HR dashboard.
    Returns: stats, funnel, recent interviews, top skills, skill scores.
    """
    try:
        db = Database.get_db()
        user_id = current_user["_id"]

        # ── Jobs ──
        jobs = list(db.jobs.find({"created_by": user_id}))
        total_jobs = len(jobs)
        job_ids = [j["_id"] for j in jobs]

        if not job_ids:
            return jsonify({
                "stats": {
                    "total_jobs": 0, "total_applicants": 0,
                    "interviews_scheduled": 0, "interviews_completed": 0,
                    "shortlisted": 0, "avg_ai_score": 0,
                },
                "funnel": {
                    "applicants": 0, "interview_invited": 0,
                    "interview_completed": 0, "ai_evaluated": 0,
                    "shortlisted": 0,
                },
                "recent_interviews": [],
                "top_skills": [],
                "skill_scores": [],
                "jobs": [],
            }), 200

        # ── Candidates (all for user's jobs) ──
        all_candidates = list(db.candidates.find({"job_id": {"$in": job_ids}}))
        total_applicants = len(all_candidates)

        interviews_scheduled = sum(
            1 for c in all_candidates if c.get("interview_scheduled")
        )
        interviews_completed = sum(
            1 for c in all_candidates if c.get("interview_completed")
        )
        # Shortlisted = recommendation is "Strong Hire" or "Hire"
        shortlisted = sum(
            1 for c in all_candidates
            if c.get("interview_recommendation", "").lower() in ("strong hire", "hire")
            or c.get("recommendation", {}).get("decision", "").lower() in ("strong hire", "hire")
        )
        # AI evaluated = candidates that have an interview_score
        ai_evaluated = sum(
            1 for c in all_candidates
            if c.get("interview_score") is not None and c.get("interview_completed")
        )

        # Average AI interview score
        scored = [c["interview_score"] for c in all_candidates if c.get("interview_score")]
        avg_ai_score = round(sum(scored) / len(scored) * 10, 1) if scored else 0

        # ── Funnel ──
        funnel = {
            "applicants": total_applicants,
            "interview_invited": interviews_scheduled,
            "interview_completed": interviews_completed,
            "ai_evaluated": ai_evaluated,
            "shortlisted": shortlisted,
        }

        # ── Recent Interviews (5 most recent completed) ──
        recent_interviews_raw = list(
            db.interviews.find({
                "interviewer_id": user_id,
                "status": {"$in": ["completed", "reported"]},
            }).sort("completed_at", -1).limit(5)
        )

        recent_interviews = []
        for iv in recent_interviews_raw:
            # Look up job title
            iv_job = db.jobs.find_one({"_id": iv.get("job_id")})
            report = iv.get("report", {})
            recent_interviews.append({
                "candidate_name": iv.get("candidate_name", "Unknown"),
                "role": iv_job["title"] if iv_job else "Unknown",
                "ai_score": report.get("overall_score", 0),
                "recommendation": report.get("recommendation", "Pending"),
                "completed_at": iv.get("completed_at", "").isoformat() if iv.get("completed_at") else None,
                "interview_id": str(iv["_id"]),
            })

        # ── Top Skills (aggregated across all candidates) ──
        skill_counter = {}
        for c in all_candidates:
            skills_data = c.get("skills", {})
            matched = skills_data.get("matched_skills", [])
            for m in matched:
                sk = m.get("resume_skill") or m.get("jd_skill", "")
                if sk:
                    sk_lower = sk.lower()
                    skill_counter[sk_lower] = skill_counter.get(sk_lower, 0) + 1
            # Also count from summary
            top_sk = c.get("summary", {}).get("top_skills", [])
            for sk in top_sk:
                sk_lower = sk.lower()
                skill_counter[sk_lower] = skill_counter.get(sk_lower, 0) + 1

        top_skills = sorted(
            [{"skill": k.title(), "count": v} for k, v in skill_counter.items()],
            key=lambda x: x["count"], reverse=True,
        )[:10]

        # ── Skill Scores (avg interview scores by topic) ──
        topic_scores = {}
        topic_counts = {}
        for iv in db.interviews.find({
            "interviewer_id": user_id,
            "status": {"$in": ["completed", "reported"]},
        }):
            report = iv.get("report", {})
            ts = report.get("topic_scores", {})
            for topic, score in ts.items():
                if isinstance(score, (int, float)):
                    topic_scores[topic] = topic_scores.get(topic, 0) + score
                    topic_counts[topic] = topic_counts.get(topic, 0) + 1

        skill_scores = sorted(
            [
                {
                    "topic": t.replace("_", " ").title(),
                    "avg_score": round(topic_scores[t] / topic_counts[t] * 10, 1),
                }
                for t in topic_scores if topic_counts.get(t, 0) > 0
            ],
            key=lambda x: x["avg_score"], reverse=True,
        )[:8]

        # ── Per-job summary ──
        jobs_summary = []
        for j in jobs:
            jid = j["_id"]
            j_candidates = [c for c in all_candidates if c.get("job_id") == jid]
            j_scheduled = sum(1 for c in j_candidates if c.get("interview_scheduled"))
            j_completed = sum(1 for c in j_candidates if c.get("interview_completed"))
            j_shortlisted = sum(
                1 for c in j_candidates
                if c.get("interview_recommendation", "").lower() in ("strong hire", "hire")
                or c.get("recommendation", {}).get("decision", "").lower() in ("strong hire", "hire")
            )
            jobs_summary.append({
                "_id": str(jid),
                "title": j.get("title", ""),
                "status": j.get("status", "open"),
                "applicants": len(j_candidates),
                "interviews_scheduled": j_scheduled,
                "interviews_completed": j_completed,
                "shortlisted": j_shortlisted,
                "required_skills": j.get("required_skills", []),
                "created_at": j.get("created_at", "").isoformat() if j.get("created_at") else None,
            })

        return jsonify({
            "stats": {
                "total_jobs": total_jobs,
                "total_applicants": total_applicants,
                "interviews_scheduled": interviews_scheduled,
                "interviews_completed": interviews_completed,
                "shortlisted": shortlisted,
                "avg_ai_score": avg_ai_score,
            },
            "funnel": funnel,
            "recent_interviews": recent_interviews,
            "top_skills": top_skills,
            "skill_scores": skill_scores,
            "jobs": jobs_summary,
        }), 200

    except Exception:
        current_app.logger.exception("Dashboard stats error")
        return jsonify({"message": "Failed to load dashboard stats"}), 500

