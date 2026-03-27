"""
Dynamic Interview Question Generator — powered by Google Gemini.

Uses Gemini 1.5 Flash to generate personalized interview questions
based on a candidate's resume and the job description.
"""

import json
import logging

from .llm_client import call_llm_json

logger = logging.getLogger(__name__)


def generate_questions(resume_text, jd_text, skills=None, num_questions=5):
    """
    Generate personalized interview questions for a candidate.

    Args:
        resume_text (str):  Extracted resume text.
        jd_text (str):      Job description text.
        skills (list):      Required skills from the JD.
        num_questions (int): Number of questions to generate.

    Returns:
        dict: {
            "questions": [
                {"id": 1, "question": "...", "category": "technical|behavioral|situational", "focus_area": "..."},
                ...
            ],
            "source": "gemini" | "fallback"
        }
    """
    skills_str = ", ".join(skills) if skills else "general"

    prompt = f"""You are an expert technical interviewer. Generate exactly {num_questions} personalized interview questions for a candidate.

Rules:
- Mix question types: technical (test depth), behavioral (past experience), and situational (hypothetical scenarios)
- Questions MUST be specific to the candidate's resume and the job requirements
- Reference specific technologies, projects, or experience from their resume
- Make questions progressively harder (start moderate, end challenging)
- Return ONLY valid JSON array, no markdown, no explanation

Job Description:
{jd_text[:2000]}

Required Skills: {skills_str}

Candidate Resume:
{resume_text[:3000]}

Return format (JSON array):
[
  {{"id": 1, "question": "...", "category": "technical", "focus_area": "skill or topic"}},
  {{"id": 2, "question": "...", "category": "behavioral", "focus_area": "skill or topic"}}
]"""

    data = call_llm_json(prompt)
    if data and isinstance(data, list):
        validated = []
        for i, q in enumerate(data[:num_questions], 1):
            validated.append({
                "id": i,
                "question": q.get("question", q) if isinstance(q, dict) else str(q),
                "category": q.get("category", "technical") if isinstance(q, dict) else "technical",
                "focus_area": q.get("focus_area", "") if isinstance(q, dict) else "",
            })

        logger.info("Generated %d questions via Gemini", len(validated))
        return {"questions": validated, "source": "gemini"}

    logger.info("Gemini unavailable, using fallback questions")
    return _fallback_questions(skills, num_questions)


def _fallback_questions(skills=None, num_questions=5):
    """
    Generate rule-based fallback questions when Gemini is unavailable.
    """
    base_questions = [
        {"id": 1, "question": "Walk me through your most challenging technical project. What was your specific role and contribution?", "category": "behavioral", "focus_area": "project experience"},
        {"id": 2, "question": "Describe a situation where you had to learn a new technology under a tight deadline. How did you approach it?", "category": "behavioral", "focus_area": "learning ability"},
        {"id": 3, "question": "How do you approach debugging a complex issue in production? Walk me through your methodology.", "category": "technical", "focus_area": "problem solving"},
        {"id": 4, "question": "Tell me about a time you had a disagreement with a teammate about a technical decision. How did you resolve it?", "category": "behavioral", "focus_area": "teamwork"},
        {"id": 5, "question": "If you were designing a system that needs to handle 10x its current load, what would be your approach?", "category": "situational", "focus_area": "system design"},
        {"id": 6, "question": "What's your experience with code reviews? How do you handle receiving critical feedback?", "category": "behavioral", "focus_area": "collaboration"},
        {"id": 7, "question": "Explain a concept from your field of expertise as if you were teaching it to a junior developer.", "category": "technical", "focus_area": "communication"},
    ]

    if skills:
        for i, skill in enumerate(skills[:3]):
            base_questions.insert(i + 2, {
                "id": 0,
                "question": f"Describe your hands-on experience with {skill}. What's the most complex task you've accomplished using it?",
                "category": "technical",
                "focus_area": skill,
            })

    result = base_questions[:num_questions]
    for i, q in enumerate(result, 1):
        q["id"] = i

    return {"questions": result, "source": "fallback"}
