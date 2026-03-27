"""
Interview Routes Blueprint — Adaptive AI Interview.

Routes: start, transcribe, next question, report, get status,
        schedule (with email invite), join (public candidate access).
"""

from flask import Blueprint, request, jsonify, current_app, send_file
from datetime import datetime, timezone, timedelta
from bson import ObjectId
import os
import uuid
import io

from database import Database
from middleware.auth import token_required

# Import interview modules
from functional_modules.interview.adaptive_interviewer import (
    generate_first_question,
    generate_next_question,
    evaluate_answer_with_ai,
    _get_next_difficulty,
    _compute_topic_confidence,
    INTERVIEW_TOPICS,
)
from functional_modules.interview.transcription import transcribe_audio
from functional_modules.interview.email_service import send_interview_invite

interviews_bp = Blueprint("interviews", __name__, url_prefix="/api/interviews")


# ═══════════════════════════════════
#  HELPER: Gemini Report Gen
# ═══════════════════════════════════

from functional_modules.interview.llm_client import call_llm_json as _call_report_llm


def _generate_report_openai(qa_pairs):
    """Generate an interview assessment using Gemini AI. Falls back to heuristics."""
    interview_text = "\n\n".join(
        [f"Q ({t}): {q}\nA: {a}" for q, a, t in qa_pairs]
    )

    prompt = f"""You are an expert interview assessor.
Analyze the interview Q&A and return a JSON object with:
{{
  "overview": "1-2 sentence summary of candidate performance",
  "strengths": ["strength1", "strength2", "strength3"],
  "weaknesses": ["area1", "area2"],
  "technical_score": 0-10,
  "communication_score": 0-10,
  "problem_solving_score": 0-10,
  "overall_score": 0-10,
  "recommendation": "Strong Hire|Hire|Consider|Pass",
  "detailed_feedback": "2-3 paragraphs of detailed feedback",
  "topic_scores": {{"technical_skills": 0-10, "behavioral": 0-10}}
}}
Return ONLY the JSON object, no markdown.

Assess this adaptive interview:

{interview_text}"""

    report = _call_report_llm(prompt)
    if report and isinstance(report, dict):
        report["source"] = "gemini"
        return report

    return _fallback_report(qa_pairs)


def _fallback_report(qa_pairs):
    """Rule-based fallback report."""
    answered = sum(1 for _, a, _ in qa_pairs if a and a.strip() and "[" not in a[:5])
    total = len(qa_pairs)
    response_rate = answered / total if total > 0 else 0

    avg_length = (
        sum(len(a.split()) for _, a, _ in qa_pairs if a) / max(answered, 1)
    )
    detail_score = min(10, max(1, int(avg_length / 10)))
    overall = int(response_rate * 6 + detail_score * 0.4)

    topics_hit = list(set(t for _, _, t in qa_pairs))

    return {
        "overview": f"Candidate answered {answered}/{total} questions across {len(topics_hit)} topics.",
        "strengths": (
            ["Completed full interview"] if response_rate > 0.7 else ["Participated"]
        ),
        "weaknesses": (
            ["Some questions unanswered"] if answered < total else []
        ),
        "technical_score": detail_score,
        "communication_score": detail_score,
        "problem_solving_score": detail_score,
        "overall_score": overall,
        "recommendation": "Consider" if overall >= 5 else "Pass",
        "detailed_feedback": (
            f"Automated assessment: {answered}/{total} questions answered "
            f"covering topics: {', '.join(topics_hit)}. "
            f"Average response length: {int(avg_length)} words. "
            f"Manual review recommended for detailed evaluation."
        ),
        "topic_scores": {t: detail_score for t in topics_hit},
        "source": "fallback",
    }


# ═══════════════════════════════════
#  ROUTES
# ═══════════════════════════════════


@interviews_bp.route("/start", methods=["POST"])
@token_required
def start_interview(current_user):
    """
    Start an adaptive interview session.
    Body: { "job_id": "...", "candidate_id": "..." }
    Returns: first question + interview_id
    """
    try:
        data = request.get_json()
        job_id = data.get("job_id")
        candidate_id = data.get("candidate_id")

        if not job_id or not candidate_id:
            return jsonify({"message": "job_id and candidate_id required"}), 400

        db = Database.get_db()

        # Validate ownership
        job = db.jobs.find_one(
            {"_id": ObjectId(job_id), "created_by": current_user["_id"]}
        )
        if not job:
            return jsonify({"message": "Job not found"}), 404

        candidate = db.candidates.find_one(
            {"_id": ObjectId(candidate_id), "job_id": ObjectId(job_id)}
        )
        if not candidate:
            return jsonify({"message": "Candidate not found"}), 404

        # Build context
        resume_text = candidate.get("_extracted_text", "")
        jd_text = (
            f"{job['title']}. {job.get('description', '')}. "
            f"Required skills: {', '.join(job.get('required_skills', []))}"
        )
        skills = job.get("required_skills", [])

        # Generate first question adaptively
        first_q = generate_first_question(resume_text, jd_text, skills)

        # Create interview session
        room_name = f"interview-{uuid.uuid4().hex[:8]}"
        interview_doc = {
            "interview_id": room_name,
            "job_id": ObjectId(job_id),
            "candidate_id": ObjectId(candidate_id),
            "interviewer_id": current_user["_id"],
            "conversation_history": [],
            "topics_covered": [],
            "current_question": first_q["question"],
            "current_topic": first_q["topic"],
            "current_question_number": 1,
            "status": "in_progress",
            "started_at": datetime.now(timezone.utc),
            "resume_text": resume_text[:2000],
            "jd_text": jd_text,
            "skills": skills,
        }

        result = db.interviews.insert_one(interview_doc)

        return (
            jsonify(
                {
                    "message": "Interview started",
                    "interview_id": str(result.inserted_id),
                    "question": first_q["question"],
                    "topic": first_q["topic"],
                    "question_number": 1,
                    "total_topics": len(INTERVIEW_TOPICS),
                }
            ),
            201,
        )

    except Exception:
        current_app.logger.exception("Start interview error")
        return jsonify({"message": "Failed to start interview"}), 500


@interviews_bp.route("/<interview_id>/transcribe", methods=["POST"])
@token_required
def transcribe_response(current_user, interview_id):
    """
    Transcribe uploaded audio using Whisper API.
    Accepts: multipart/form-data with 'audio' file
    """
    try:
        if "audio" not in request.files:
            return jsonify({"message": "No audio file provided"}), 400

        audio_file = request.files["audio"]
        audio_bytes = audio_file.read()

        if len(audio_bytes) == 0:
            return jsonify({"message": "Audio file is empty"}), 400

        result = transcribe_audio(audio_bytes, filename=audio_file.filename or "recording.webm")

        return (
            jsonify(
                {
                    "text": result["text"],
                    "source": result["source"],
                    "duration": result["duration"],
                }
            ),
            200,
        )

    except Exception:
        current_app.logger.exception("Transcribe error")
        return jsonify({"message": "Transcription failed"}), 500


@interviews_bp.route("/<interview_id>/next", methods=["POST"])
@token_required
def next_question(current_user, interview_id):
    """
    Record the candidate's answer and generate the next adaptive question.
    Body: { "transcription": "candidate's answer text" }
    """
    try:
        data = request.get_json()
        answer_text = data.get("transcription", "")

        db = Database.get_db()
        interview = db.interviews.find_one({"_id": ObjectId(interview_id)})
        if not interview:
            return jsonify({"message": "Interview not found"}), 404

        # Record current Q&A
        current_q = interview.get("current_question", "")
        current_topic = interview.get("current_topic", "technical_skills")
        conversation_history = interview.get("conversation_history", [])
        topics_covered = interview.get("topics_covered", [])

        # Add to history
        conversation_history.append(
            {
                "question": current_q,
                "answer": answer_text,
                "topic": current_topic,
                "answered_at": datetime.now(timezone.utc).isoformat(),
            }
        )

        # Update topics covered
        if current_topic not in topics_covered:
            topics_covered.append(current_topic)

        next_q_num = interview.get("current_question_number", 1) + 1

        # Generate next question
        next_q = generate_next_question(
            conversation_history=conversation_history,
            topics_covered=topics_covered,
            resume_text=interview.get("resume_text", ""),
            jd_text=interview.get("jd_text", ""),
            skills=interview.get("skills", []),
            question_number=next_q_num,
        )

        # Update interview document
        update_data = {
            "conversation_history": conversation_history,
            "topics_covered": topics_covered,
            "current_question_number": next_q_num,
        }

        if next_q["should_end"]:
            update_data["status"] = "completed"
            update_data["completed_at"] = datetime.now(timezone.utc)
            update_data["current_question"] = None
            update_data["current_topic"] = None
        else:
            update_data["current_question"] = next_q["question"]
            update_data["current_topic"] = next_q["topic"]

        db.interviews.update_one(
            {"_id": ObjectId(interview_id)}, {"$set": update_data}
        )

        return (
            jsonify(
                {
                    "question": next_q.get("question"),
                    "topic": next_q.get("topic"),
                    "question_number": next_q_num,
                    "should_end": next_q["should_end"],
                    "topics_covered": topics_covered,
                    "topics_remaining": [
                        t for t in INTERVIEW_TOPICS if t not in topics_covered
                    ],
                }
            ),
            200,
        )

    except Exception:
        current_app.logger.exception("Next question error")
        return jsonify({"message": "Failed to generate next question"}), 500


@interviews_bp.route("/<interview_id>/report", methods=["POST"])
@token_required
def generate_report(current_user, interview_id):
    """Generate assessment report for a completed interview."""
    try:
        db = Database.get_db()
        interview = db.interviews.find_one({"_id": ObjectId(interview_id)})
        if not interview:
            return jsonify({"message": "Interview not found"}), 404

        history = interview.get("conversation_history", [])
        if not history:
            return jsonify({"message": "No responses recorded yet"}), 400

        # Build Q&A pairs: (question, answer, topic)
        qa_pairs = [
            (e["question"], e["answer"], e["topic"]) for e in history
        ]

        report = _generate_report_openai(qa_pairs)

        # Save report
        db.interviews.update_one(
            {"_id": ObjectId(interview_id)},
            {
                "$set": {
                    "report": report,
                    "report_generated_at": datetime.now(timezone.utc),
                    "status": "reported",
                }
            },
        )

        # Update candidate with interview score
        candidate_id = interview.get("candidate_id")
        if candidate_id:
            db.candidates.update_one(
                {"_id": candidate_id},
                {
                    "$set": {
                        "interview_score": report.get("overall_score", 0),
                        "interview_recommendation": report.get(
                            "recommendation", ""
                        ),
                        "interview_report": report,
                        "interview_completed": True,
                    }
                },
            )

        return jsonify({"message": "Report generated", "report": report}), 200

    except Exception:
        current_app.logger.exception("Generate report error")
        return jsonify({"message": "Failed to generate report"}), 500


@interviews_bp.route("/<interview_id>", methods=["GET"])
@token_required
def get_interview(current_user, interview_id):
    """Get interview details and current state."""
    try:
        db = Database.get_db()
        interview = db.interviews.find_one({"_id": ObjectId(interview_id)})
        if not interview:
            return jsonify({"message": "Interview not found"}), 404

        # Serialize ObjectIds and dates
        interview["_id"] = str(interview["_id"])
        interview["job_id"] = str(interview.get("job_id", ""))
        interview["candidate_id"] = str(interview.get("candidate_id", ""))
        interview["interviewer_id"] = str(interview.get("interviewer_id", ""))
        if interview.get("started_at"):
            interview["started_at"] = interview["started_at"].isoformat()
        if interview.get("completed_at"):
            interview["completed_at"] = interview["completed_at"].isoformat()

        # Remove large fields from response
        interview.pop("resume_text", None)

        return jsonify({"interview": interview}), 200

    except Exception:
        current_app.logger.exception("Get interview error")
        return jsonify({"message": "Failed to get interview"}), 500


# ═══════════════════════════════════
#  INTERVIEW SCHEDULING & CANDIDATE ACCESS
# ═══════════════════════════════════

INTERVIEW_EXPIRY_MINUTES = 30  # Link expires 30 min after scheduled time


@interviews_bp.route("/schedule", methods=["POST"])
@token_required
def schedule_interview(current_user):
    """
    Schedule an interview and send invite email to candidate.
    Body: { "job_id", "candidate_id", "candidate_email", "candidate_name", "scheduled_at" }
    """
    try:
        data = request.get_json()
        job_id = data.get("job_id")
        candidate_id = data.get("candidate_id")
        candidate_email = data.get("candidate_email", "").strip()
        candidate_name = data.get("candidate_name", "Candidate").strip()
        scheduled_at_str = data.get("scheduled_at")  # ISO format or local datetime
        tz_name = data.get("timezone", "")            # e.g. "Asia/Kolkata"

        if not job_id or not candidate_id or not candidate_email or not scheduled_at_str:
            return jsonify({"message": "job_id, candidate_id, candidate_email, and scheduled_at are required"}), 400

        # Parse scheduled time — keep as-is (HR's local time)
        try:
            # Strip trailing Z or timezone offset so we store the raw local time
            clean_str = scheduled_at_str.replace("Z", "").split("+")[0].split(".")[0]
            scheduled_at = datetime.fromisoformat(clean_str)
        except ValueError:
            return jsonify({"message": "Invalid scheduled_at format. Use ISO format."}), 400

        db = Database.get_db()

        # Validate ownership
        job = db.jobs.find_one({"_id": ObjectId(job_id), "created_by": current_user["_id"]})
        if not job:
            return jsonify({"message": "Job not found"}), 404

        candidate = db.candidates.find_one({"_id": ObjectId(candidate_id), "job_id": ObjectId(job_id)})
        if not candidate:
            return jsonify({"message": "Candidate not found"}), 404

        # Generate unique invite token
        invite_token = uuid.uuid4().hex

        # Calculate expiry (scheduled time + 30 min)
        expires_at = scheduled_at + timedelta(minutes=INTERVIEW_EXPIRY_MINUTES)

        # Build context for later question generation
        resume_text = candidate.get("_extracted_text", "")
        jd_text = (
            f"{job['title']}. {job.get('description', '')}. "
            f"Required skills: {', '.join(job.get('required_skills', []))}"
        )
        skills = job.get("required_skills", [])

        # Create scheduled interview document
        interview_doc = {
            "interview_id": f"interview-{invite_token[:8]}",
            "invite_token": invite_token,
            "timezone": tz_name,
            "job_id": ObjectId(job_id),
            "candidate_id": ObjectId(candidate_id),
            "interviewer_id": current_user["_id"],
            "candidate_email": candidate_email,
            "candidate_name": candidate_name,
            "status": "scheduled",
            "scheduled_at": scheduled_at,
            "expires_at": expires_at,
            "conversation_history": [],
            "topics_covered": [],
            "current_question": None,
            "current_topic": None,
            "current_question_number": 0,
            "created_at": datetime.now(timezone.utc),
            "resume_text": resume_text[:2000],
            "jd_text": jd_text,
            "skills": skills,
        }

        result = db.interviews.insert_one(interview_doc)

        # Build interview link
        frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173")
        interview_link = f"{frontend_url}/candidate-interview/{invite_token}"

        # Send email invitation
        recruiter_name = current_user.get("name", current_user.get("email", "Recruiter"))
        email_result = send_interview_invite(
            to_email=candidate_email,
            candidate_name=candidate_name,
            job_title=job["title"],
            scheduled_at=scheduled_at,
            interview_link=interview_link,
            recruiter_name=recruiter_name,
            timezone_name=tz_name,
        )

        # Update candidate record with scheduling info
        db.candidates.update_one(
            {"_id": ObjectId(candidate_id)},
            {"$set": {
                "interview_scheduled": True,
                "interview_scheduled_at": scheduled_at,
                "interview_email": candidate_email,
            }}
        )

        return jsonify({
            "message": "Interview scheduled successfully",
            "interview_id": str(result.inserted_id),
            "invite_token": invite_token,
            "interview_link": interview_link,
            "scheduled_at": scheduled_at.isoformat(),
            "expires_at": expires_at.isoformat(),
            "email_sent": email_result["success"],
            "email_message": email_result["message"],
        }), 201

    except Exception:
        current_app.logger.exception("Schedule interview error")
        return jsonify({"message": "Failed to schedule interview"}), 500


@interviews_bp.route("/join/<invite_token>", methods=["GET"])
def join_interview(invite_token):
    """
    Public endpoint — candidate joins interview via invite token.
    No authentication required. Validates token and expiry.
    """
    try:
        db = Database.get_db()
        interview = db.interviews.find_one({"invite_token": invite_token})

        if not interview:
            return jsonify({"message": "Invalid interview link."}), 404

        status = interview.get("status", "")
        now = datetime.now(timezone.utc)
        expires_at = interview.get("expires_at")

        # Check if already completed
        if status in ("completed", "reported"):
            return jsonify({"message": "This interview has already been completed."}), 410

        # Check expiry
        if expires_at:
            # Make expires_at timezone-aware if it isn't
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if now > expires_at:
                db.interviews.update_one(
                    {"_id": interview["_id"]},
                    {"$set": {"status": "expired"}}
                )
                return jsonify({"message": "This interview link has expired. Please contact the recruiter."}), 410

        # If status is "scheduled", start the interview now
        if status == "scheduled":
            resume_text = interview.get("resume_text", "")
            jd_text = interview.get("jd_text", "")
            skills = interview.get("skills", [])

            first_q = generate_first_question(resume_text, jd_text, skills)

            db.interviews.update_one(
                {"_id": interview["_id"]},
                {"$set": {
                    "status": "in_progress",
                    "started_at": now,
                    "current_question": first_q["question"],
                    "current_topic": first_q["topic"],
                    "current_question_number": 1,
                }}
            )

            return jsonify({
                "message": "Interview started",
                "interview_id": str(interview["_id"]),
                "question": first_q["question"],
                "topic": first_q["topic"],
                "question_number": 1,
                "candidate_name": interview.get("candidate_name", "Candidate"),
                "status": "in_progress",
                "total_topics": len(INTERVIEW_TOPICS),
            }), 200

        # If already in_progress, return current state
        if status == "in_progress":
            return jsonify({
                "message": "Interview resumed",
                "interview_id": str(interview["_id"]),
                "question": interview.get("current_question"),
                "topic": interview.get("current_topic"),
                "question_number": interview.get("current_question_number", 1),
                "candidate_name": interview.get("candidate_name", "Candidate"),
                "status": "in_progress",
                "topics_covered": interview.get("topics_covered", []),
            }), 200

        # Expired status
        if status == "expired":
            return jsonify({"message": "This interview link has expired."}), 410

        return jsonify({"message": "Interview is not available."}), 400

    except Exception:
        current_app.logger.exception("Join interview error")
        return jsonify({"message": "Failed to join interview"}), 500


# ── Candidate-facing routes (no auth required) ──

@interviews_bp.route("/candidate/<interview_id>/next", methods=["POST"])
def candidate_next_question(interview_id):
    """
    Public route for candidate to submit answer and get next question.
    Same logic as the authenticated /next route but without @token_required.
    """
    try:
        data = request.get_json()
        answer_text = data.get("transcription", "")
        cheat_flags = data.get("cheat_flags", {})   # tab_switches, max_idle_seconds

        db = Database.get_db()
        interview = db.interviews.find_one({"_id": ObjectId(interview_id)})
        if not interview:
            return jsonify({"message": "Interview not found"}), 404

        if interview.get("status") not in ("in_progress",):
            return jsonify({"message": "Interview is not active"}), 400

        current_q = interview.get("current_question", "")
        current_topic = interview.get("current_topic", "technical_skills")
        conversation_history = interview.get("conversation_history", [])
        topics_covered = interview.get("topics_covered", [])
        current_difficulty = interview.get("current_difficulty", "medium")

        # ── Feature 1 & 2: Evaluate answer with AI, compute next difficulty ──
        evaluation = evaluate_answer_with_ai(
            question=current_q,
            answer=answer_text,
            topic=current_topic,
        )
        next_difficulty = _get_next_difficulty(evaluation["score"])

        conversation_history.append({
            "question": current_q,
            "answer": answer_text,
            "topic": current_topic,
            "answered_at": datetime.now(timezone.utc).isoformat(),
            # Store AI evaluation alongside the answer (used by confidence scoring)
            "answer_score": evaluation["score"],
            "answer_quality": evaluation["quality"],
            "answer_feedback": evaluation["feedback"],
            "answer_strengths": evaluation["strengths"],
            "answer_weaknesses": evaluation["weaknesses"],
            "evaluation_source": evaluation["source"],
            "difficulty": current_difficulty,
        })

        if current_topic not in topics_covered:
            topics_covered.append(current_topic)

        next_q_num = interview.get("current_question_number", 1) + 1

        next_q = generate_next_question(
            conversation_history=conversation_history,
            topics_covered=topics_covered,
            resume_text=interview.get("resume_text", ""),
            jd_text=interview.get("jd_text", ""),
            skills=interview.get("skills", []),
            question_number=next_q_num,
            difficulty=next_difficulty,
        )

        update_data = {
            "conversation_history": conversation_history,
            "topics_covered": topics_covered,
            "current_question_number": next_q_num,
            "current_difficulty": next_q.get("difficulty", next_difficulty),
        }

        if cheat_flags:
            update_data["cheat_flags"] = cheat_flags

        if next_q["should_end"]:
            # ── Feature 3: Store final analytics on completion ──
            fa = next_q.get("final_analytics", {})
            topic_confidence = _compute_topic_confidence(conversation_history)

            # Build strengths/weaknesses summary across all answers
            all_strengths = []
            all_weaknesses = []
            for entry in conversation_history:
                all_strengths.extend(entry.get("answer_strengths", []))
                all_weaknesses.extend(entry.get("answer_weaknesses", []))

            # Deduplicate and trim to top 5
            top_strengths = list(dict.fromkeys(all_strengths))[:5]
            top_weaknesses = list(dict.fromkeys(all_weaknesses))[:5]

            final_analytics = {
                "overall_confidence": fa.get("overall_confidence", 0),
                "topic_confidence": {t: round(c, 3) for t, c in topic_confidence.items()},
                "questions_asked": next_q_num - 1,
                "end_reason": fa.get("end_reason", ""),
                "top_strengths": top_strengths,
                "top_weaknesses": top_weaknesses,
                "cheat_flags": cheat_flags,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }

            # ── Auto-generate assessment report immediately on completion ──
            qa_pairs = [
                (entry["question"], entry["answer"], entry["topic"])
                for entry in conversation_history
            ]
            report = _generate_report_openai(qa_pairs)

            update_data["status"] = "reported"
            update_data["completed_at"] = datetime.now(timezone.utc)
            update_data["current_question"] = None
            update_data["current_topic"] = None
            update_data["final_analytics"] = final_analytics
            update_data["report"] = report
            update_data["report_generated_at"] = datetime.now(timezone.utc)

            # ── Update candidate record so HR can see the result ──
            candidate_id = interview.get("candidate_id")
            if candidate_id:
                db.candidates.update_one(
                    {"_id": candidate_id},
                    {
                        "$set": {
                            "interview_completed": True,
                            "interview_completed_at": datetime.now(timezone.utc),
                            "interview_score": report.get("overall_score", 0),
                            "interview_recommendation": report.get("recommendation", ""),
                            "interview_report": report,
                        }
                    },
                )
        else:
            update_data["current_question"] = next_q["question"]
            update_data["current_topic"] = next_q["topic"]

        db.interviews.update_one(
            {"_id": ObjectId(interview_id)}, {"$set": update_data}
        )

        return jsonify({
            "question": next_q.get("question"),
            "topic": next_q.get("topic"),
            "question_number": next_q_num,
            "should_end": next_q["should_end"],
            "topics_covered": topics_covered,
            "topics_remaining": [t for t in INTERVIEW_TOPICS if t not in topics_covered],
            "difficulty": next_q.get("difficulty", "medium"),
            "answer_evaluation": {
                "score": evaluation["score"],
                "quality": evaluation["quality"],
                "feedback": evaluation["feedback"],
            } if evaluation["source"] == "openai" else None,
        }), 200

    except Exception:
        current_app.logger.exception("Candidate next question error")
        return jsonify({"message": "Failed to generate next question"}), 500


@interviews_bp.route("/<interview_id>/transcript-pdf", methods=["GET"])
@token_required
def download_transcript_pdf(current_user, interview_id):
    """Generate and download a PDF transcript of the interview."""
    try:
        from fpdf import FPDF

        db = Database.get_db()
        interview = db.interviews.find_one({"_id": ObjectId(interview_id)})
        if not interview:
            return jsonify({"message": "Interview not found"}), 404

        history = interview.get("conversation_history", [])
        if not history:
            return jsonify({"message": "No conversation recorded"}), 400

        # Get candidate and job info
        candidate = db.candidates.find_one({"_id": interview.get("candidate_id")})
        job = db.jobs.find_one({"_id": interview.get("job_id")})
        candidate_name = candidate.get("filename", "Unknown") if candidate else "Unknown"
        job_title = job.get("title", "Unknown Position") if job else "Unknown Position"

        # ── Build PDF ──
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=20)
        pdf.add_page()

        # Title
        pdf.set_font("Helvetica", "B", 18)
        pdf.cell(0, 12, "Interview Transcript", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.ln(4)

        # Subtitle
        pdf.set_font("Helvetica", "", 11)
        pdf.set_text_color(100, 100, 100)
        pdf.cell(0, 7, "AiCruiter - AI-Powered Interview System", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.ln(6)

        # Divider
        pdf.set_draw_color(123, 92, 255)
        pdf.set_line_width(0.8)
        pdf.line(20, pdf.get_y(), 190, pdf.get_y())
        pdf.ln(8)

        # Interview Details
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "Interview Details", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)

        started = interview.get("started_at")
        date_str = started.strftime("%B %d, %Y at %I:%M %p") if started else "N/A"

        details = [
            f"Candidate: {candidate_name}",
            f"Position: {job_title}",
            f"Date: {date_str}",
            f"Total Questions: {len(history)}",
            f"Topics Covered: {', '.join(interview.get('topics_covered', []))}",
        ]
        for d in details:
            pdf.cell(0, 6, d, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(6)

        # Divider
        pdf.set_draw_color(200, 200, 200)
        pdf.set_line_width(0.3)
        pdf.line(20, pdf.get_y(), 190, pdf.get_y())
        pdf.ln(6)

        # Q&A Pairs
        pdf.set_font("Helvetica", "B", 13)
        pdf.cell(0, 8, "Interview Questions & Answers", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

        topic_labels = {
            "technical_skills": "Technical Skills",
            "problem_solving": "Problem Solving",
            "system_design": "System Design",
            "behavioral": "Behavioral",
            "situational": "Situational",
            "communication": "Communication",
        }

        for i, entry in enumerate(history, 1):
            topic = topic_labels.get(entry.get("topic", ""), entry.get("topic", ""))

            # Question header
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(123, 92, 255)
            pdf.cell(0, 7, f"Q{i}. [{topic}]", new_x="LMARGIN", new_y="NEXT")

            # Question text
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(0, 0, 0)
            pdf.multi_cell(0, 6, entry.get("question", "N/A"))
            pdf.ln(2)

            # Answer
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(50, 50, 50)
            answer = entry.get("answer", "No answer recorded")
            if not answer or answer.strip() == "":
                answer = "No answer recorded"
            pdf.multi_cell(0, 6, f"Answer: {answer}")
            pdf.ln(5)

            # Light divider between Q&A pairs
            if i < len(history):
                pdf.set_draw_color(230, 230, 230)
                pdf.line(25, pdf.get_y(), 185, pdf.get_y())
                pdf.ln(5)

        # Report section (if available)
        report = interview.get("report")
        if report:
            pdf.ln(4)
            pdf.set_draw_color(123, 92, 255)
            pdf.set_line_width(0.8)
            pdf.line(20, pdf.get_y(), 190, pdf.get_y())
            pdf.ln(8)

            pdf.set_font("Helvetica", "B", 13)
            pdf.set_text_color(0, 0, 0)
            pdf.cell(0, 8, "Assessment Report", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)

            # Scores
            pdf.set_font("Helvetica", "", 10)
            scores = [
                f"Technical Score: {report.get('technical_score', 'N/A')}/10",
                f"Communication Score: {report.get('communication_score', 'N/A')}/10",
                f"Problem Solving Score: {report.get('problem_solving_score', 'N/A')}/10",
                f"Overall Score: {report.get('overall_score', 'N/A')}/10",
                f"Recommendation: {report.get('recommendation', 'N/A')}",
            ]
            for s in scores:
                pdf.cell(0, 6, s, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)

            # Overview
            if report.get("overview"):
                pdf.set_font("Helvetica", "B", 10)
                pdf.cell(0, 6, "Overview:", new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("Helvetica", "", 10)
                pdf.multi_cell(0, 6, report["overview"])
                pdf.ln(3)

            # Detailed feedback
            if report.get("detailed_feedback"):
                pdf.set_font("Helvetica", "B", 10)
                pdf.cell(0, 6, "Detailed Feedback:", new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("Helvetica", "", 10)
                pdf.multi_cell(0, 6, report["detailed_feedback"])

        # Footer
        pdf.ln(10)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(150, 150, 150)
        pdf.cell(
            0, 5,
            f"Generated by AiCruiter on {datetime.now(timezone.utc).strftime('%B %d, %Y')}",
            new_x="LMARGIN", new_y="NEXT", align="C"
        )

        # Output to bytes
        pdf_bytes = pdf.output()
        buffer = io.BytesIO(pdf_bytes)
        buffer.seek(0)

        safe_name = candidate_name.replace(" ", "_").replace(".", "_")
        filename = f"Interview_Transcript_{safe_name}.pdf"

        return send_file(
            buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )

    except Exception:
        current_app.logger.exception("Transcript PDF error")
        return jsonify({"message": "Failed to generate transcript PDF"}), 500
